#!/usr/bin/env python3
"""Persistent project estimating on top of quote.py. Standard library only.

Stores projects and immutable estimate revisions in a SQLite database.
Each saved estimate is a complete snapshot of the material quote at save
time, so later catalog price changes never alter stored revisions.

CLI usage:
    python projects.py create DB PROJECT_ID NAME
    python projects.py save DB PROJECT_ID CATALOG_CSV REQUESTS_CSV
        [--labor-cents N] [--overhead-cents N] [--discount-cents N]
    python projects.py view DB PROJECT_ID [REVISION]
    python projects.py list DB
    python projects.py export DB PROJECT_ID REVISION OUTPUT_CSV

All money values are integer cents. Invalid input raises ValueError
(library) or exits with code 2 (CLI).
"""

import argparse
import csv
import datetime
import json
import sqlite3
import sys

from migrations import migrate
from quote import build_quote
from ra08_core import (BPS_DENOM, LIFECYCLE_STAGES, compute_financials,
                       round_half_up_div, validate_transition, validate_package)

# RA12: allowed actual-expense categories.
EXPENSE_CATEGORIES = ("materials", "labor", "subcontractors", "other")


def _require_positive_cents(value, field):
    """Validate a strictly positive integer amount in cents (RA12)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field}: must be an integer number of cents")
    if value <= 0:
        raise ValueError(f"{field}: must be > 0 (got {value})")
    return value


def _require_date(value, field):
    """Validate an ISO calendar date string YYYY-MM-DD (RA12)."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: must be a date string YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"{field}: invalid date {value!r} (expected YYYY-MM-DD)")
    return value.strip()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estimates (
    project_id       TEXT NOT NULL REFERENCES projects(project_id),
    revision         INTEGER NOT NULL,
    quote_json       TEXT NOT NULL,
    material_cents   INTEGER NOT NULL,
    labor_cents      INTEGER NOT NULL,
    overhead_cents   INTEGER NOT NULL,
    discount_cents   INTEGER NOT NULL,
    total_cents      INTEGER NOT NULL,
    PRIMARY KEY (project_id, revision)
);
"""


def _require_text(value, field, max_len=200):
    """Validate a nonempty string; return it stripped.

    Raises ValueError when `value` is not a nonempty string or exceeds
    `max_len` characters (RA08 callers pass explicit limits).
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: must be a nonempty string")
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"{field}: too long (max {max_len} characters)")
    return value


