#!/usr/bin/env python3
"""AE01 automated tests: portfolio financial reporting module and API.

Covers profitable/loss-making projects, aggregate margin (recomputed from
totals, not averaged), tax totals, approved change orders, stage filtering,
empty databases, skipped projects without estimates, historical revisions,
read-only behavior and HTTP integration (including 400 on unknown stages).
Standard library only; every test uses a temporary database.

Run: python3 -m unittest test_portfolio -v
"""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server
from portfolio import build_portfolio_report
from projects import ProjectStore

CATALOG_CSV = (
    "sku,name,available,unit_price_cents\n"
    "PLY-9MM,Plywood 9mm,100,3250\n"
    "BOLT-M8,Bolt M8,500,15\n")
REQUESTS_CSV = "sku,quantity\nPLY-9MM,2\n"


def _csv_file(tmpdir, name, text):
    path = os.path.join(tmpdir, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


class StoreTestCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ae01_test_")
        self.db = os.path.join(self.tmp, "test.db")
        self.catalog = _csv_file(self.tmp, "catalog.csv", CATALOG_CSV)
        self.requests = _csv_file(self.tmp, "requests.csv", REQUESTS_CSV)
        self.store = ProjectStore(self.db)

    def tearDown(self):
        self.store.close()


class PortfolioReportTests(StoreTestCase):
    """Library-level behavior of build_portfolio_report."""

    def test_empty_database(self):
        report = build_portfolio_report(self.store)
        self.assertEqual(report["projects"], [])
        self.assertEqual(report["skipped"], [])
        self.assertEqual(report["totals"]["projects_reported"], 0)
        self.assertEqual(report["totals"]["projects_skipped"], 0)
        self.assertEqual(report["totals"]["revenue_cents"], 0)
        self.assertEqual(report["totals"]["margin_bps"], 0)

    def test_profitable_project_row_and_totals(self):
        self.store.create_project("p1", "Profit Kitchen")
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=2_000)
        # RA10 cost base: revenue = 6500 material + 2000 labor = 8500;
        # direct costs = materials + labor = 8500 -> break-even, margin 0.
        report = build_portfolio_report(self.store)
        row = report["projects"][0]
        self.assertEqual(row["project_id"], "p1")
        self.assertEqual(row["name"], "Profit Kitchen")
        self.assertEqual(row["stage"], "draft")
        self.assertEqual(row["revision"], 1)
        self.assertEqual(row["revenue_cents"], 8_500)
        self.assertEqual(row["direct_cost_cents"], 8_500)
        self.assertEqual(row["gross_profit_cents"], 0)
        self.assertEqual(row["margin_bps"], 0)
        self.assertEqual(row["tax_cents"], 0)
        self.assertEqual(row["total_with_tax_cents"], 8_500)
        self.assertEqual(report["totals"]["projects_reported"], 1)
        self.assertEqual(report["totals"]["projects_skipped"], 0)
        self.assertEqual(report["totals"]["gross_profit_cents"], 0)

    def test_loss_making_project_preserves_signed_values(self):
        self.store.create_project("loss", "Loss Bath")
        # A discount cuts revenue but not direct costs, producing a signed
        # loss: revenue = 6500 + 2000 labor - 5000 discount = 3500;
        # direct costs = materials + labor = 8500.
        self.store.save_estimate("loss", self.catalog, self.requests,
                                 labor_cents=2_000, discount_cents=5_000)
        report = build_portfolio_report(self.store)
        row = report["projects"][0]
        self.assertEqual(row["revenue_cents"], 3_500)
        self.assertEqual(row["direct_cost_cents"], 8_500)
        self.assertEqual(row["gross_profit_cents"], -5_000)
        # -5000/3500 -> -14285.7 bps, half-away-from-zero.
        self.assertEqual(row["margin_bps"], -14_286)

    def test_rows_sorted_by_project_id(self):
        for pid in ("zeta", "alpha", "mid"):
            self.store.create_project(pid, pid.upper())
            self.store.save_estimate(pid, self.catalog, self.requests)
        report = build_portfolio_report(self.store)
        self.assertEqual([r["project_id"] for r in report["projects"]],
                         ["alpha", "mid", "zeta"])

    def test_aggregate_margin_from_totals_not_average(self):
        # p1: revenue 8500, direct cost 8500 -> profit 0 (0 bps)
        self.store.create_project("p1", "Big")
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=2_000)
        # p2: revenue 6500 + approved order 5000 = 11500, direct cost 6500
        # -> profit 5000 (+4347 bps).
        self.store.create_project("p2", "Small")
        self.store.save_estimate("p2", self.catalog, self.requests)
        oid = self.store.create_change_order("p2", "Extra scope", 5_000)
        self.store.set_change_order_state(oid, "approved")
        report = build_portfolio_report(self.store)
        totals = report["totals"]
        self.assertEqual(totals["revenue_cents"], 20_000)
        self.assertEqual(totals["gross_profit_cents"], 5_000)
        # 5000/20000 -> 2500 bps, NOT the average of 0 and 4347 (2173).
        self.assertEqual(totals["margin_bps"], 2500)

    def test_tax_totals(self):
        self.store.set_setting("tax_bps", "825")
        self.store.create_project("p1", "Taxed")
        # revenue = 6500 material + 3500 labor = 10000
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=3_500)
        report = build_portfolio_report(self.store)
        row = report["projects"][0]
        self.assertEqual(row["tax_cents"], 825)  # round_half_up(10000*825/10000)
        self.assertEqual(row["total_with_tax_cents"], 10_825)
        self.assertEqual(report["totals"]["tax_cents"], 825)
        self.assertEqual(report["totals"]["total_with_tax_cents"], 10_825)

    def test_approved_change_orders_included(self):
        self.store.create_project("p1", "With Orders")
        self.store.save_estimate("p1", self.catalog, self.requests)
        approved = self.store.create_change_order("p1", "Extra tile", 5_000)
        pending = self.store.create_change_order("p1", "Maybe later", 4_000)
        rejected = self.store.create_change_order("p1", "No thanks", 9_000)
        self.store.set_change_order_state(approved, "approved")
        self.store.set_change_order_state(rejected, "rejected")
        report = build_portfolio_report(self.store)
        row = report["projects"][0]
        # Only the approved order adds to revenue: 6500 + 5000.
        self.assertEqual(row["revenue_cents"], 11_500)
        self.assertEqual(row["gross_profit_cents"], 5_000)
        states = {o["change_order_id"]: o["state"]
                  for o in self.store.list_change_orders("p1")}
        self.assertEqual(states[pending], "pending")

    def test_stage_filter(self):
        self.store.create_project("p1", "Draft One")
        self.store.save_estimate("p1", self.catalog, self.requests)
        self.store.create_project_staged("p2", "Quoted Two", stage="quoted")
        self.store.save_estimate("p2", self.catalog, self.requests)
        report = build_portfolio_report(self.store, stage="draft")
        self.assertEqual([r["project_id"] for r in report["projects"]], ["p1"])
        # The quoted project is excluded from rows AND not skipped.
        self.assertEqual(report["skipped"], [])
        self.assertEqual(report["totals"]["projects_skipped"], 0)

    def test_stage_filter_with_no_matches(self):
        self.store.create_project("p1", "Draft One")
        self.store.save_estimate("p1", self.catalog, self.requests)
        report = build_portfolio_report(self.store, stage="completed")
        self.assertEqual(report["projects"], [])
        self.assertEqual(report["totals"]["projects_reported"], 0)

    def test_unknown_stage_rejected(self):
        with self.assertRaises(ValueError):
            build_portfolio_report(self.store, stage="banana")

    def test_projects_without_estimates_are_skipped(self):
        self.store.create_project("p1", "Has Estimate")
        self.store.save_estimate("p1", self.catalog, self.requests)
        self.store.create_project("p2", "No Estimate")
        report = build_portfolio_report(self.store)
        self.assertEqual(report["totals"]["projects_reported"], 1)
        self.assertEqual(report["totals"]["projects_skipped"], 1)
        self.assertEqual(report["skipped"], [
            {"project_id": "p2", "name": "No Estimate", "stage": "draft"}])

    def test_response_shape_counts_inside_totals(self):
        # Regression: projects_reported / projects_skipped belong inside
        # `totals` (aggregate section), not at the top level of the report.
        self.store.create_project("p1", "Has Estimate")
        self.store.save_estimate("p1", self.catalog, self.requests)
        self.store.create_project("p2", "No Estimate")
        report = build_portfolio_report(self.store)
        self.assertEqual(set(report), {"projects", "totals", "skipped"})
        self.assertNotIn("projects_reported", report)
        self.assertNotIn("projects_skipped", report)
        self.assertEqual(set(report["totals"]), {
            "revenue_cents", "direct_cost_cents", "gross_profit_cents",
            "tax_cents", "total_with_tax_cents", "margin_bps",
            "projects_reported", "projects_skipped"})
        self.assertEqual(report["totals"]["projects_reported"], 1)
        self.assertEqual(report["totals"]["projects_skipped"], 1)

    def test_latest_revision_used_not_historical(self):
        self.store.create_project("p1", "Revised")
        self.store.save_estimate("p1", self.catalog, self.requests)
        # Revision 2 with different amounts: revenue 6500+3000 labor = 9500.
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=3_000)
        report = build_portfolio_report(self.store)
        row = report["projects"][0]
        self.assertEqual(row["revision"], 2)
        self.assertEqual(row["revenue_cents"], 9_500)
        # Historical revision 1 (total 6500) must not leak into the report.
        self.assertNotEqual(row["revenue_cents"], 6_500)

    def test_report_is_read_only(self):
        self.store.create_project("p1", "Stable")
        self.store.save_estimate("p1", self.catalog, self.requests)
        before = {
            "projects": self.store.list_projects(),
            "revisions": self.store.list_revisions("p1"),
            "orders": self.store.list_change_orders(),
        }
        build_portfolio_report(self.store)
        after = {
            "projects": self.store.list_projects(),
            "revisions": self.store.list_revisions("p1"),
            "orders": self.store.list_change_orders(),
        }
        self.assertEqual(before, after)


