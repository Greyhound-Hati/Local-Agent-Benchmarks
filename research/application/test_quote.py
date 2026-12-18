#!/usr/bin/env python3
"""Tests for quote.py — standard library only (unittest)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

import quote

HERE = os.path.dirname(os.path.abspath(__file__))


def write_csv(directory, name, content):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
    return path


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def build(self, catalog_rows, request_rows,
              catalog_header="sku,name,available,unit_price_cents",
              request_header="sku,quantity"):
        catalog = write_csv(
            self.tmp.name, "catalog.csv", catalog_header + "\n" + catalog_rows)
        requests = write_csv(
            self.tmp.name, "requests.csv", request_header + "\n" + request_rows)
        return quote.build_quote(catalog, requests)

    # --- normal operation -------------------------------------------------

    def test_simple_quote(self):
        result = self.build("B1,Bolt,100,25\n", "B1,40\n")
        self.assertEqual(result["items"], [{
            "sku": "B1", "name": "Bolt", "quantity": 40, "available": 100,
            "shortage": 0, "unit_price_cents": 25, "line_total_cents": 1000,
        }])
        self.assertEqual(result["total_cost_cents"], 1000)
        self.assertTrue(result["all_available"])

    def test_items_sorted_by_sku(self):
        result = self.build(
            "Z9,Zed,10,1\nA1,Ace,10,2\nM5,Mid,10,3\n",
            "M5,1\nA1,1\nZ9,1\n")
        self.assertEqual([i["sku"] for i in result["items"]], ["A1", "M5", "Z9"])

    def test_combined_requests(self):
        result = self.build("B1,Bolt,100,25\n", "B1,40\nB1,60\n")
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["quantity"], 100)
        self.assertEqual(result["items"][0]["line_total_cents"], 2500)

    def test_shortage(self):
        result = self.build("B1,Bolt,30,10\n", "B1,50\n")
        item = result["items"][0]
        self.assertEqual(item["shortage"], 20)
        # cost is for the full requested quantity
        self.assertEqual(item["line_total_cents"], 500)
        self.assertFalse(result["all_available"])

    def test_boundary_quantity_equals_available(self):
        result = self.build("B1,Bolt,50,10\n", "B1,50\n")
        self.assertEqual(result["items"][0]["shortage"], 0)
        self.assertTrue(result["all_available"])

    def test_zero_price_and_zero_available(self):
        result = self.build("FREE,Freebie,0,0\n", "FREE,3\n")
        item = result["items"][0]
        self.assertEqual(item["line_total_cents"], 0)
        self.assertEqual(item["shortage"], 3)
        self.assertFalse(result["all_available"])

    def test_empty_requests(self):
        result = self.build("B1,Bolt,10,5\n", "")
        self.assertEqual(result["items"], [])
        self.assertEqual(result["total_cost_cents"], 0)
        self.assertTrue(result["all_available"])

    def test_integer_arithmetic_no_floats(self):
        result = self.build("P1,Piece,7,33\n", "P1,7\n")
        self.assertEqual(result["total_cost_cents"], 231)
        self.assertIsInstance(result["total_cost_cents"], int)

    # --- validation errors --------------------------------------------------

    def assert_value_error(self, catalog_rows, request_rows, **kwargs):
        with self.assertRaises(ValueError):
            self.build(catalog_rows, request_rows, **kwargs)

    def test_duplicate_catalog_sku(self):
        self.assert_value_error("B1,Bolt,5,1\nB1,Dup,5,1\n", "B1,1\n")

    def test_unknown_request_sku(self):
        self.assert_value_error("B1,Bolt,5,1\n", "NOPE,1\n")

    def test_missing_catalog_column(self):
        self.assert_value_error(
            "B1,Bolt,100\n", "B1,1\n", catalog_header="sku,name,available")

    def test_missing_request_column(self):
        self.assert_value_error(
            "B1,Bolt,100,5\n", "B1\n", request_header="sku")

    def test_empty_sku_in_catalog(self):
        self.assert_value_error(",Bolt,100,5\n", "")

    def test_empty_name_in_catalog(self):
        self.assert_value_error("B1,,100,5\n", "")

    def test_empty_sku_in_requests(self):
        self.assert_value_error("B1,Bolt,100,5\n", ",3\n")

    def test_invalid_integer_available(self):
        self.assert_value_error("B1,Bolt,abc,5\n", "B1,1\n")

    def test_invalid_integer_price(self):
        self.assert_value_error("B1,Bolt,5,x\n", "B1,1\n")

    def test_invalid_integer_quantity(self):
        self.assert_value_error("B1,Bolt,5,1\n", "B1,two\n")

    def test_short_catalog_row(self):
        # row with fewer fields than the header -> missing values are None
        self.assert_value_error("B1,Bolt\n", "B1,1\n")

    def test_short_request_row(self):
        self.assert_value_error("B1,Bolt,5,1\n", "B1\n")

    def test_negative_available(self):
        self.assert_value_error("B1,Bolt,-5,5\n", "")

    def test_negative_price(self):
        self.assert_value_error("B1,Bolt,5,-1\n", "")

    def test_quantity_zero_or_negative(self):
        self.assert_value_error("B1,Bolt,5,1\n", "B1,0\n")
        self.assert_value_error("B1,Bolt,5,1\n", "B1,-3\n")

    # --- CLI -----------------------------------------------------------------

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(HERE, "quote.py"), *args],
            capture_output=True, text=True)

    def test_cli_success(self):
        result = self.run_cli(
            os.path.join(HERE, "sample_catalog.csv"),
            os.path.join(HERE, "sample_requests.csv"))
        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertIn("items", payload)
        # sample data includes a shortage (PAINT-WHT: needs 10, has 8)
        self.assertFalse(payload["all_available"])
        paint = next(i for i in payload["items"] if i["sku"] == "PAINT-WHT")
        self.assertEqual(paint["shortage"], 2)

    def test_cli_invalid_input_exit_2(self):
        catalog = write_csv(self.tmp.name, "bad.csv", "sku,name,available\nB1,Bolt,5\n")
        requests = write_csv(self.tmp.name, "req.csv", "sku,quantity\nB1,1\n")
        result = self.run_cli(catalog, requests)
        self.assertEqual(result.returncode, 2)
        self.assertIn("error:", result.stderr)

    def test_cli_wrong_arg_count_exit_2(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)


if __name__ == "__main__":
    unittest.main()