def _require_cents(value, field):
    """Validate a nonnegative integer amount in cents."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field}: must be an integer number of cents")
    if value < 0:
        raise ValueError(f"{field}: must be >= 0 (got {value})")
    return value


class ProjectStore:
    """SQLite-backed store for projects and their estimate revisions."""

    def __init__(self, db_path):
        self._conn = sqlite3.connect(db_path)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        migrate(self._conn)  # idempotent RA08 upgrade; no-op when current
        self._conn.commit()

    def close(self):
        self._conn.close()

    # --- projects ----------------------------------------------------------

    def create_project(self, project_id, name):
        """Create a project. Raises ValueError on empty/duplicate ID or empty name."""
        project_id = _require_text(project_id, "project_id")
        name = _require_text(name, "name")
        try:
            self._conn.execute(
                "INSERT INTO projects (project_id, name) VALUES (?, ?)",
                (project_id, name))
        except sqlite3.IntegrityError:
            raise ValueError(f"project_id already exists: {project_id!r}")
        self._conn.commit()

    def get_project(self, project_id):
        """One project with its lifecycle stage and customer association."""
        project_id = _require_text(project_id, "project_id")
        row = self._conn.execute(
            "SELECT project_id, name, stage, customer_id FROM projects"
            " WHERE project_id = ?", (project_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown project_id: {project_id!r}")
        return {"project_id": row[0], "name": row[1], "stage": row[2],
                "customer_id": row[3]}

    def list_projects(self):
        """Deterministic summaries of all projects, sorted by project ID."""
        rows = self._conn.execute(
            "SELECT p.project_id, p.name,"
            "       (SELECT COUNT(*) FROM estimates e"
            "         WHERE e.project_id = p.project_id)"
            " FROM projects p ORDER BY p.project_id").fetchall()
        return [
            {"project_id": pid, "name": name, "estimate_count": count}
            for pid, name, count in rows
        ]

    # --- estimates ---------------------------------------------------------

    def save_estimate(self, project_id, catalog_csv, requests_csv,
                      labor_cents=0, overhead_cents=0, discount_cents=0):
        """Save a new immutable estimate revision for a project.

        Returns the revision number (sequential per project, starting at 1).
        Raises ValueError on any invalid input; failed saves leave no partial
        revision behind.
        """
        project_id = _require_text(project_id, "project_id")
        labor_cents = _require_cents(labor_cents, "labor_cents")
        overhead_cents = _require_cents(overhead_cents, "overhead_cents")
        discount_cents = _require_cents(discount_cents, "discount_cents")

        if self._conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?",
                (project_id,)).fetchone() is None:
            raise ValueError(f"unknown project_id: {project_id!r}")

        # Build the quote first; any CSV error aborts before any write.
        quote = build_quote(catalog_csv, requests_csv)
        material_cents = quote["total_cost_cents"]
        subtotal = material_cents + labor_cents + overhead_cents
        if discount_cents > subtotal:
            raise ValueError(
                f"discount_cents ({discount_cents}) exceeds subtotal "
                f"({subtotal})")
        total_cents = subtotal - discount_cents

        revision = self._conn.execute(
            "SELECT COALESCE(MAX(revision), 0) + 1 FROM estimates"
            " WHERE project_id = ?", (project_id,)).fetchone()[0]
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO estimates (project_id, revision, quote_json,"
                    " material_cents, labor_cents, overhead_cents,"
                    " discount_cents, total_cents)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (project_id, revision, json.dumps(quote, sort_keys=True),
                     material_cents, labor_cents, overhead_cents,
                     discount_cents, total_cents))
        except sqlite3.Error:
            # `with self._conn` rolls back on failure; no partial revision.
            raise ValueError(f"failed to save estimate for {project_id!r}")
        return revision

    def create_project_staged(self, project_id, name, stage="draft",
                              customer_id=None):
        """Create a project with an explicit starting lifecycle stage.

        `stage` must be 'draft' or 'quoted'; existing callers of
        create_project keep the default 'draft' behavior untouched.
        Raises ValueError on invalid input, duplicate IDs or bad stages.
        """
        project_id = _require_text(project_id, "project_id")
        name = _require_text(name, "name")
        if stage not in ("draft", "quoted"):
            raise ValueError("stage: new projects must start as 'draft' or 'quoted'")
        if customer_id is not None:
            customer_id = _require_text(customer_id, "customer_id")
            if self._conn.execute(
                    "SELECT 1 FROM customers WHERE customer_id = ?",
                    (customer_id,)).fetchone() is None:
                raise ValueError(f"unknown customer_id: {customer_id!r}")
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO projects (project_id, name, stage, customer_id)"
                    " VALUES (?, ?, ?, ?)",
                    (project_id, name, stage, customer_id))
        except sqlite3.IntegrityError:
            raise ValueError(f"project_id already exists: {project_id!r}")
        return project_id

    def get_estimate(self, project_id, revision=None):
        """Return one estimate dict. revision=None means the latest revision.

        Raises ValueError if the project or revision does not exist.
        """
        project_id = _require_text(project_id, "project_id")
        if self._conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?",
                (project_id,)).fetchone() is None:
            raise ValueError(f"unknown project_id: {project_id!r}")

        if revision is None:
            row = self._conn.execute(
                "SELECT revision FROM estimates WHERE project_id = ?"
                " ORDER BY revision DESC LIMIT 1", (project_id,)).fetchone()
            if row is None:
                raise ValueError(
                    f"no estimates saved for project {project_id!r}")
            revision = row[0]
        else:
            if isinstance(revision, bool) or not isinstance(revision, int):
                raise ValueError("revision must be an integer")

        row = self._conn.execute(
            "SELECT revision, quote_json, material_cents, labor_cents,"
            " overhead_cents, discount_cents, total_cents"
            " FROM estimates WHERE project_id = ? AND revision = ?",
            (project_id, revision)).fetchone()
        if row is None:
            raise ValueError(
                f"unknown revision {revision} for project {project_id!r}")
        return {
            "project_id": project_id,
            "revision": row[0],
            "quote": json.loads(row[1]),
            "material_cents": row[2],
            "labor_cents": row[3],
            "overhead_cents": row[4],
            "discount_cents": row[5],
            "total_cents": row[6],
        }

    def list_revisions(self, project_id):
        """Return summary dicts for every revision of a project, newest first.

        Raises ValueError if the project does not exist.
        """
        project_id = _require_text(project_id, "project_id")
        if self._conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?",
                (project_id,)).fetchone() is None:
            raise ValueError(f"unknown project_id: {project_id!r}")
        rows = self._conn.execute(
            "SELECT revision, material_cents, labor_cents, overhead_cents,"
            " discount_cents, total_cents FROM estimates"
            " WHERE project_id = ? ORDER BY revision DESC", (project_id,)
        ).fetchall()
        return [
            {"revision": r[0], "material_cents": r[1], "labor_cents": r[2],
             "overhead_cents": r[3], "discount_cents": r[4],
             "total_cents": r[5]}
            for r in rows
        ]

    def export_estimate(self, project_id, revision, output_csv):
        """Write item-level estimate details for one revision to a CSV file."""
        estimate = self.get_estimate(project_id, revision)
        fields = ["sku", "name", "quantity", "available", "shortage",
                  "unit_price_cents", "line_total_cents"]
        with open(output_csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            for item in estimate["quote"]["items"]:
                writer.writerow([item[f] for f in fields])
        return output_csv


    # --- RA08: customers and contacts -------------------------------------------

    def create_customer(self, customer_id, name, email="", phone="", address=""):
        """Create a customer record. Raises ValueError on invalid/duplicate input."""
        customer_id = _require_text(customer_id, "customer_id")
        name = _require_text(name, "name")
        for field, value in (("email", email), ("phone", phone), ("address", address)):
            if not isinstance(value, str) or len(value) > 200:
                raise ValueError(f"{field}: must be a string of at most 200 characters")
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO customers (customer_id, name, email, phone, address)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (customer_id, name, email.strip(), phone.strip(), address.strip()))
        except sqlite3.IntegrityError:
            raise ValueError(f"customer_id already exists: {customer_id!r}")
        return customer_id

    def list_customers(self):
        """Customer summaries with contact counts and project associations."""
        rows = self._conn.execute(
            "SELECT c.customer_id, c.name, c.email, c.phone, c.address,"
            "       (SELECT COUNT(*) FROM contacts k WHERE k.customer_id = c.customer_id),"
            "       (SELECT COUNT(*) FROM projects p WHERE p.customer_id = c.customer_id)"
            " FROM customers c ORDER BY c.customer_id").fetchall()
        return [
            {"customer_id": r[0], "name": r[1], "email": r[2], "phone": r[3],
             "address": r[4], "contact_count": r[5], "project_count": r[6]}
            for r in rows
        ]

    def get_customer(self, customer_id):
        """One customer with its contact records and associated projects."""
        customer_id = _require_text(customer_id, "customer_id")
        row = self._conn.execute(
            "SELECT customer_id, name, email, phone, address FROM customers"
            " WHERE customer_id = ?", (customer_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown customer_id: {customer_id!r}")
        contacts = self._conn.execute(
            "SELECT contact_id, kind, value, note FROM contacts"
            " WHERE customer_id = ? ORDER BY contact_id", (customer_id,)).fetchall()
        projects = [r[0] for r in self._conn.execute(
            "SELECT project_id FROM projects WHERE customer_id = ?"
            " ORDER BY project_id", (customer_id,)).fetchall()]
        return {
            "customer_id": row[0], "name": row[1], "email": row[2],
            "phone": row[3], "address": row[4],
            "contacts": [{"contact_id": c[0], "kind": c[1], "value": c[2],
                          "note": c[3]} for c in contacts],
            "projects": projects,
        }

    def add_contact(self, customer_id, kind, value, note=""):
        """Attach a contact record (email/phone/address/other) to a customer."""
        customer_id = _require_text(customer_id, "customer_id")
        if not isinstance(kind, str) or kind.strip() not in ("email", "phone", "address", "other"):
            raise ValueError("kind: must be one of email, phone, address, other")
        value = _require_text(value, "value")
        if not isinstance(note, str) or len(note) > 200:
            raise ValueError("note: must be a string of at most 200 characters")
        if self._conn.execute(
                "SELECT 1 FROM customers WHERE customer_id = ?",
                (customer_id,)).fetchone() is None:
            raise ValueError(f"unknown customer_id: {customer_id!r}")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO contacts (customer_id, kind, value, note)"
                " VALUES (?, ?, ?, ?)",
                (customer_id, kind.strip(), value, note.strip()))
        return cur.lastrowid

    def assign_project_customer(self, project_id, customer_id):
        """Associate an existing project with a customer (None clears it)."""
        project_id = _require_text(project_id, "project_id")
        if customer_id is not None:
            customer_id = _require_text(customer_id, "customer_id")
            if self._conn.execute(
                    "SELECT 1 FROM customers WHERE customer_id = ?",
                    (customer_id,)).fetchone() is None:
                raise ValueError(f"unknown customer_id: {customer_id!r}")
        if self._conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?",
                (project_id,)).fetchone() is None:
            raise ValueError(f"unknown project_id: {project_id!r}")
        with self._conn:
            self._conn.execute(
                "UPDATE projects SET customer_id = ? WHERE project_id = ?",
                (customer_id, project_id))

    # --- RA08: lifecycle ---------------------------------------------------------

    def set_stage(self, project_id, new_stage):
        """Move a project to `new_stage`, enforcing allowed transitions.

        Raises ValueError on unknown projects/stages or disallowed transitions;
        failed transitions leave the stage unchanged.
        """
        project_id = _require_text(project_id, "project_id")
        row = self._conn.execute(
            "SELECT stage FROM projects WHERE project_id = ?",
            (project_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown project_id: {project_id!r}")
        validate_transition(row[0], new_stage)
        with self._conn:
            self._conn.execute(
                "UPDATE projects SET stage = ? WHERE project_id = ?",
                (new_stage, project_id))
        return new_stage

    # --- RA08: room-based estimate lines ------------------------------------------

    def save_estimate_lines(self, project_id, revision, lines):
        """Store per-room material/labor lines for a saved estimate revision.

        `lines` is a list of {room_id, kind, description, quantity,
        unit_cost_cents}; line_total_cents = quantity * unit_cost_cents.

        RA10 rules:
        - Reconciliation: the sum of material line totals must equal the
          revision's `material_cents` and labor line totals its
          `labor_cents`; mismatches are rejected atomically (no rows written).
        - Immutability: a revision may only receive lines once. An identical
          repeat submission is idempotent (201, no new rows); a conflicting
          resubmission raises ValueError — changes belong in a new revision.

        Writes happen in one transaction; any invalid line aborts the whole
        save with no partial rows. Returns the number of stored lines.
        """
        project_id = _require_text(project_id, "project_id")
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("revision must be an integer")
        row = self._conn.execute(
            "SELECT material_cents, labor_cents FROM estimates"
            " WHERE project_id = ? AND revision = ?",
            (project_id, revision)).fetchone()
        if row is None:
            raise ValueError(f"unknown revision {revision} for project {project_id!r}")
        est_material_cents, est_labor_cents = row
        if not isinstance(lines, list) or not lines:
            raise ValueError("lines: must be a nonempty list")
        if len(lines) > 500:
            raise ValueError("lines: too many rows (max 500)")

        prepared = []
        rooms = set()
        for i, line in enumerate(lines):
            if not isinstance(line, dict):
                raise ValueError(f"line {i}: must be an object")
            room_id = _require_text(line.get("room_id"), f"line {i} room_id", 100)
            kind = line.get("kind")
            if kind not in ("material", "labor"):
                raise ValueError(f"line {i} kind: must be 'material' or 'labor'")
            description = _require_text(line.get("description"), f"line {i} description", 200)
            quantity = line.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"line {i} quantity: must be an integer > 0")
            unit_cost = _require_cents(line.get("unit_cost_cents"),
                                       f"line {i} unit_cost_cents")
            rooms.add(room_id)
            prepared.append((room_id, kind, description, quantity, unit_cost,
                             quantity * unit_cost))

        # RA10: reconcile line totals against the revision's estimate amounts.
        material_sum = sum(p[5] for p in prepared if p[1] == "material")
        labor_sum = sum(p[5] for p in prepared if p[1] == "labor")
        if material_sum != est_material_cents:
            raise ValueError(
                f"material line totals ({material_sum}) do not reconcile with "
                f"the revision's material_cents ({est_material_cents})")
        if labor_sum != est_labor_cents:
            raise ValueError(
                f"labor line totals ({labor_sum}) do not reconcile with "
                f"the revision's labor_cents ({est_labor_cents})")

        # RA10: immutability — one submission per revision; identical repeats
        # are idempotent, conflicting resubmissions are rejected.
        existing = self._conn.execute(
            "SELECT room_id, kind, description, quantity, unit_cost_cents"
            " FROM estimate_lines WHERE project_id = ? AND revision = ?"
            " ORDER BY room_id, kind, description",
            (project_id, revision)).fetchall()
        incoming = sorted((p[0], p[1], p[2], p[3], p[4]) for p in prepared)
        if existing:
            if [tuple(e) for e in existing] != incoming:
                raise ValueError(
                    f"revision {revision} already has estimate lines and is "
                    "immutable; save a new revision to change them")
            return len(prepared)

        try:
            with self._conn:
                for room_id in sorted(rooms):
                    self._conn.execute(
                        "INSERT INTO rooms (room_id, project_id, name)"
                        " VALUES (?, ?, ?)"
                        " ON CONFLICT(project_id, room_id) DO UPDATE SET name = excluded.name",
                        (room_id, project_id, room_id))
                for room_id, kind, description, quantity, unit_cost, total in prepared:
                    self._conn.execute(
                        "INSERT INTO estimate_lines (project_id, revision, room_id,"
                        " kind, description, quantity, unit_cost_cents, line_total_cents)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (project_id, revision, room_id, kind, description,
                         quantity, unit_cost, total))
        except sqlite3.Error:
            raise ValueError(f"failed to save estimate lines for {project_id!r}")
        return len(prepared)

    def get_estimate_lines(self, project_id, revision):
        """Stored room-based lines for one revision (empty list if none saved)."""
        project_id = _require_text(project_id, "project_id")
        rows = self._conn.execute(
            "SELECT room_id, kind, description, quantity, unit_cost_cents,"
            " line_total_cents FROM estimate_lines"
            " WHERE project_id = ? AND revision = ?"
            " ORDER BY room_id, kind, description", (project_id, revision)).fetchall()
        return [
            {"room_id": r[0], "kind": r[1], "description": r[2],
             "quantity": r[3], "unit_cost_cents": r[4],
             "line_total_cents": r[5]} for r in rows
        ]

    # --- RA08: service packages ----------------------------------------------------

    def save_package(self, package):
        """Create or update a configurable service package. Returns its ID."""
        if not isinstance(package, dict):
            raise ValueError("package: must be an object")
        package_id = _require_text(package.get("package_id"), "package_id", 100)
        name = _require_text(package.get("name"), "name", 200)
        package_type, material_cents, labor_cents = validate_package(
            package.get("package_type"),
            package.get("material_cents", 0),
            package.get("labor_cents", 0))
        import json as _json
        items = package.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError("package items: must be a nonempty list")
        for i, row in enumerate(items):
            if not isinstance(row, dict):
                raise ValueError(f"package item {i}: must be an object")
            _require_text(row.get("sku"), f"package item {i} sku", 100)
            _require_text(row.get("name"), f"package item {i} name", 200)
            quantity = row.get("quantity")
            if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
                raise ValueError(f"package item {i} quantity: must be an integer > 0")
            _require_cents(row.get("unit_price_cents"),
                           f"package item {i} unit_price_cents")
        with self._conn:
            self._conn.execute(
                "INSERT INTO packages (package_id, name, package_type,"
                " material_cents, labor_cents, items_json)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(package_id) DO UPDATE SET"
                " name = excluded.name, package_type = excluded.package_type,"
                " material_cents = excluded.material_cents,"
                " labor_cents = excluded.labor_cents, items_json = excluded.items_json",
                (package_id, name, package_type, material_cents, labor_cents,
                 _json.dumps(items, sort_keys=True)))
        return package_id

    def list_packages(self):
        """All service packages sorted by ID."""
        import json as _json
        rows = self._conn.execute(
            "SELECT package_id, name, package_type, material_cents,"
            " labor_cents, items_json FROM packages ORDER BY package_id").fetchall()
        return [
            {"package_id": r[0], "name": r[1], "package_type": r[2],
             "material_cents": r[3], "labor_cents": r[4],
             "items": _json.loads(r[5])} for r in rows
        ]

    # --- RA08: change orders ---------------------------------------------------------

    def create_change_order(self, project_id, description, amount_cents):
        """Create a pending change order. Returns its ID."""
        project_id = _require_text(project_id, "project_id")
        description = _require_text(description, "description", 200)
        amount_cents = _require_cents(amount_cents, "amount_cents")
        if self._conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?",
                (project_id,)).fetchone() is None:
            raise ValueError(f"unknown project_id: {project_id!r}")
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO change_orders (project_id, description, amount_cents)"
                " VALUES (?, ?, ?)", (project_id, description, amount_cents))
        return cur.lastrowid

    def set_change_order_state(self, change_order_id, state):
        """Move a change order to pending/approved/rejected. Returns the state."""
        if isinstance(change_order_id, bool) or not isinstance(change_order_id, int):
            raise ValueError("change_order_id must be an integer")
        if state not in ("pending", "approved", "rejected"):
            raise ValueError("state: must be pending, approved or rejected")
        row = self._conn.execute(
            "SELECT state FROM change_orders WHERE change_order_id = ?",
            (change_order_id,)).fetchone()
        if row is None:
            raise ValueError(f"unknown change_order_id: {change_order_id}")
        with self._conn:
            self._conn.execute(
                "UPDATE change_orders SET state = ? WHERE change_order_id = ?",
                (state, change_order_id))
        return state

    def list_change_orders(self, project_id=None):
        """Change orders for one project (or all), newest first."""
        if project_id is not None:
            project_id = _require_text(project_id, "project_id")
            rows = self._conn.execute(
                "SELECT change_order_id, project_id, description, amount_cents,"
                " state FROM change_orders WHERE project_id = ?"
                " ORDER BY change_order_id DESC", (project_id,)).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT change_order_id, project_id, description, amount_cents,"
                " state FROM change_orders ORDER BY change_order_id DESC").fetchall()
        return [
            {"change_order_id": r[0], "project_id": r[1], "description": r[2],
             "amount_cents": r[3], "state": r[4]} for r in rows
        ]

    # --- RA08: financial summary ------------------------------------------------------

    def get_financial_summary(self, project_id, revision=None):
        """Financials for a project's (default: latest) estimate revision.

        Revenue = estimate total_cents (already net of discounts) plus
        approved change orders; tax excluded. Direct costs = material +
        labor cents. Only approved change orders add to the contract value;
        pending/rejected ones never do. Tax is simulated at the configured
        `tax_bps` setting (default 0). Raises ValueError for unknown projects
        or projects without estimates.
        """
        project_id = _require_text(project_id, "project_id")
        est = self.get_estimate(project_id, revision)  # validates + raises
        approved_cents = sum(
            r[0] for r in self._conn.execute(
                "SELECT amount_cents FROM change_orders"
                " WHERE project_id = ? AND state = 'approved'", (project_id,)).fetchall())
        revenue_cents = est["total_cents"] + approved_cents
        # RA10: estimated direct costs are materials plus direct installation
        # labor; overhead remains a business expense. The resulting figure is
        # an ESTIMATE of profitability, not actual job profit.
        direct_cost_cents = est["material_cents"] + est["labor_cents"]
        # total_cents is already net of discounts; pass 0 so the discount is
        # not subtracted twice.
        summary = compute_financials(
            revenue_cents, direct_cost_cents, 0,
            self.get_setting_int("tax_bps", 0))
        summary.update({
            "project_id": project_id,
            "revision": est["revision"],
            "approved_change_order_cents": approved_cents,
        })
        return summary

    # --- RA12: actual job costing and payments -----------------------------------------

    def record_expense(self, project_id, txn_ref, category, description,
                       txn_date, amount_cents):
        """Record an immutable actual expense against a project.

        `txn_ref` is unique within the project's expense ledger; an identical
        repeat submission is idempotent (no new row), while a conflicting one
        raises ValueError with nothing written. Rejects unknown projects,
        invalid dates, unsupported categories and nonpositive amounts.
        Returns True when a new row was stored, False when idempotent.
        """
        project_id = _require_text(project_id, "project_id")
        txn_ref = _require_text(txn_ref, "txn_ref", 100)
        if category not in EXPENSE_CATEGORIES:
            raise ValueError(
                f"category: must be one of {', '.join(EXPENSE_CATEGORIES)}")
        description = _require_text(description, "description")
        txn_date = _require_date(txn_date, "txn_date")
        amount_cents = _require_positive_cents(amount_cents, "amount_cents")

        existing = self._conn.execute(
            "SELECT category, description, txn_date, amount_cents FROM expenses"
            " WHERE project_id = ? AND txn_ref = ?",
            (project_id, txn_ref)).fetchone()
        if existing is not None:
            if (existing[0], existing[1], existing[2], existing[3]) != \
                    (category, description, txn_date, amount_cents):
                raise ValueError(
                    f"conflicting transaction {txn_ref!r} for project "
                    f"{project_id!r}: entries are immutable")
            return False

        with self._conn:
            try:
                self._conn.execute(
                    "INSERT INTO expenses (project_id, txn_ref, category,"
                    " description, txn_date, amount_cents)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (project_id, txn_ref, category, description, txn_date,
                     amount_cents))
            except sqlite3.IntegrityError:
                # Foreign key violation -> unknown project; atomic rollback.
                raise ValueError(f"unknown project_id: {project_id!r}")
        return True

    def list_expenses(self, project_id):
        """All actual expenses for a project, ordered by date then txn_ref."""
        project_id = _require_text(project_id, "project_id")
        rows = self._conn.execute(
            "SELECT txn_ref, category, description, txn_date, amount_cents"
            " FROM expenses WHERE project_id = ?"
            " ORDER BY txn_date, txn_ref", (project_id,)).fetchall()
        return [{"txn_ref": r[0], "category": r[1], "description": r[2],
                 "txn_date": r[3], "amount_cents": r[4]} for r in rows]

    def record_payment(self, project_id, txn_ref, description, txn_date,
                       amount_cents):
        """Record an immutable customer payment against a project.

        Same idempotency/immutability rules as `record_expense`. Returns True
        when a new row was stored, False when idempotent.
        """
        project_id = _require_text(project_id, "project_id")
        txn_ref = _require_text(txn_ref, "txn_ref", 100)
        description = _require_text(description, "description")
        txn_date = _require_date(txn_date, "txn_date")
        amount_cents = _require_positive_cents(amount_cents, "amount_cents")

        existing = self._conn.execute(
            "SELECT description, txn_date, amount_cents FROM payments"
            " WHERE project_id = ? AND txn_ref = ?",
            (project_id, txn_ref)).fetchone()
        if existing is not None:
            if (existing[0], existing[1], existing[2]) != \
                    (description, txn_date, amount_cents):
                raise ValueError(
                    f"conflicting transaction {txn_ref!r} for project "
                    f"{project_id!r}: entries are immutable")
            return False

        with self._conn:
            try:
                self._conn.execute(
                    "INSERT INTO payments (project_id, txn_ref, description,"
                    " txn_date, amount_cents) VALUES (?, ?, ?, ?, ?)",
                    (project_id, txn_ref, description, txn_date, amount_cents))
            except sqlite3.IntegrityError:
                raise ValueError(f"unknown project_id: {project_id!r}")
        return True

    def list_payments(self, project_id):
        """All recorded payments for a project, ordered by date then txn_ref."""
        project_id = _require_text(project_id, "project_id")
        rows = self._conn.execute(
            "SELECT txn_ref, description, txn_date, amount_cents"
            " FROM payments WHERE project_id = ?"
            " ORDER BY txn_date, txn_ref", (project_id,)).fetchall()
        return [{"txn_ref": r[0], "description": r[1], "txn_date": r[2],
                 "amount_cents": r[3]} for r in rows]

    # --- RA12: job-cost report ----------------------------------------------------------

    def get_job_cost_report(self, project_id):
        """Estimated-versus-actual profitability and outstanding balance.

        Reuses the existing financial summary for revenue, estimated direct
        costs and total with tax. All arithmetic is integer cents; negative
        profits, variances and balances (overpayments) are preserved. Raises
        ValueError for unknown projects or projects without an estimate.
        """
        project_id = _require_text(project_id, "project_id")
        summary = self.get_financial_summary(project_id)  # validates estimate
        actual_cost_cents = sum(
            r[0] for r in self._conn.execute(
                "SELECT amount_cents FROM expenses WHERE project_id = ?",
                (project_id,)).fetchall())
        payments_received_cents = sum(
            r[0] for r in self._conn.execute(
                "SELECT amount_cents FROM payments WHERE project_id = ?",
                (project_id,)).fetchall())
        revenue_cents = summary["revenue_cents"]
        actual_gross_profit_cents = revenue_cents - actual_cost_cents
        # Signed margin with the existing rounding rules; zero revenue -> 0.
        if revenue_cents == 0:
            actual_margin_bps = 0
        else:
            quotient, _ = round_half_up_div(
                actual_gross_profit_cents * BPS_DENOM, revenue_cents)
            actual_margin_bps = quotient
        return {
            "project_id": project_id,
            "revision": summary["revision"],
            "revenue_cents": revenue_cents,
            "estimated_direct_cost_cents": summary["direct_cost_cents"],
            "actual_cost_cents": actual_cost_cents,
            "cost_variance_cents": summary["direct_cost_cents"] - actual_cost_cents,
            "actual_gross_profit_cents": actual_gross_profit_cents,
            "actual_margin_bps": actual_margin_bps,
            "total_with_tax_cents": summary["total_with_tax_cents"],
            "payments_received_cents": payments_received_cents,
            "balance_due_cents": summary["total_with_tax_cents"] - payments_received_cents,
        }

    # --- RA08: settings -----------------------------------------------------------------

    def set_setting(self, key, value):
        """Store a string setting. `key` must be nonempty."""
        key = _require_text(key, "key", 100)
        if not isinstance(value, str):
            raise ValueError("value: must be a string")
        with self._conn:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value))

    def get_setting(self, key, default=None):
        key = _require_text(key, "key", 100)
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def get_setting_int(self, key, default=0):
        """Read an integer setting; a stored non-integer falls back to default."""
        raw = self.get_setting(key)
        if raw is None:
            return default
        try:
            return int(raw)
        except ValueError:
            return default


# --- CLI ---------------------------------------------------------------------

def _build_parser():
    parser = argparse.ArgumentParser(
        prog="projects.py",
        description="Persistent project estimating (SQLite, stdlib only).")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="create a project")
    p.add_argument("db"); p.add_argument("project_id"); p.add_argument("name")

    p = sub.add_parser("save", help="save an estimate revision")
    p.add_argument("db"); p.add_argument("project_id")
    p.add_argument("catalog_csv"); p.add_argument("requests_csv")
    p.add_argument("--labor-cents", type=int, default=0)
    p.add_argument("--overhead-cents", type=int, default=0)
    p.add_argument("--discount-cents", type=int, default=0)

    p = sub.add_parser("view", help="view an estimate revision (default: latest)")
    p.add_argument("db"); p.add_argument("project_id")
    p.add_argument("revision", nargs="?", type=int)

    p = sub.add_parser("list", help="list projects sorted by project ID")
    p.add_argument("db")

    p = sub.add_parser("export", help="export item-level estimate CSV")
    p.add_argument("db"); p.add_argument("project_id")
    p.add_argument("revision", type=int); p.add_argument("output_csv")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(
        sys.argv[1:] if argv is None else argv)
    store = ProjectStore(args.db)
    try:
        if args.command == "create":
            store.create_project(args.project_id, args.name)
            print(f"created project {args.project_id}")
        elif args.command == "save":
            revision = store.save_estimate(
                args.project_id, args.catalog_csv, args.requests_csv,
                labor_cents=args.labor_cents,
                overhead_cents=args.overhead_cents,
                discount_cents=args.discount_cents)
            estimate = store.get_estimate(args.project_id, revision)
            print(f"revision {revision}: total {estimate['total_cents']} cents")
        elif args.command == "view":
            estimate = store.get_estimate(args.project_id, args.revision)
            json.dump(estimate, sys.stdout, indent=2, sort_keys=True)
            sys.stdout.write("\n")
        elif args.command == "list":
            json.dump(store.list_projects(), sys.stdout, indent=2)
            sys.stdout.write("\n")
        elif args.command == "export":
            path = store.export_estimate(
                args.project_id, args.revision, args.output_csv)
            print(f"wrote {path}")
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())