class PortfolioApiTests(unittest.TestCase):
    """HTTP integration for GET /api/portfolio-financials."""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmpdir.name, "test.db")
        cls.catalog_path = _csv_file(cls.tmpdir.name, "catalog.csv", CATALOG_CSV)
        cls.server = create_server("127.0.0.1", 0, cls.db_path, cls.catalog_path)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.tmpdir.cleanup()

    def setUp(self):
        # Fresh database per test so counts are deterministic.
        self.server.RequestHandlerClass.db_path = \
            os.path.join(self.tmpdir.name, f"api_{self.id}.db")

    def get(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def post(self, path, body):
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_endpoint_reports_and_skips(self):
        self.post("/api/projects", {"project_id": "k1", "name": "Kitchen"})
        self.post("/api/projects/k1/estimates", {
            "catalog": [{"sku": "PLY-9MM", "name": "Plywood 9mm",
                         "available": 100, "unit_price_cents": 3250}],
            "items": [{"sku": "PLY-9MM", "quantity": 2}],
            "labor_cents": 2_000, "overhead_cents": 0, "discount_cents": 0})
        self.post("/api/projects", {"project_id": "k2", "name": "No Estimate"})
        status, data = self.get("/api/portfolio-financials")
        self.assertEqual(status, 200)
        self.assertEqual(data["totals"]["projects_reported"], 1)
        self.assertEqual(data["totals"]["projects_skipped"], 1)
        self.assertEqual(data["skipped"][0]["project_id"], "k2")
        row = data["projects"][0]
        self.assertEqual(row["revenue_cents"], 8_500)
        self.assertEqual(row["direct_cost_cents"], 8_500)
        self.assertEqual(row["gross_profit_cents"], 0)
        self.assertEqual(data["totals"]["margin_bps"], 0)

    def test_stage_filter_and_unknown_stage_400(self):
        self.post("/api/projects", {"project_id": "s1", "name": "Stage One"})
        self.post("/api/projects/s1/estimates", {
            "catalog": [{"sku": "PLY-9MM", "name": "Plywood 9mm",
                         "available": 100, "unit_price_cents": 3250}],
            "items": [{"sku": "PLY-9MM", "quantity": 2}],
            "labor_cents": 0, "overhead_cents": 0, "discount_cents": 0})
        status, data = self.get("/api/portfolio-financials?stage=draft")
        self.assertEqual(status, 200)
        self.assertEqual(data["totals"]["projects_reported"], 1)
        status, data = self.get("/api/portfolio-financials?stage=banana")
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_change_order_flows_into_portfolio(self):
        self.post("/api/projects", {"project_id": "c1", "name": "Change Order"})
        self.post("/api/projects/c1/estimates", {
            "catalog": [{"sku": "PLY-9MM", "name": "Plywood 9mm",
                         "available": 100, "unit_price_cents": 3250}],
            "items": [{"sku": "PLY-9MM", "quantity": 2}],
            "labor_cents": 0, "overhead_cents": 0, "discount_cents": 0})
        status, _ = self.post("/api/projects/c1/change-orders",
                              {"description": "Extra", "amount_cents": 5_000})
        self.assertEqual(status, 201)
        orders = self.get("/api/projects/c1/change-orders")[1]["change_orders"]
        oid = orders[0]["change_order_id"]
        status, _ = self.post(f"/api/change-orders/{oid}/state",
                              {"state": "approved"})
        self.assertEqual(status, 200)
        status, data = self.get("/api/portfolio-financials")
        row = data["projects"][0]
        self.assertEqual(row["revenue_cents"], 11_500)
        self.assertEqual(row["gross_profit_cents"], 5_000)


if __name__ == "__main__":
    unittest.main()