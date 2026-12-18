#!/usr/bin/env python3
"""Automated tests for report_ra05.py. Standard library only."""

import os
import shutil
import tempfile
import unittest

from projects import ProjectStore
from report_ra05 import build_report, format_report


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(header + "\n")
        for r in rows:
            f.write(",".join(str(x) for x in r) + "\n")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ra05_report_test_")
        self.db = os.path.join(self.tmp, "test.db")
        self.cat = os.path.join(self.tmp, "cat.csv")
        self.req = os.path.join(self.tmp, "req.csv")
        write_csv(self.cat, "sku,name,available,unit_price_cents", [
            ("A1", "Widget A", 100, 250),
            ("B2", "Widget B", 5, 1000),
        ])
        # Repeated SKU lines: A1 x3 + A1 x2 = 5 -> 1250; B2 x6 -> shortage 1.
        write_csv(self.req, "sku,quantity", [("A1", 3), ("A1", 2), ("B2", 6)])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _store_with_data(self):
        store = ProjectStore(self.db)
        store.create_project("p-b", "Beta build")     # out of ID order on purpose
        store.create_project("p-a", "Alpha build")
        store.create_project("p-empty", "No estimates yet")
        # p-b: rev 1 then rev 2 (latest = rev 2 with discount)
        store.save_estimate("p-b", self.cat, self.req,
                            labor_cents=5000, overhead_cents=1000)
        store.save_estimate("p-b", self.cat, self.req,
                            labor_cents=6000, overhead_cents=2000,
                            discount_cents=1500)
        # p-a: single revision, no adjustments
        store.save_estimate("p-a", self.cat, self.req)
        return store

    def test_latest_revision_and_amounts(self):
        store = self._store_with_data()
        try:
            report = build_report(store)
            by_id = {p["project_id"]: p for p in report["projects"]}
            b = by_id["p-b"]
            # materials = 5*250 + 6*1000 = 7250 (computed independently here)
            self.assertEqual(b["revision"], 2)
            self.assertEqual(b["material_cents"], 7250)
            self.assertEqual(b["labor_cents"], 6000)
            self.assertEqual(b["overhead_cents"], 2000)
            self.assertEqual(b["discount_cents"], 1500)
            self.assertEqual(b["total_cents"], 7250 + 6000 + 2000 - 1500)
            a = by_id["p-a"]
            self.assertEqual(a["revision"], 1)
            self.assertEqual(a["total_cents"], 7250)
        finally:
            store.close()

    def test_projects_sorted_by_id(self):
        store = self._store_with_data()
        try:
            report = build_report(store)
            ids = [p["project_id"] for p in report["projects"]]
            self.assertEqual(ids, sorted(ids))
        finally:
            store.close()

    def test_projects_without_estimates_are_skipped(self):
        store = self._store_with_data()
        try:
            report = build_report(store)
            self.assertEqual([s["project_id"] for s in report["skipped"]],
                             ["p-empty"])
            self.assertEqual(report["totals"]["projects_skipped"], 1)
            self.assertNotIn("p-empty",
                             [p["project_id"] for p in report["projects"]])
        finally:
            store.close()

    def test_grand_totals(self):
        store = self._store_with_data()
        try:
            report = build_report(store)
            t = report["totals"]
            # Independent expectations from the fixtures above.
            self.assertEqual(t["projects_reported"], 2)
            self.assertEqual(t["material_cents"], 7250 * 2)
            self.assertEqual(t["labor_cents"], 6000)
            self.assertEqual(t["overhead_cents"], 2000)
            self.assertEqual(t["discount_cents"], 1500)
            self.assertEqual(t["total_cents"], 7250 * 2 + 6000 + 2000 - 1500)
        finally:
            store.close()

    def test_all_values_are_integers(self):
        store = self._store_with_data()
        try:
            report = build_report(store)
            for p in report["projects"]:
                for key in ("material_cents", "labor_cents", "overhead_cents",
                            "discount_cents", "total_cents"):
                    self.assertIsInstance(p[key], int)
            for key, value in report["totals"].items():
                self.assertIsInstance(value, int)
        finally:
            store.close()

    def test_empty_store(self):
        store = ProjectStore(self.db)
        try:
            report = build_report(store)
            self.assertEqual(report["projects"], [])
            self.assertEqual(report["skipped"], [])
            self.assertEqual(report["totals"]["total_cents"], 0)
            self.assertEqual(report["totals"]["projects_reported"], 0)
        finally:
            store.close()

    def test_format_report_contains_key_values(self):
        store = self._store_with_data()
        try:
            text = format_report(build_report(store))
            self.assertIn("p-b", text)
            self.assertIn("total=13750", text)      # 7250+6000+2000-1500
            self.assertIn("skipped", text)
            self.assertIn("TOTALS over 2 projects", text)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()