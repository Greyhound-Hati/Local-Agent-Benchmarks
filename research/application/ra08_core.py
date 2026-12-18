#!/usr/bin/env python3
"""RA08 business rules: money math, tax simulation, lifecycle, packages.

Standard library only. All money is integer cents; simulated tax rates are
integer basis points (1 bp = 0.01%). Deterministic rounding rules:

- Tax on an amount: ``tax_cents = round_half_up(amount * bps / 10_000)``
  where round-half-up means a remainder of exactly half rounds away from zero
  for positive amounts (amounts here are never negative).
- Margin percentage: ``round_half_up(gross_profit_cents * 10_000 // revenue_cents)``
  basis points, rounded half-away-from-zero for positive and negative values;
  when revenue is 0 the margin is defined as exactly 0 bps.

Gross profit = contract value EXCLUDING tax − estimated direct costs
(materials + direct installation labor); it is signed and may be negative on a
loss. Overhead reduces revenue but never counts as direct costs. Because the
cost inputs are estimates, the metric is an ESTIMATE of profitability, not
actual job profit.

Lifecycle stages: draft → quoted → approved → scheduled → in_progress →
completed, with cancelled reachable from any non-terminal stage. Only the
listed transitions are allowed; anything else raises ValueError.
"""

import csv
import io
import os

LIFECYCLE_STAGES = ("draft", "quoted", "approved", "scheduled",
                    "in_progress", "completed", "cancelled")

ALLOWED_TRANSITIONS = {
    "draft": {"quoted", "cancelled"},
    "quoted": {"approved", "cancelled"},
    "approved": {"scheduled", "cancelled"},
    "scheduled": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": {"cancelled"},
    "cancelled": set(),
}

PACKAGE_TYPES = ("tub_to_shower", "replacement_shower", "replacement_bathtub")

BPS_DENOM = 10_000


def round_half_up_div(numerator, denominator):
    """Integer division with deterministic half-away-from-zero rounding.

    Returns ``(quotient, remainder)`` such that
    ``numerator == quotient * denominator + remainder`` and the remainder has
    the same sign as (or is zero against) ``denominator``. A remainder of
    exactly half the denominator rounds away from zero for both signs, so
    ``round_half_up_div(5, 2) == (3, -1)`` and
    ``round_half_up_div(-5, 2) == (-3, 1)``.
    """
    if denominator <= 0:
        raise ValueError("denominator must be > 0")
    quotient = abs(numerator) // denominator
    remainder = abs(numerator) % denominator
    if numerator < 0:
        quotient = -quotient
    if remainder * 2 >= denominator:
        quotient += 1 if numerator >= 0 else -1
    return quotient, numerator - quotient * denominator


def tax_cents(amount_cents, tax_bps):
    """Simulated tax on `amount_cents` at `tax_bps` basis points.

    Raises ValueError on negative amounts or out-of-range rates (0..5000 bps).
    """
    _require_nonneg_int(amount_cents, "amount_cents")
    _require_tax_bps(tax_bps)
    quotient, _ = round_half_up_div(amount_cents * tax_bps, BPS_DENOM)
    return quotient


def margin_bps(gross_profit_cents, revenue_cents):
    """Gross margin in basis points; exactly 0 when revenue is 0.

    Supports signed values: a loss (negative gross profit) yields a negative
    margin rounded half-away-from-zero. Raises ValueError on negative revenue;
    non-integer profit is rejected.
    """
    _require_nonneg_int(revenue_cents, "revenue_cents")
    if not isinstance(gross_profit_cents, int) or isinstance(gross_profit_cents, bool):
        raise ValueError("gross_profit_cents: must be an integer number of cents")
    if revenue_cents == 0:
        return 0
    # RA10: with nonnegative direct costs, gross profit can never exceed
    # revenue; keep the upper-bound guard explicit while allowing losses.
    if gross_profit_cents > revenue_cents:
        raise ValueError("gross_profit_cents exceeds revenue_cents")
    quotient, _ = round_half_up_div(gross_profit_cents * BPS_DENOM, revenue_cents)
    return quotient


def compute_financials(revenue_cents, direct_cost_cents, discount_cents,
                       tax_bps):
    """Build the RA08 financial summary dict from integer-cent inputs.

    revenue_cents is the pre-discount contract value EXCLUDING tax and
    approved change orders. The reported revenue is revenue minus discount
    (floored at 0 when a discount exceeds it, so fully-discounted projects
    still produce a summary with margin explicitly 0). Gross profit is
    revenue minus direct costs and may be negative when the project makes a
    loss; margin_bps is correspondingly signed. Raises ValueError on invalid
    input.
    """
    _require_nonneg_int(revenue_cents, "revenue_cents")
    _require_nonneg_int(direct_cost_cents, "direct_cost_cents")
    _require_nonneg_int(discount_cents, "discount_cents")
    _require_tax_bps(tax_bps)

    revenue_cents = max(revenue_cents - discount_cents, 0)
    gross_profit = revenue_cents - direct_cost_cents
    tax = tax_cents(revenue_cents, tax_bps)
    return {
        "revenue_cents": revenue_cents,
        "discount_cents": discount_cents,
        "direct_cost_cents": direct_cost_cents,
        "tax_bps": tax_bps,
        "tax_cents": tax,
        "total_with_tax_cents": revenue_cents + tax,
        "gross_profit_cents": gross_profit,
        "margin_bps": margin_bps(gross_profit, revenue_cents),
    }


