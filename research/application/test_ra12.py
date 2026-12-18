#!/usr/bin/env python3
"""RA12 tests: actual job costing and payment tracking.

Covers migrations (additive + repeatable), exact integer arithmetic,
profitable/loss-making projects, cost overruns, partial payments and
overpayments, idempotent submissions, conflicting transaction rejection,
malformed input with atomic failure, project isolation, persistence after
reopening the database, read-only reporting, preservation of historical
estimates, and HTTP integration. Synthetic data only; standard library only.

Run: python3 -m unittest test_ra12 -v
"""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server
from migrations import MIGRATIONS, migrate, status
from projects import ProjectStore

CATALOG = [
    {"sku": "BOLT-M8", "name": "M8 hex bolt", "available": 500,
     "unit_price_cents": 15},
    {"sku": "PLY-9MM", "name": "9mm plywood sheet", "available": 40,
     "unit_price_cents": 3250},
]

# Revenue: 200*15 + 2*3250 = 9500 materials + 5000 labor = 14500 total.
# Estimated direct cost (materials + labor) = 14500; overhead excluded.


def _write_requests(path):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sku", "quantity"])
        writer.writerow(["BOLT-M8", 200])
        writer.writerow(["PLY-9MM", 2])


def _write_catalog(path):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sku", "name", "available", "unit_price_cents"])
        for row in CATALOG:
            writer.writerow([row["sku"], row["name"], row["available"],
                             row["unit_price_cents"]])


