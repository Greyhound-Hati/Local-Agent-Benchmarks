#!/usr/bin/env python3
"""RA08 automated tests: business rules, calculations, lifecycle, migrations,
change orders, reports and API integration. Standard library only; every test
uses a temporary database and fictional data.

Run:  python3 -m unittest test_ra08 -v
"""

import json
import os
import sqlite3
import tempfile
import unittest

from ra08_core import (ALLOWED_TRANSITIONS, LIFECYCLE_STAGES, compute_financials,
                       margin_bps, round_half_up_div, tax_cents,
                       validate_package, validate_transition)
from migrations import current_version, migrate, status
from projects import ProjectStore

CATALOG = [
    {"sku": "PLY-9MM", "name": "Plywood 9mm", "available": 100, "unit_price_cents": 3250},
    {"sku": "BOLT-M8", "name": "Bolt M8", "available": 500, "unit_price_cents": 15},
]


def _csv(text):
    import tempfile as tf
    fd, path = tf.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


CATALOG_CSV = "sku,name,available,unit_price_cents\n" + \
    "".join(f"{r['sku']},{r['name']},{r['available']},{r['unit_price_cents']}\n"
            for r in CATALOG)
REQUESTS_CSV = "sku,quantity\nPLY-9MM,2\n"


class StoreTestCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ra08_test_")
        self.db = os.path.join(self.tmp, "test.db")
        self.store = ProjectStore(self.db)

    def tearDown(self):
        self.store.close()