def validate_transition(current_stage, new_stage):
    """Raise ValueError unless `current_stage -> new_stage` is allowed."""
    if current_stage not in ALLOWED_TRANSITIONS:
        raise ValueError(f"unknown stage: {current_stage!r}")
    if new_stage not in LIFECYCLE_STAGES:
        raise ValueError(f"unknown stage: {new_stage!r}")
    if new_stage not in ALLOWED_TRANSITIONS[current_stage]:
        raise ValueError(
            f"invalid lifecycle transition: {current_stage} -> {new_stage}")
    return new_stage


def validate_package(package_type, material_cents, labor_cents):
    """Validate a service-package configuration; return normalized values."""
    if package_type not in PACKAGE_TYPES:
        raise ValueError(
            f"package_type must be one of {', '.join(PACKAGE_TYPES)}")
    _require_nonneg_int(material_cents, "material_cents")
    _require_nonneg_int(labor_cents, "labor_cents")
    return package_type, material_cents, labor_cents


def build_package_csv(package):
    """Render a package dict to catalog-CSV text (for quote.py consumption).

    `package` needs: sku, name, quantity, unit_price_cents. Raises ValueError
    on invalid fields; duplicate SKUs within one package are rejected.
    """
    if not isinstance(package, dict):
        raise ValueError("package: must be an object")
    rows = package.get("items")
    if not isinstance(rows, list) or not rows:
        raise ValueError("package items: must be a nonempty list")
    if len(rows) > 500:
        raise ValueError("package items: too many lines (max 500)")
    seen = set()
    out_rows = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"package item {i}: must be an object")
        sku = _require_text(row.get("sku"), f"package item {i} sku", 100)
        name = _require_text(row.get("name"), f"package item {i} name", 200)
        quantity = row.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValueError(f"package item {i} quantity: must be an integer")
        if quantity <= 0:
            raise ValueError(
                f"package item {i} quantity: must be > 0 (got {quantity})")
        price = row.get("unit_price_cents")
        _require_nonneg_int(price, f"package item {i} unit_price_cents")
        if sku in seen:
            raise ValueError(f"package: duplicate SKU {sku!r}")
        seen.add(sku)
        out_rows.append((sku, name, quantity, price))

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(("sku", "name", "unit_price_cents"))
    for sku, name, _qty, price in out_rows:
        writer.writerow([sku, name, price])
    return buf.getvalue()


def package_line_total_cents(package):
    """Sum of quantity * unit_price_cents over a package's items."""
    total = 0
    for row in package.get("items", []):
        total += int(row["quantity"]) * int(row["unit_price_cents"])
    return total


def load_packages(path):
    """Read a service-package JSON file: {"packages": [package, ...]}.

    Each package: {package_id, name, package_type, material_cents,
    labor_cents, items: [{sku, name, quantity, unit_price_cents}, ...]}.
    Raises ValueError on any invalid entry.
    """
    import json
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or not isinstance(data.get("packages"), list):
        raise ValueError("packages file: must be an object with a 'packages' list")
    packages = []
    seen = set()
    for i, pkg in enumerate(data["packages"]):
        if not isinstance(pkg, dict):
            raise ValueError(f"package {i}: must be an object")
        package_id = _require_text(pkg.get("package_id"), f"package {i} package_id", 100)
        name = _require_text(pkg.get("name"), f"package {i} name", 200)
        package_type = pkg.get("package_type")
        if package_type not in PACKAGE_TYPES:
            raise ValueError(f"package {i}: package_type must be one of "
                             f"{', '.join(PACKAGE_TYPES)}")
        material_cents = pkg.get("material_cents", 0)
        labor_cents = pkg.get("labor_cents", 0)
        _require_nonneg_int(material_cents, f"package {i} material_cents")
        _require_nonneg_int(labor_cents, f"package {i} labor_cents")
        items = pkg.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError(f"package {i}: items must be a nonempty list")
        for j, row in enumerate(items):
            if not isinstance(row, dict):
                raise ValueError(f"package {i} item {j}: must be an object")
            _require_text(row.get("sku"), f"package {i} item {j} sku", 100)
            _require_text(row.get("name"), f"package {i} item {j} name", 200)
            quantity = row.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"package {i} item {j}: quantity must be > 0")
            _require_nonneg_int(row.get("unit_price_cents"),
                                f"package {i} item {j} unit_price_cents")
        if package_id in seen:
            raise ValueError(f"duplicate package_id: {package_id!r}")
        seen.add(package_id)
        packages.append({
            "package_id": package_id,
            "name": name,
            "package_type": package_type,
            "material_cents": material_cents,
            "labor_cents": labor_cents,
            "items": items,
        })
    return packages


# --- shared validators ---------------------------------------------------------

def _require_nonneg_int(value, field):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field}: must be an integer number of cents")
    if value < 0:
        raise ValueError(f"{field}: must be >= 0 (got {value})")
    return value


def _require_tax_bps(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("tax_bps: must be an integer number of basis points")
    if value < 0 or value > 5_000:
        raise ValueError(f"tax_bps: must be between 0 and 5000 (got {value})")
    return value


def _require_text(value, field, max_len=200):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: must be a nonempty string")
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"{field}: too long (max {max_len} characters)")
    return value