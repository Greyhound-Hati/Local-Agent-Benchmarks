#!/usr/bin/env python3
"""Inventory and project-material estimating tool.

Reads a product catalog CSV and a material-request CSV, combines repeated
request SKUs, computes shortages and costs in integer cents, and emits a
JSON quote. Standard library only.

Usage:
    python quote.py catalog.csv requests.csv
"""

import csv
import json
import sys


CATALOG_COLUMNS = ("sku", "name", "available", "unit_price_cents")
REQUEST_COLUMNS = ("sku", "quantity")


def _parse_int(value, field):
    """Parse a strict integer; raise ValueError on anything else."""
    if value is None:
        raise ValueError(f"{field}: missing value (short CSV row)")
    text = value.strip()
    try:
        return int(text)
    except (TypeError, ValueError):
        raise ValueError(f"{field}: invalid integer {value!r}")


def load_catalog(path):
    """Read and validate the catalog CSV. Returns {sku: row dict}."""
    catalog = {}
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in CATALOG_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                "catalog is missing required column(s): " + ", ".join(missing)
            )
        for line_no, row in enumerate(reader, start=2):
            sku = (row["sku"] or "").strip()
            name = (row["name"] or "").strip()
            if not sku:
                raise ValueError(f"catalog line {line_no}: empty SKU")
            if not name:
                raise ValueError(f"catalog line {line_no}: empty name")
            available = _parse_int(row["available"], f"catalog line {line_no} available")
            price = _parse_int(row["unit_price_cents"], f"catalog line {line_no} unit_price_cents")
            if available < 0:
                raise ValueError(f"catalog line {line_no}: negative available ({available})")
            if price < 0:
                raise ValueError(f"catalog line {line_no}: negative unit_price_cents ({price})")
            if sku in catalog:
                raise ValueError(f"catalog line {line_no}: duplicate SKU {sku!r}")
            catalog[sku] = {
                "sku": sku,
                "name": name,
                "available": available,
                "unit_price_cents": price,
            }
    return catalog


def load_requests(path):
    """Read and validate the requests CSV. Returns combined {sku: quantity}."""
    quantities = {}
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUEST_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                "requests is missing required column(s): " + ", ".join(missing)
            )
        for line_no, row in enumerate(reader, start=2):
            sku = (row["sku"] or "").strip()
            if not sku:
                raise ValueError(f"requests line {line_no}: empty SKU")
            quantity = _parse_int(row["quantity"], f"requests line {line_no} quantity")
            if quantity <= 0:
                raise ValueError(
                    f"requests line {line_no}: quantity must be > 0 (got {quantity})"
                )
            quantities[sku] = quantities.get(sku, 0) + quantity
    return quantities


def build_quote(catalog_csv, requests_csv):
    """Build a quote from catalog and request CSV file paths.

    Returns {"items": [...], "total_cost_cents": int, "all_available": bool}.
    Raises ValueError on any invalid input.
    """
    catalog = load_catalog(catalog_csv)
    quantities = load_requests(requests_csv)

    items = []
    total_cost_cents = 0
    all_available = True

    for sku in sorted(quantities):
        if sku not in catalog:
            raise ValueError(f"requests: unknown SKU {sku!r}")
        entry = catalog[sku]
        quantity = quantities[sku]
        shortage = max(0, quantity - entry["available"])
        line_total_cents = entry["unit_price_cents"] * quantity
        if shortage > 0:
            all_available = False
        total_cost_cents += line_total_cents
        items.append({
            "sku": sku,
            "name": entry["name"],
            "quantity": quantity,
            "available": entry["available"],
            "shortage": shortage,
            "unit_price_cents": entry["unit_price_cents"],
            "line_total_cents": line_total_cents,
        })

    return {
        "items": items,
        "total_cost_cents": total_cost_cents,
        "all_available": all_available,
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print("usage: python quote.py catalog.csv requests.csv", file=sys.stderr)
        return 2
    try:
        quote = build_quote(argv[0], argv[1])
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    json.dump(quote, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())