#!/usr/bin/env python3
"""Tests for projects.py — standard library only (unittest)."""

import csv
import os
import subprocess
import sys
import tempfile
import unittest

from projects import ProjectStore

HERE = os.path.dirname(os.path.abspath(__file__))

CATALOG_V1 = ("sku,name,available,unit_price_cents\n"
              "B1,Bolt,100,25\n")
CATALOG_V2 = ("sku,name,available,unit_price_cents\n"
              "B1,Bolt,100,30\n")  # price changed: 25 -> 30 cents
REQUESTS = "sku,quantity\nB1,4\n"


def write_csv(directory, name, content):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
    return path


class ProjectStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = os.path.join(self.tmp.name, "projects.db")

    def open_store(self):
        store = ProjectStore(self.db_path)
        self.addCleanup(store.close)
        return store

    def catalog(self, content=CATALOG_V1):
        return write_csv(self.tmp.name, "catalog.csv", content)

    def requests(self, content=REQUESTS):
        return write_csv(self.tmp.name, "requests.csv", content)

    # --- persistence -------------------------------------------------------

    def test_persistence_across_reopened_connections(self):
        store = self.open_store()
        store.create_project("p1", "Shed Build")
        revision = store.save_estimate("p1", self.catalog(), self.requests())
        store.close()

        reopened = ProjectStore(self.db_path)
        self.addCleanup(reopened.close)
        estimate = reopened.get_estimate("p1")
        self.assertEqual(estimate["revision"], revision)
        self.assertEqual(estimate["total_cents"], 100)
        self.assertEqual([p["project_id"] for p in reopened.list_projects()],
                         ["p1"])

    def test_multiple_projects(self):
        store = self.open_store()
        store.create_project("b", "Beta")
        store.create_project("a", "Alpha")
        store.save_estimate("a", self.catalog(), self.requests())
        store.save_estimate("b", self.catalog(), self.requests())
        summaries = store.list_projects()
        self.assertEqual([p["project_id"] for p in summaries], ["a", "b"])
        self.assertEqual(summaries[0]["estimate_count"], 1)

    def test_list_projects_sorted_and_summarized(self):
        store = self.open_store()
        store.create_project("zeta", "Z")
        store.create_project("alpha", "A")
        summaries = store.list_projects()
        self.assertEqual([p["project_id"] for p in summaries],
                         ["alpha", "zeta"])
        self.assertEqual(summaries[0]["name"], "A")
        self.assertEqual(summaries[0]["estimate_count"], 0)

    # --- revisions ----------------------------------------------------------

    def test_revision_history_sequential(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        self.assertEqual(store.save_estimate("p1", self.catalog(),
                                             self.requests()), 1)
        self.assertEqual(store.save_estimate("p1", self.catalog(),
                                             self.requests()), 2)
        latest = store.get_estimate("p1")
        self.assertEqual(latest["revision"], 2)
        self.assertEqual(store.get_estimate("p1", revision=1)["revision"], 1)

    def test_revisions_start_at_one_per_project(self):
        store = self.open_store()
        store.create_project("p1", "One")
        store.create_project("p2", "Two")
        store.save_estimate("p1", self.catalog(), self.requests())
        self.assertEqual(
            store.save_estimate("p2", self.catalog(), self.requests()), 1)

    def test_changed_catalog_prices_do_not_alter_old_revisions(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        store.save_estimate("p1", self.catalog(CATALOG_V1), self.requests())
        store.save_estimate("p1", self.catalog(CATALOG_V2), self.requests())

        first = store.get_estimate("p1", revision=1)
        second = store.get_estimate("p1", revision=2)
        # snapshot of the old price survives the catalog change
        self.assertEqual(first["material_cents"], 100)   # 4 x 25
        self.assertEqual(second["material_cents"], 120)  # 4 x 30

    def test_get_estimate_unknown_revision(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        store.save_estimate("p1", self.catalog(), self.requests())
        with self.assertRaises(ValueError):
            store.get_estimate("p1", revision=99)

    def test_get_estimate_no_revisions(self):
        store = self.open_store()
        store.create_project("p1", "Empty")
        with self.assertRaises(ValueError):
            store.get_estimate("p1")

    # --- totals -------------------------------------------------------------

    def test_total_formula_and_snapshot_fields(self):
        store = self.open_store()
        store.create_project("p1", "Deck")
        revision = store.save_estimate(
            "p1", self.catalog(), self.requests(),
            labor_cents=5000, overhead_cents=1250, discount_cents=750)
        estimate = store.get_estimate("p1", revision)
        # materials 4 x 25 = 100; total = 100 + 5000 + 1250 - 750
        self.assertEqual(estimate["material_cents"], 100)
        self.assertEqual(estimate["labor_cents"], 5000)
        self.assertEqual(estimate["overhead_cents"], 1250)
        self.assertEqual(estimate["discount_cents"], 750)
        self.assertEqual(estimate["total_cents"], 5600)
        # complete quote snapshot preserved
        self.assertEqual(estimate["quote"]["total_cost_cents"], 100)
        self.assertTrue(estimate["quote"]["all_available"])

    def test_exact_integer_arithmetic(self):
        store = self.open_store()
        store.create_project("p1", "Odd amounts")
        revision = store.save_estimate(
            "p1", self.catalog(), self.requests(), labor_cents=33)
        estimate = store.get_estimate("p1", revision)
        self.assertEqual(estimate["total_cents"], 133)
        for key in ("material_cents", "labor_cents", "overhead_cents",
                    "discount_cents", "total_cents"):
            self.assertIsInstance(estimate[key], int)

    def test_discount_equal_to_subtotal_allowed(self):
        store = self.open_store()
        store.create_project("p1", "Free labor")
        revision = store.save_estimate(
            "p1", self.catalog(), self.requests(), discount_cents=100)
        self.assertEqual(store.get_estimate("p1", revision)["total_cents"], 0)

    # --- invalid input ------------------------------------------------------

    def test_empty_or_missing_project_id(self):
        store = self.open_store()
        for bad in ("", "   ", None, 42):
            with self.assertRaises(ValueError):
                store.create_project(bad, "Name")

    def test_empty_project_name(self):
        store = self.open_store()
        for bad in ("", "   ", None):
            with self.assertRaises(ValueError):
                store.create_project("p1", bad)

    def test_duplicate_project_id(self):
        store = self.open_store()
        store.create_project("p1", "First")
        with self.assertRaises(ValueError):
            store.create_project("p1", "Second")

    def test_save_to_nonexistent_project(self):
        store = self.open_store()
        with self.assertRaises(ValueError):
            store.save_estimate("ghost", self.catalog(), self.requests())

    def test_negative_amounts_rejected(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        for kwargs in ({"labor_cents": -1}, {"overhead_cents": -5},
                       {"discount_cents": -10}):
            with self.assertRaises(ValueError):
                store.save_estimate("p1", self.catalog(), self.requests(),
                                    **kwargs)

    def test_discount_exceeding_subtotal(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        with self.assertRaises(ValueError):
            store.save_estimate("p1", self.catalog(), self.requests(),
                                labor_cents=50, discount_cents=200)

    def test_invalid_quote_input_raises(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        bad_requests = write_csv(self.tmp.name, "bad.csv", "sku,quantity\nB1,0\n")
        with self.assertRaises(ValueError):
            store.save_estimate("p1", self.catalog(), bad_requests)

    # --- atomic failure -----------------------------------------------------

    def test_failed_save_creates_no_partial_revision(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        store.save_estimate("p1", self.catalog(), self.requests())  # rev 1 ok

        bad_requests = write_csv(self.tmp.name, "bad.csv", "sku,quantity\nB1,0\n")
        with self.assertRaises(ValueError):
            store.save_estimate("p1", self.catalog(), bad_requests)
        with self.assertRaises(ValueError):
            store.save_estimate(
                "p1", self.catalog(), self.requests(), discount_cents=99999)

        # still exactly one revision; next save is revision 2
        self.assertEqual(store.get_estimate("p1")["revision"], 1)
        self.assertEqual(
            store.save_estimate("p1", self.catalog(), self.requests()), 2)

    # --- export -------------------------------------------------------------

    def test_export_writes_item_level_csv(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        revision = store.save_estimate(
            "p1", self.catalog(CATALOG_V1),
            write_csv(self.tmp.name, "r.csv", "sku,quantity\nB1,2\nB1,3\n"))
        out = os.path.join(self.tmp.name, "export.csv")
        store.export_estimate("p1", revision, out)

        with open(out, newline="", encoding="utf-8") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0], ["sku", "name", "quantity", "available",
                                   "shortage", "unit_price_cents",
                                   "line_total_cents"])
        self.assertEqual(rows[1], ["B1", "Bolt", "5", "100", "0", "25", "125"])

    def test_export_unknown_revision_raises(self):
        store = self.open_store()
        store.create_project("p1", "Renovation")
        store.save_estimate("p1", self.catalog(), self.requests())
        out = os.path.join(self.tmp.name, "export.csv")
        with self.assertRaises(ValueError):
            store.export_estimate("p1", 7, out)

    # --- CLI -----------------------------------------------------------------

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "projects.py"), *args],
            capture_output=True, text=True)

    def test_cli_round_trip(self):
        db = os.path.join(self.tmp.name, "cli.db")
        result = self.run_cli("create", db, "p1", "Demo Project")
        self.assertEqual(result.returncode, 0)

        result = self.run_cli(
            "save", db, "p1",
            os.path.join(HERE, "sample_catalog.csv"),
            os.path.join(HERE, "sample_requests.csv"),
            "--labor-cents", "1000")
        self.assertEqual(result.returncode, 0)
        self.assertIn("revision 1", result.stdout)

        result = self.run_cli("view", db, "p1")
        self.assertEqual(result.returncode, 0)
        payload = __import__("json").loads(result.stdout)
        self.assertEqual(payload["revision"], 1)
        self.assertEqual(payload["labor_cents"], 1000)

        result = self.run_cli("list", db)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Demo Project", result.stdout)

        out = os.path.join(self.tmp.name, "export.csv")
        result = self.run_cli("export", db, "p1", "1", out)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(os.path.exists(out))

    def test_cli_error_exit_2(self):
        db = os.path.join(self.tmp.name, "cli.db")
        result = self.run_cli("view", db, "missing")
        self.assertEqual(result.returncode, 2)
        self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()