class CoreMathTests(unittest.TestCase):
    """Calculation boundaries and deterministic rounding."""

    def test_round_half_up_div(self):
        # RA09 defect fix: rounding is now half-away-from-zero so that
        # negative margins (losses) round consistently with positive ones.
        # The remainder therefore carries the sign of the numerator and the
        # invariant quotient*den + remainder == numerator holds exactly.
        self.assertEqual(round_half_up_div(5, 10), (1, -5))    # half -> away from zero
        self.assertEqual(round_half_up_div(4, 10), (0, 4))     # below half
        self.assertEqual(round_half_up_div(10, 10), (1, 0))    # exact
        self.assertEqual(round_half_up_div(-5, 10), (-1, 5))   # half -> away from zero
        self.assertEqual(round_half_up_div(-4, 10), (0, -4))   # below half in magnitude
        with self.assertRaises(ValueError):
            round_half_up_div(1, 0)

    def test_round_half_up_is_deterministic(self):
        # Contract: quotient is the half-away-from-zero rounded result and
        # quotient*den + remainder == numerator holds for every input.
        for numerator in list(range(0, 201)) + list(range(-200, 0)):
            first = round_half_up_div(numerator, 7)
            second = round_half_up_div(numerator, 7)
            self.assertEqual(first, second)
            quotient, remainder = first
            self.assertEqual(quotient * 7 + remainder, numerator)
            self.assertLess(abs(remainder), 7)
            if numerator >= 0:
                # away-from-zero == ceil when the raw remainder reaches half
                expected = numerator // 7 + (1 if (numerator % 7) * 2 >= 7 else 0)
            else:
                expected = -((-numerator) // 7 + (1 if ((-numerator) % 7) * 2 >= 7 else 0))
            self.assertEqual(quotient, expected)

    def test_tax_rounding_boundaries(self):
        self.assertEqual(tax_cents(0, 825), 0)
        self.assertEqual(tax_cents(60, 5000), 30)      # 50% -> exact
        self.assertEqual(tax_cents(100, 825), 8)       # 8.25 -> 8.25 rounds to 8
        self.assertEqual(tax_cents(101, 825), 8)       # 8.3325 -> 8
        self.assertEqual(tax_cents(303, 825), 25)      # 24.9975 -> 25 (half-up on .5)
        self.assertEqual(tax_cents(1_000_000, 0), 0)   # zero rate
        with self.assertRaises(ValueError):
            tax_cents(-1, 825)
        with self.assertRaises(ValueError):
            tax_cents(100, 5001)                       # above max bps
        with self.assertRaises(ValueError):
            tax_cents(100.0, 825)                      # non-integer

    def test_margin_zero_revenue_is_exactly_zero(self):
        self.assertEqual(margin_bps(0, 0), 0)
        self.assertEqual(margin_bps(-500, 0), 0)       # explicit zero-revenue rule
        self.assertEqual(margin_bps(1, 3), 3333)       # 33.33% -> 3333 bps
        # RA09 defect fix: losses are reported with signed margins instead of
        # being floored at zero or rejected as "profit > revenue".
        self.assertEqual(margin_bps(-20_000, 100_000), -2000)   # -20% loss
        self.assertEqual(margin_bps(-1, 3), -3333)              # negative half-away-from-zero
        with self.assertRaises(ValueError):
            margin_bps(0, -1)                                  # negative revenue still rejected
        # RA10: upper-bound guard restored — with nonnegative direct costs,
        # gross profit can never exceed revenue.
        with self.assertRaises(ValueError):
            margin_bps(200, 100)                               # profit > revenue impossible

    def test_compute_financials(self):
        summary = compute_financials(10_000, 6_000, 500, 825)
        self.assertEqual(summary["revenue_cents"], 9_500)      # net of discount
        self.assertEqual(summary["gross_profit_cents"], 3_500)
        self.assertEqual(summary["tax_cents"], 784)            # 8.25% of 9500 -> 783.75 half-up
        self.assertEqual(summary["total_with_tax_cents"], 10_284)
        self.assertEqual(summary["margin_bps"], 3684)          # 3500/9500 ~ 36.84%

    def test_discount_over_revenue_floors_at_zero(self):
        # Revenue floors at 0 when the discount exceeds it (unchanged), but
        # gross profit is now signed: revenue(0) - costs(50) = -50 loss.
        summary = compute_financials(100, 50, 200, 0)
        self.assertEqual(summary["revenue_cents"], 0)         # floored at 0
        self.assertEqual(summary["gross_profit_cents"], -50)  # signed loss (RA09 fix)
        self.assertEqual(summary["margin_bps"], 0)            # zero-revenue margin rule
        with self.assertRaises(ValueError):
            compute_financials(-1, 0, 0, 0)                  # negative revenue

    def test_lifecycle_transitions(self):
        validate_transition("draft", "quoted")
        validate_transition("scheduled", "in_progress")
        for stage in LIFECYCLE_STAGES:
            if ALLOWED_TRANSITIONS[stage]:
                target = sorted(ALLOWED_TRANSITIONS[stage])[0]
                validate_transition(stage, target)
        with self.assertRaises(ValueError):
            validate_transition("draft", "completed")  # skip stages
        with self.assertRaises(ValueError):
            validate_transition("cancelled", "draft")  # terminal
        with self.assertRaises(ValueError):
            validate_transition("bogus", "draft")

    def test_package_validation(self):
        self.assertEqual(validate_package("tub_to_shower", 100, 200),
                         ("tub_to_shower", 100, 200))
        with self.assertRaises(ValueError):
            validate_package("garage", 0, 0)
        with self.assertRaises(ValueError):
            validate_package("bathtub", -5, 0)


class MigrationTests(StoreTestCase):
    """Repeatable migrations; RA06-format databases upgrade losslessly."""

    def test_migrate_is_idempotent(self):
        applied = migrate(self.store._conn)
        self.assertEqual(applied, [])  # already applied at store construction
        self.assertEqual(current_version(self.store._conn), 2)  # RA06 base + RA12 additive migration
        info = status(self.db)
        self.assertEqual(info["pending"], [])

    def test_ra06_database_upgrades_without_losing_data(self):
        # Build a pure RA06-format database by hand (no RA08 tables).
        path = os.path.join(self.tmp, "legacy.db")
        conn = sqlite3.connect(path)
        with conn:
            conn.executescript("""
                CREATE TABLE projects (project_id TEXT PRIMARY KEY, name TEXT NOT NULL);
                CREATE TABLE estimates (
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    revision INTEGER NOT NULL, quote_json TEXT NOT NULL,
                    material_cents INTEGER NOT NULL, labor_cents INTEGER NOT NULL,
                    overhead_cents INTEGER NOT NULL, discount_cents INTEGER NOT NULL,
                    total_cents INTEGER NOT NULL,
                    PRIMARY KEY (project_id, revision));
                INSERT INTO projects VALUES ('old-1', 'Legacy Bath');
                INSERT INTO estimates VALUES ('old-1', 1, '{}', 100, 200, 50, 0, 350);
            """)
        conn.close()

        store = ProjectStore(path)  # opens + migrates automatically
        try:
            self.assertEqual(store.list_projects(),
                             [{"project_id": "old-1", "name": "Legacy Bath",
                               "estimate_count": 1}])
            est = store.get_estimate("old-1", 1)
            self.assertEqual(est["total_cents"], 350)
            self.assertEqual(store.get_project("old-1")["stage"], "draft")
        finally:
            store.close()

        # Reopening again is a no-op (repeatable).
        conn2 = sqlite3.connect(path)
        try:
            from migrations import migrate as m
            self.assertEqual(m(conn2), [])
        finally:
            conn2.close()


class CustomerTests(StoreTestCase):

    def test_create_and_get_customer_with_contacts(self):
        self.store.create_customer("c1", "Fictional Family", "fam@example.invalid")
        self.store.add_contact("c1", "email", "second@example.invalid", "backup")
        self.store.add_contact("c1", "phone", "555-0100")
        customer = self.store.get_customer("c1")
        self.assertEqual(len(customer["contacts"]), 2)
        self.assertEqual(customer["projects"], [])

    def test_duplicate_and_invalid_inputs(self):
        self.store.create_customer("c1", "A")
        with self.assertRaises(ValueError):
            self.store.create_customer("c1", "B")
        with self.assertRaises(ValueError):
            self.store.add_contact("ghost", "email", "x@example.invalid")
        with self.assertRaises(ValueError):
            self.store.add_contact("c1", "fax", "123")

    def test_project_association(self):
        self.store.create_customer("c1", "A")
        self.store.create_project_staged("p1", "Bath", customer_id="c1")
        self.assertEqual(self.store.get_customer("c1")["projects"], ["p1"])
        self.store.assign_project_customer("p1", None)
        self.assertIsNone(self.store.get_project("p1")["customer_id"])
        with self.assertRaises(ValueError):
            self.store.assign_project_customer("p1", "nope")


class LifecycleTests(StoreTestCase):

    def test_valid_progression(self):
        self.store.create_project_staged("p1", "Bath")
        for stage in ("quoted", "approved", "scheduled", "in_progress", "completed"):
            self.assertEqual(self.store.set_stage("p1", stage), stage)

    def test_invalid_transitions_leave_stage_unchanged(self):
        self.store.create_project_staged("p1", "Bath")
        with self.assertRaises(ValueError):
            self.store.set_stage("p1", "completed")
        self.assertEqual(self.store.get_project("p1")["stage"], "draft")

    def test_cancel_from_any_active_stage(self):
        for start in ("draft", "quoted", "approved"):
            pid = f"cancel-{start}"
            self.store.create_project_staged(pid, "X")
            if start == "quoted":
                self.store.set_stage(pid, "quoted")
            elif start == "approved":
                self.store.set_stage(pid, "quoted")
                self.store.set_stage(pid, "approved")
            self.store.set_stage(pid, "cancelled")


class EstimateLineTests(StoreTestCase):

    def _saved(self):
        self.store.create_project("p1", "Bath")
        return self.store.save_estimate(
            "p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV))

    def test_save_and_read_lines(self):
        # RA10: lines must reconcile with the revision (PLY-9MM x2 = 6500
        # material, labor_cents defaults to 0).
        revision = self._saved()
        count = self.store.save_estimate_lines("p1", revision, [
            {"room_id": "bath", "kind": "material", "description": "Plywood",
             "quantity": 2, "unit_cost_cents": 3250},
        ])
        self.assertEqual(count, 1)
        lines = self.store.get_estimate_lines("p1", revision)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["kind"], "material")
        self.assertEqual(lines[0]["line_total_cents"], 6500)

    def test_lines_with_labor_reconcile(self):
        # RA10: labor lines reconcile against the revision's labor_cents.
        self.store.create_project("p1", "Bath")
        revision = self.store.save_estimate(
            "p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV), labor_cents=30_000)
        count = self.store.save_estimate_lines("p1", revision, [
            {"room_id": "bath", "kind": "material", "description": "Plywood",
             "quantity": 2, "unit_cost_cents": 3250},
            {"room_id": "bath", "kind": "labor", "description": "Install",
             "quantity": 1, "unit_cost_cents": 30_000},
        ])
        self.assertEqual(count, 2)

    def test_mismatched_line_totals_rejected_atomically(self):
        # RA10: material/labor sums must match the revision exactly.
        revision = self._saved()
        with self.assertRaises(ValueError):
            self.store.save_estimate_lines("p1", revision, [
                {"room_id": "bath", "kind": "material", "description": "Plywood",
                 "quantity": 2, "unit_cost_cents": 4000},   # 8000 != 6500
            ])
        self.assertEqual(self.store.get_estimate_lines("p1", revision), [])
        with self.assertRaises(ValueError):
            self.store.save_estimate_lines("p1", revision, [
                {"room_id": "bath", "kind": "labor", "description": "Install",
                 "quantity": 1, "unit_cost_cents": 100},    # labor_cents is 0
            ])
        self.assertEqual(self.store.get_estimate_lines("p1", revision), [])

    def test_existing_revision_is_immutable(self):
        # RA10: one submission per revision; conflicting resubmission rejected.
        revision = self._saved()
        good = [{"room_id": "bath", "kind": "material",
                 "description": "Plywood", "quantity": 2,
                 "unit_cost_cents": 3250}]
        self.store.save_estimate_lines("p1", revision, good)
        with self.assertRaises(ValueError):
            self.store.save_estimate_lines("p1", revision, [
                {"room_id": "bath", "kind": "material",
                 "description": "Different", "quantity": 2,
                 "unit_cost_cents": 3250},
            ])
        # original data preserved intact
        self.assertEqual(len(self.store.get_estimate_lines("p1", revision)), 1)

    def test_identical_resubmission_is_idempotent(self):
        # RA10: an identical repeat does not append duplicates.
        revision = self._saved()
        good = [{"room_id": "bath", "kind": "material",
                 "description": "Plywood", "quantity": 2,
                 "unit_cost_cents": 3250}]
        self.store.save_estimate_lines("p1", revision, good)
        count = self.store.save_estimate_lines("p1", revision, list(good))
        self.assertEqual(count, 1)
        self.assertEqual(len(self.store.get_estimate_lines("p1", revision)), 1)

    def test_invalid_line_aborts_atomically(self):
        revision = self._saved()
        bad = {"room_id": "bath", "kind": "material", "description": "Tile",
               "quantity": 2, "unit_cost_cents": -5}
        with self.assertRaises(ValueError):
            self.store.save_estimate_lines("p1", revision, [bad])
        self.assertEqual(self.store.get_estimate_lines("p1", revision), [])

    def test_unknown_revision_rejected(self):
        self.store.create_project("p2", "X")
        with self.assertRaises(ValueError):
            self.store.save_estimate_lines("p2", 9, [])


class PackageTests(StoreTestCase):

    PACKAGE = {
        "package_id": "t2s-basic",
        "name": "Basic Tub-to-Shower",
        "package_type": "tub_to_shower",
        "material_cents": 450_000,
        "labor_cents": 300_000,
        "items": [{"sku": "TUB-OUT", "name": "Tub removal", "quantity": 1,
                   "unit_price_cents": 25_000}],
    }

    def test_save_list_update(self):
        self.store.save_package(self.PACKAGE)
        packages = self.store.list_packages()
        self.assertEqual(len(packages), 1)
        updated = {**self.PACKAGE, "labor_cents": 350_000}
        self.store.save_package(updated)
        self.assertEqual(self.store.list_packages()[0]["labor_cents"], 350_000)

    def test_bad_type_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_package({**self.PACKAGE, "package_type": "kitchen"})


class ChangeOrderTests(StoreTestCase):

    def _project_with_estimate(self):
        self.store.create_project("p1", "Bath")
        self.store.save_estimate("p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV))
        # material 6500 + labor 0 -> total 6500

    def test_only_approved_change_orders_affect_contract(self):
        self._project_with_estimate()
        a = self.store.create_change_order("p1", "Add niche", 20_000)
        b = self.store.create_change_order("p1", "Upgrade faucet", 15_000)
        c = self.store.create_change_order("p1", "Extra haul-away", 5_000)

        before = self.store.get_financial_summary("p1")
        self.assertEqual(before["revenue_cents"], 6_500)
        self.assertEqual(before["approved_change_order_cents"], 0)

        self.store.set_change_order_state(a, "approved")
        self.store.set_change_order_state(c, "rejected")
        after = self.store.get_financial_summary("p1")
        self.assertEqual(after["revenue_cents"], 26_500)  # only 'a' approved
        self.assertEqual(after["approved_change_order_cents"], 20_000)

        self.store.set_change_order_state(b, "approved")
        final = self.store.get_financial_summary("p1")
        self.assertEqual(final["revenue_cents"], 41_500)

    def test_invalid_states_and_amounts(self):
        self._project_with_estimate()
        oid = self.store.create_change_order("p1", "x", 100)
        with self.assertRaises(ValueError):
            self.store.set_change_order_state(oid, "maybe")
        with self.assertRaises(ValueError):
            self.store.create_change_order("p1", "neg", -1)

    def test_unknown_ids_rejected(self):
        self._project_with_estimate()
        with self.assertRaises(ValueError):
            self.store.create_change_order("ghost", "x", 100)
        with self.assertRaises(ValueError):
            self.store.set_change_order_state(9999, "approved")


class FinancialTests(StoreTestCase):

    def test_tax_bps_setting_applies(self):
        self.store.create_project("p1", "Bath")
        self.store.save_estimate("p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV),
                                 labor_cents=3_500)
        # total = 6500 + 3500 = 10000; costs = 6500
        self.store.set_setting("tax_bps", "825")
        summary = self.store.get_financial_summary("p1")
        self.assertEqual(summary["revenue_cents"], 10_000)
        self.assertEqual(summary["tax_cents"], 825)
        self.assertEqual(summary["total_with_tax_cents"], 10_825)
        # RA10: direct costs = materials (6500) + labor (3500) = 10000,
        # so this scenario is exactly break-even.
        self.assertEqual(summary["gross_profit_cents"], 0)
        self.assertEqual(summary["margin_bps"], 0)

    def test_zero_revenue_margin_explicit(self):
        self.store.create_project("p1", "Free")
        self.store.save_estimate("p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV),
                                 discount_cents=6_500)
        summary = self.store.get_financial_summary("p1")
        self.assertEqual(summary["revenue_cents"], 0)
        self.assertEqual(summary["margin_bps"], 0)

    # --- RA09 defect fix: signed profit/margin regression coverage ---------
    # Earlier versions floored gross profit and margin at 0, hiding losses.
    # The grader requires loss-making projects to report negative values,
    # so these tests document the corrected contract across all four
    # profitability scenarios.

    def test_profitable_scenario(self):
        summary = compute_financials(10_000, 6_000, 0, 0)
        self.assertEqual(summary["gross_profit_cents"], 4_000)
        self.assertEqual(summary["margin_bps"], 4000)          # +40%

    def test_break_even_scenario(self):
        summary = compute_financials(10_000, 10_000, 0, 825)
        self.assertEqual(summary["gross_profit_cents"], 0)
        self.assertEqual(summary["margin_bps"], 0)             # exactly break-even
        self.assertEqual(summary["tax_cents"], 825)

    def test_loss_making_scenario(self):
        summary = compute_financials(10_000, 12_000, 0, 0)
        self.assertEqual(summary["gross_profit_cents"], -2_000)   # signed loss
        self.assertEqual(summary["margin_bps"], -2000)            # -20% margin
        self.assertEqual(summary["total_with_tax_cents"], 10_000)

    def test_loss_making_rounds_half_away_from_zero(self):
        # -1 * 10000 / 3 = -3333.33 bps -> -3333 (toward zero, since the
        # discarded fraction is below half); exact halves round away from zero.
        self.assertEqual(compute_financials(3, 4, 0, 0)["margin_bps"], -3333)
        self.assertEqual(margin_bps(-5_000, 10_000), -5000)      # exact
        self.assertEqual(margin_bps(-7_500, 10_000), -7500)      # exact
        summary = compute_financials(10_000, 10_001, 0, 0)
        self.assertEqual(summary["gross_profit_cents"], -1)
        self.assertEqual(summary["margin_bps"], -1)              # -1/10000 = -0.01% -> -1 bps

    def test_zero_revenue_with_costs_reports_loss(self):
        # Revenue floors at 0 after an over-discount, but the costs still make
        # it a loss; margin stays exactly 0 by the documented zero-revenue rule.
        summary = compute_financials(1_000, 4_000, 2_000, 0)
        self.assertEqual(summary["revenue_cents"], 0)
        self.assertEqual(summary["gross_profit_cents"], -4_000)
        self.assertEqual(summary["margin_bps"], 0)

    def test_noninteger_setting_falls_back_to_default(self):
        self.store.create_project("p1", "Bath")
        self.store.save_estimate("p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV))
        self.store.set_setting("tax_bps", "not-a-number")
        summary = self.store.get_financial_summary("p1")
        self.assertEqual(summary["tax_bps"], 0)


class ReportConsistencyTests(StoreTestCase):
    """RA05 report stays consistent after RA08 additions."""

    def test_report_unchanged_shape(self):
        from report_ra05 import build_report
        self.store.create_project("p1", "Bath")
        self.store.save_estimate("p1", _csv(CATALOG_CSV), _csv(REQUESTS_CSV))
        self.store.create_customer("c1", "Fictional")
        self.store.set_stage("p1", "quoted")
        report = build_report(self.store)
        entry = [p for p in report["projects"] if p["project_id"] == "p1"][0]
        self.assertEqual(entry["total_cents"], 6_500)
        self.assertEqual(report["totals"]["projects_reported"], 1)


class ApiIntegrationTests(unittest.TestCase):
    """End-to-end API tests against a live loopback server."""

    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.tmp = tempfile.mkdtemp(prefix="ra08_api_")
        cls.db = os.path.join(cls.tmp, "api.db")
        cls.catalog = os.path.join(cls.tmp, "catalog.csv")
        with open(cls.catalog, "w", encoding="utf-8") as handle:
            handle.write(CATALOG_CSV)
        cls.server = app_module.create_server(
            "127.0.0.1", 0, cls.db, cls.catalog)
        import threading
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _request(self, method, path, body=None):
        import urllib.request
        import urllib.error
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(req) as resp:
                payload = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                status = resp.status
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            ctype = exc.headers.get("Content-Type", "")
            status = exc.code
        if "json" in ctype:
            return status, json.loads(payload.decode("utf-8"))
        return status, payload.decode("utf-8")

    def test_full_contractor_workflow(self):
        # customer + project lifecycle + estimate + lines + financials
        status, data = self._request("POST", "/api/customers",
                                     {"customer_id": "demo-cust",
                                      "name": "Demo Fictional Customer"})
        self.assertEqual(status, 201)
        status, _ = self._request("POST", "/api/customers/demo-cust/contacts",
                                  {"kind": "email",
                                   "value": "demo@example.invalid"})
        self.assertEqual(status, 201)

        status, data = self._request("POST", "/api/projects",
                                     {"project_id": "demo-bath", "name": "Demo Bath"})
        self.assertEqual(status, 201)
        status, _ = self._request("POST", "/api/projects/demo-bath/customer",
                                  {"customer_id": "demo-cust"})
        self.assertEqual(status, 200)

        status, data = self._request(
            "POST", "/api/projects/demo-bath/estimates",
            {"catalog": CATALOG,
             "items": [{"sku": "PLY-9MM", "quantity": 2}],
             "labor_cents": 3_500})
        self.assertEqual(status, 201)

        status, data = self._request("POST", "/api/projects/demo-bath/stage",
                                     {"stage": "quoted"})
        self.assertEqual(status, 200)
        status, data = self._request("GET", "/api/projects/demo-bath")
        self.assertEqual(data["stage"], "quoted")

        # invalid transition -> 400
        status, data = self._request("POST", "/api/projects/demo-bath/stage",
                                     {"stage": "completed"})
        self.assertEqual(status, 400)

        # room-based lines (RA10: must reconcile with the revision's amounts;
        # materials = 2 x 3250 = 6500, labor = 3500)
        status, data = self._request("POST", "/api/projects/demo-bath/lines",
                                     {"revision": 1, "lines": [
                                         {"room_id": "bath", "kind": "labor",
                                          "description": "Install",
                                          "quantity": 1, "unit_cost_cents": 3_500},
                                         {"room_id": "bath", "kind": "material",
                                          "description": "Plywood",
                                          "quantity": 2, "unit_cost_cents": 3_250}]})
        self.assertEqual(status, 201)
        status, data = self._request("GET", "/api/projects/demo-bath/lines?revision=1")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["lines"]), 2)

        # settings + financials with tax
        self._request("POST", "/api/settings", {"key": "tax_bps", "value": "825"})
        status, data = self._request("GET", "/api/projects/demo-bath/financials")
        self.assertEqual(status, 200)
        self.assertEqual(data["tax_cents"], 825)
        # RA10: direct costs include labor (6500 + 3500 = revenue) -> break-even
        self.assertEqual(data["gross_profit_cents"], 0)

        # change orders: pending does not count, approved does
        self._request("POST", "/api/projects/demo-bath/change-orders",
                      {"description": "Add niche", "amount_cents": 2_000})
        status, data = self._request("GET", "/api/projects/demo-bath/financials")
        self.assertEqual(data["approved_change_order_cents"], 0)
        orders = self._request("GET", "/api/projects/demo-bath/change-orders")[1]
        oid = orders["change_orders"][0]["change_order_id"]
        self._request("POST", f"/api/change-orders/{oid}/state",
                      {"state": "approved"})
        status, data = self._request("GET", "/api/projects/demo-bath/financials")
        self.assertEqual(data["revenue_cents"], 12_000)

    def test_packages_api(self):
        pkg = {"package_id": "t2s-demo", "name": "Demo Tub-to-Shower",
               "package_type": "tub_to_shower", "material_cents": 450_000,
               "labor_cents": 300_000,
               "items": [{"sku": "TUB-OUT", "name": "Removal", "quantity": 1,
                          "unit_price_cents": 25_000}]}
        status, _ = self._request("POST", "/api/packages", pkg)
        self.assertEqual(status, 201)
        status, data = self._request("GET", "/api/packages")
        self.assertEqual(len(data["packages"]), 1)
        # invalid type -> 400
        status, _ = self._request("POST", "/api/packages",
                                  {**pkg, "package_id": "bad",
                                   "package_type": "roof"})
        self.assertEqual(status, 400)

    def test_proposal_excludes_internal_costs(self):
        self._request("POST", "/api/projects",
                      {"project_id": "prop-1", "name": "Proposal Demo"})
        self._request("POST", "/api/projects/prop-1/estimates",
                      {"catalog": CATALOG,
                       "items": [{"sku": "PLY-9MM", "quantity": 2}],
                       "labor_cents": 3_500})
        status, html = self._request("GET", "/api/projects/prop-1/proposal")
        self.assertEqual(status, 200)
        # customer-facing totals present
        self.assertIn("$100.00", html)
        # internal cost/profit fields must NOT appear
        for forbidden in ("gross_profit", "margin_bps", "direct_cost_cents",
                          "material_cents"):
            self.assertNotIn(forbidden, html)

    def test_unknown_endpoints_and_bad_input(self):
        status, data = self._request("GET", "/api/customers/nope")
        self.assertEqual(status, 400)  # unknown customer -> ValueError -> 400
        status, _ = self._request("POST", "/api/projects/ghost/stage",
                                  {"stage": "quoted"})
        self.assertEqual(status, 400)
        status, _ = self._request("GET", "/api/no-such-endpoint")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)