class StoreTestCase(unittest.TestCase):
    """Store-level tests on a fresh temporary database."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.catalog = os.path.join(self.tmpdir.name, "catalog.csv")
        _write_catalog(self.catalog)
        self.requests = os.path.join(self.tmpdir.name, "requests.csv")
        _write_requests(self.requests)
        self.store = ProjectStore(self.db_path)
        self.store.create_project("p1", "Kitchen remodel")
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=5000)

    def tearDown(self):
        if self.store is not None:
            self.store.close()
        self.tmpdir.cleanup()

    # -- migrations ----------------------------------------------------------

    def test_migration_additive_and_repeatable(self):
        """Migration 2 exists, is additive, and re-running migrate is a no-op."""
        versions = [v for v, _ in MIGRATIONS]
        self.assertEqual(sorted(versions), list(range(1, len(MIGRATIONS) + 1)))
        info = status(self.db_path)
        self.assertEqual(info["current"], info["latest"])
        self.assertEqual(info["pending"], [])
        # Running again applies nothing and changes no data.
        self.assertEqual(migrate(self.store._conn), [])
        report = self.store.get_job_cost_report("p1")
        self.assertEqual(report["revenue_cents"], 14500)

    def test_migration_preserves_historical_data(self):
        """RA06/RA08 rows survive the RA12 upgrade untouched."""
        before_estimates = self.store._conn.execute(
            "SELECT project_id, revision, total_cents FROM estimates"
        ).fetchall()
        before_projects = self.store.list_projects()
        # Re-open: __init__ runs migrate again (idempotent).
        store2 = ProjectStore(self.db_path)
        try:
            after_estimates = store2._conn.execute(
                "SELECT project_id, revision, total_cents FROM estimates"
            ).fetchall()
            self.assertEqual(before_estimates, after_estimates)
            self.assertEqual(before_projects, store2.list_projects())
        finally:
            store2.close()

    # -- expense and payment basics ------------------------------------------

    def test_record_and_list_expenses(self):
        self.assertTrue(self.store.record_expense(
            "p1", "E1", "materials", "Tile order", "2026-01-05", 12345))
        self.assertTrue(self.store.record_expense(
            "p1", "E2", "labor", "Crew wages", "2026-01-06", 7000))
        expenses = self.store.list_expenses("p1")
        self.assertEqual(len(expenses), 2)
        self.assertEqual(expenses[0]["txn_ref"], "E1")
        self.assertEqual(expenses[0]["category"], "materials")
        self.assertEqual(sum(e["amount_cents"] for e in expenses), 19345)

    def test_all_categories_accepted(self):
        for i, cat in enumerate(("materials", "labor", "subcontractors", "other")):
            self.assertTrue(self.store.record_expense(
                "p1", f"C{i}", cat, "x", "2026-02-01", 100))
        cats = {e["category"] for e in self.store.list_expenses("p1")}
        self.assertEqual(cats, {"materials", "labor", "subcontractors", "other"})

    def test_idempotent_repeat_submission(self):
        args = ("p1", "E1", "materials", "Tile order", "2026-01-05", 12345)
        self.assertTrue(self.store.record_expense(*args))
        self.assertFalse(self.store.record_expense(*args))
        self.assertEqual(len(self.store.list_expenses("p1")), 1)
        args = ("p1", "P1", "Deposit", "2026-01-05", 5000)
        self.assertTrue(self.store.record_payment(*args))
        self.assertFalse(self.store.record_payment(*args))
        self.assertEqual(len(self.store.list_payments("p1")), 1)

    def test_conflicting_submission_rejected(self):
        self.store.record_expense("p1", "E1", "materials", "Tile order",
                                  "2026-01-05", 12345)
        with self.assertRaises(ValueError):
            self.store.record_expense("p1", "E1", "materials", "Different",
                                      "2026-01-05", 12345)
        # Original entry untouched (atomic rejection).
        self.assertEqual(self.store.list_expenses("p1")[0]["description"],
                         "Tile order")
        self.store.record_payment("p1", "P1", "Deposit", "2026-01-05", 5000)
        with self.assertRaises(ValueError):
            self.store.record_payment("p1", "P1", "Final", "2026-01-05", 5000)

    def test_malformed_inputs_rejected(self):
        bad = [
            ("p1", "E1", "materials", "x", "not-a-date", 100),      # bad date
            ("p1", "E1", "materials", "x", "2026-13-01", 100),      # month 13
            ("p1", "E1", "materials", "x", "2026-02-30", 100),      # invalid day
            ("p1", "E1", "services", "x", "2026-01-05", 100),       # bad category
            ("p1", "E1", "materials", "x", "2026-01-05", 0),        # zero amount
            ("p1", "E1", "materials", "x", "2026-01-05", -5),       # negative
            ("p1", "E1", "materials", "", "2026-01-05", 100),       # empty desc
            ("p1", "", "materials", "x", "2026-01-05", 100),        # empty ref
            ("nope", "E1", "materials", "x", "2026-01-05", 100),    # unknown project
        ]
        for args in bad:
            with self.assertRaises(ValueError, msg=f"accepted {args}"):
                self.store.record_expense(*args)
        self.assertEqual(self.store.list_expenses("p1"), [])  # nothing written

        bad_payments = [
            ("p1", "P1", "x", "2026-01-05", 0),
            ("p1", "P1", "x", "yesterday", 100),
            ("nope", "P1", "x", "2026-01-05", 100),
        ]
        for args in bad_payments:
            with self.assertRaises(ValueError, msg=f"accepted {args}"):
                self.store.record_payment(*args)
        self.assertEqual(self.store.list_payments("p1"), [])

    def test_project_isolation(self):
        self.store.create_project("p2", "Bath remodel")
        self.store.save_estimate("p2", self.catalog, self.requests,
                                 labor_cents=5000)
        self.store.record_expense("p1", "E1", "materials", "a",
                                  "2026-01-05", 999)
        self.store.record_payment("p1", "P1", "b", "2026-01-05", 888)
        self.assertEqual(self.store.list_expenses("p2"), [])
        self.assertEqual(self.store.list_payments("p2"), [])
        r2 = self.store.get_job_cost_report("p2")
        self.assertEqual(r2["actual_cost_cents"], 0)
        self.assertEqual(r2["payments_received_cents"], 0)

    def test_persistence_after_reopen(self):
        self.store.record_expense("p1", "E1", "subcontractors", "Plumber",
                                  "2026-03-01", 42000)
        self.store.record_payment("p1", "P1", "Final payment",
                                  "2026-03-02", 20000)
        self.store.close()
        store2 = ProjectStore(self.db_path)
        try:
            self.assertEqual(len(store2.list_expenses("p1")), 1)
            self.assertEqual(store2.list_expenses("p1")[0]["amount_cents"], 42000)
            self.assertEqual(len(store2.list_payments("p1")), 1)
            r = store2.get_job_cost_report("p1")
            self.assertEqual(r["actual_cost_cents"], 42000)
            self.assertEqual(r["payments_received_cents"], 20000)
        finally:
            store2.close()
            self.store = None  # tearDown must not double-close

    # -- job-cost report arithmetic -------------------------------------------

    def test_profitable_project_report(self):
        """Revenue 9500, est direct cost 14500; actual costs below estimate."""
        self.store.record_expense("p1", "E1", "materials", "Tile",
                                  "2026-01-05", 3000)
        self.store.record_expense("p1", "E2", "labor", "Crew",
                                  "2026-01-06", 4000)
        self.store.record_payment("p1", "P1", "Deposit", "2026-01-05", 5000)
        r = self.store.get_job_cost_report("p1")
        self.assertEqual(r["project_id"], "p1")
        self.assertEqual(set(r), {"project_id", "revision", "revenue_cents",
                                  "estimated_direct_cost_cents",
                                  "actual_cost_cents", "cost_variance_cents",
                                  "actual_gross_profit_cents",
                                  "actual_margin_bps", "total_with_tax_cents",
                                  "payments_received_cents", "balance_due_cents"})
        self.assertEqual(r["revenue_cents"], 14500)
        self.assertEqual(r["estimated_direct_cost_cents"], 14500)
        self.assertEqual(r["actual_cost_cents"], 7000)
        self.assertEqual(r["cost_variance_cents"], 7500)
        self.assertEqual(r["actual_gross_profit_cents"], 7500)
        # 7500 / 14500 = 5172.4... bps -> 5172 (half-away-from-zero).
        self.assertEqual(r["actual_margin_bps"], 5172)
        self.assertEqual(r["total_with_tax_cents"], 14500)  # tax_bps default 0
        self.assertEqual(r["payments_received_cents"], 5000)
        self.assertEqual(r["balance_due_cents"], 9500)

    def test_loss_making_project_report(self):
        """Actual costs exceed revenue: negative profit and margin."""
        self.store.record_expense("p1", "E1", "materials", "Overrun",
                                  "2026-01-05", 20000)
        r = self.store.get_job_cost_report("p1")
        self.assertEqual(r["actual_gross_profit_cents"], -5500)
        # -5500 / 14500 -> -3793 bps (half away from zero).
        self.assertEqual(r["actual_margin_bps"], -3793)
        self.assertEqual(r["cost_variance_cents"], -5500)

    def test_actual_costs_exceeding_estimate(self):
        """Variance is negative when actual costs exceed the estimate."""
        self.store.record_expense("p1", "E1", "other", "Demolition surprise",
                                  "2026-01-05", 30000)
        r = self.store.get_job_cost_report("p1")
        self.assertEqual(r["cost_variance_cents"], -15500)  # 14500 - 30000
        self.assertEqual(r["actual_gross_profit_cents"], -15500)

    def test_overpayment_yields_negative_balance(self):
        self.store.record_payment("p1", "P1", "Overpaid", "2026-01-05", 17000)
        r = self.store.get_job_cost_report("p1")
        self.assertEqual(r["balance_due_cents"], -2500)

    def test_tax_included_in_balance(self):
        self.store.set_setting("tax_bps", "875")  # 8.75%
        self.store.record_payment("p1", "P1", "Deposit", "2026-01-05", 1000)
        r = self.store.get_job_cost_report("p1")
        # tax on 14500 at 875 bps = round(14500*875/10000) = 1269 (half-up).
        self.assertEqual(r["total_with_tax_cents"], 15769)
        self.assertEqual(r["balance_due_cents"], 14769)

    def test_report_requires_estimate(self):
        self.store.create_project("p3", "No estimate yet")
        with self.assertRaises(ValueError):
            self.store.get_job_cost_report("p3")
        with self.assertRaises(ValueError):
            self.store.get_job_cost_report("ghost")

    def test_zero_revenue_gives_zero_margin(self):
        empty_requests = os.path.join(self.tmpdir.name, "empty.csv")
        with open(empty_requests, "w", encoding="utf-8") as f:
            f.write("sku,quantity\n")
        self.store.create_project("p4", "Zero revenue")
        self.store.save_estimate("p4", self.catalog, empty_requests,
                                 labor_cents=0)
        r = self.store.get_job_cost_report("p4")
        self.assertEqual(r["revenue_cents"], 0)
        self.assertEqual(r["actual_margin_bps"], 0)

    def test_read_only_reporting(self):
        """Reporting never mutates ledgers or estimates."""
        self.store.record_expense("p1", "E1", "materials", "a",
                                  "2026-01-05", 100)
        before = (self.store.list_expenses("p1"),
                  self.store.list_payments("p1"),
                  self.store.list_revisions("p1"))
        for _ in range(3):
            self.store.get_job_cost_report("p1")
        after = (self.store.list_expenses("p1"),
                 self.store.list_payments("p1"),
                 self.store.list_revisions("p1"))
        self.assertEqual(before, after)

    def test_historical_estimates_preserved(self):
        """Saving a new revision and adding expenses never rewrites old ones."""
        first = self.store.get_estimate("p1", 1)
        self.store.save_estimate("p1", self.catalog, self.requests,
                                 labor_cents=6000)
        self.store.record_expense("p1", "E1", "materials", "a",
                                  "2026-01-05", 500)
        again = self.store.get_estimate("p1", 1)
        self.assertEqual(first, again)


class HttpTestCase(unittest.TestCase):
    """RA12 HTTP integration tests against an ephemeral server."""

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmpdir.name, "test.db")
        catalog_file = os.path.join(cls.tmpdir.name, "catalog.csv")
        _write_catalog(catalog_file)
        cls.catalog_file = catalog_file
        cls.server = create_server("127.0.0.1", 0, cls.db_path, catalog_file)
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

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, method, path, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url(path), data=data, method=method,
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def setUp(self):
        # Fresh project with an estimate per test.
        pid = f"http-{self.id()[-8:]}"
        status, _ = self.request("POST", "/api/projects",
                                {"project_id": pid, "name": "HTTP test"})
        self.assertEqual(status, 201)
        status, payload = self.request(
            "POST", f"/api/projects/{pid}/estimates",
            {"catalog": CATALOG,
             "items": [{"sku": "BOLT-M8", "quantity": 200},
                       {"sku": "PLY-9MM", "quantity": 2}],
             "labor_cents": 5000})
        self.assertEqual(status, 201, payload)
        self.project_id = pid

    def test_expense_and_payment_endpoints(self):
        status, payload = self.request(
            "POST", f"/api/projects/{self.project_id}/expenses",
            {"txn_ref": "E1", "category": "materials", "description": "Tile",
             "txn_date": "2026-01-05", "amount_cents": 3000})
        self.assertEqual(status, 201)
        status, payload = self.request(
            "POST", f"/api/projects/{self.project_id}/payments",
            {"txn_ref": "P1", "description": "Deposit",
             "txn_date": "2026-01-05", "amount_cents": 5000})
        self.assertEqual(status, 201)

        status, payload = self.request(
            "GET", f"/api/projects/{self.project_id}/expenses")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["expenses"]), 1)
        status, payload = self.request(
            "GET", f"/api/projects/{self.project_id}/payments")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["payments"]), 1)

    def test_report_endpoint_exact_fields(self):
        self.request("POST", f"/api/projects/{self.project_id}/expenses",
                     {"txn_ref": "E1", "category": "labor", "description": "x",
                      "txn_date": "2026-01-05", "amount_cents": 7000})
        status, r = self.request(
            "GET", f"/api/projects/{self.project_id}/job-cost-report")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(r), sorted([
            "project_id", "revision", "revenue_cents",
            "estimated_direct_cost_cents", "actual_cost_cents",
            "cost_variance_cents", "actual_gross_profit_cents",
            "actual_margin_bps", "total_with_tax_cents",
            "payments_received_cents", "balance_due_cents"]))
        self.assertEqual(r["actual_cost_cents"], 7000)
        self.assertEqual(r["cost_variance_cents"], 7500)

    def test_idempotent_and_conflicting_http(self):
        body = {"txn_ref": "E1", "category": "materials", "description": "Tile",
                "txn_date": "2026-01-05", "amount_cents": 3000}
        status, _ = self.request(
            "POST", f"/api/projects/{self.project_id}/expenses", body)
        self.assertEqual(status, 201)
        status, payload = self.request(
            "POST", f"/api/projects/{self.project_id}/expenses", body)
        self.assertEqual(status, 200)
        self.assertFalse(payload["stored"])
        conflicting = dict(body, amount_cents=3001)
        status, payload = self.request(
            "POST", f"/api/projects/{self.project_id}/expenses", conflicting)
        self.assertEqual(status, 400)

    def test_malformed_and_unknown_project_http(self):
        base = {"txn_ref": "E1", "category": "materials",
                "description": "x", "txn_date": "2026-01-05"}
        for bad in (dict(base, txn_date="nope"), dict(base, category="gifts"),
                    dict(base, amount_cents=0), dict(base, amount_cents=-1)):
            status, _ = self.request(
                "POST", f"/api/projects/{self.project_id}/expenses", bad)
            self.assertEqual(status, 400, bad)
        # POST routes reject unknown projects with 400 (store-level validation);
        # GET routes return 404 via the shared project-existence check.
        status, _ = self.request(
            "POST", "/api/projects/ghost%20project/expenses",
            dict(base, amount_cents=100))
        self.assertEqual(status, 400)
        status, _ = self.request("GET", "/api/projects/ghost/job-cost-report")
        self.assertEqual(status, 404)

    def test_percent_encoded_project_id(self):
        pid = "costing job #7"
        status, _ = self.request("POST", "/api/projects",
                                 {"project_id": pid, "name": "Encoded"})
        self.assertEqual(status, 201)
        import urllib.parse
        enc = urllib.parse.quote(pid)
        status, payload = self.request(
            "POST", f"/api/projects/{enc}/expenses",
            {"txn_ref": "E1", "category": "other", "description": "x",
             "txn_date": "2026-01-05", "amount_cents": 100})
        self.assertEqual(status, 201)
        status, payload = self.request(
            "GET", f"/api/projects/{enc}/expenses")
        self.assertEqual(status, 200)
        self.assertEqual(payload["project_id"], pid)

    def test_report_without_estimate_is_400(self):
        pid = f"noest-{self.id()[-8:]}"
        status, _ = self.request("POST", "/api/projects",
                                 {"project_id": pid, "name": "No estimate"})
        self.assertEqual(status, 201)
        status, payload = self.request(
            "GET", f"/api/projects/{pid}/job-cost-report")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()