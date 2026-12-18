#!/usr/bin/env python3
"""Repeatable database migrations for the RA06 -> RA08 schema.

Standard library only. Migrations are recorded in a `schema_migrations`
table and applied in order; running them again is a no-op, so opening any
database (RA06-format or already-migrated) is safe and idempotent.

Migration 1 adds the RA08 contractor-management tables: customers, contact
records, project lifecycle columns, room-based estimate lines, service
packages, change orders and financial settings. It never modifies or drops
existing RA06 tables (`projects`, `estimates`), so historical projects and
estimate revisions survive an upgrade untouched.

CLI usage:
    python3 migrations.py DB_PATH            # apply pending migrations
    python3 migrations.py DB_PATH --status   # show applied/pending only
"""

import sqlite3
import sys

MIGRATIONS = [
    (1, """
CREATE TABLE IF NOT EXISTS customers (
    customer_id  TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    email        TEXT NOT NULL DEFAULT '',
    phone        TEXT NOT NULL DEFAULT '',
    address      TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS contacts (
    contact_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id  TEXT NOT NULL REFERENCES customers(customer_id),
    kind         TEXT NOT NULL DEFAULT 'other',
    value        TEXT NOT NULL,
    note         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_contacts_customer
    ON contacts(customer_id);

-- Lifecycle columns on projects; existing rows get the RA06-equivalent
-- default of 'draft'. ADD COLUMN is additive: no existing data changes.
ALTER TABLE projects ADD COLUMN customer_id TEXT REFERENCES customers(customer_id);
ALTER TABLE projects ADD COLUMN stage TEXT NOT NULL DEFAULT 'draft';

CREATE TABLE IF NOT EXISTS rooms (
    room_id      TEXT NOT NULL,
    project_id   TEXT NOT NULL REFERENCES projects(project_id),
    name         TEXT NOT NULL,
    PRIMARY KEY (project_id, room_id)
);

-- Room-based estimate lines: one row per material/labor line of a revision.
-- Immutable alongside `estimates`; historical revisions are never rewritten.
CREATE TABLE IF NOT EXISTS estimate_lines (
    project_id        TEXT NOT NULL,
    revision          INTEGER NOT NULL,
    room_id           TEXT NOT NULL,
    kind              TEXT NOT NULL CHECK (kind IN ('material', 'labor')),
    description       TEXT NOT NULL,
    quantity          INTEGER NOT NULL,
    unit_cost_cents   INTEGER NOT NULL,
    line_total_cents  INTEGER NOT NULL,
    FOREIGN KEY (project_id, revision) REFERENCES estimates(project_id, revision)
);
CREATE INDEX IF NOT EXISTS idx_estimate_lines_revision
    ON estimate_lines(project_id, revision);

CREATE TABLE IF NOT EXISTS packages (
    package_id      TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    package_type    TEXT NOT NULL,
    material_cents  INTEGER NOT NULL DEFAULT 0,
    labor_cents     INTEGER NOT NULL DEFAULT 0,
    items_json      TEXT NOT NULL
);

-- Change orders: only rows with state 'approved' affect contract value.
CREATE TABLE IF NOT EXISTS change_orders (
    change_order_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id       TEXT NOT NULL REFERENCES projects(project_id),
    description      TEXT NOT NULL,
    amount_cents     INTEGER NOT NULL,
    state            TEXT NOT NULL DEFAULT 'pending'
                     CHECK (state IN ('pending', 'approved', 'rejected')),
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_change_orders_project
    ON change_orders(project_id);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""),
    (2, """
-- RA12: actual job costing and payment tracking. Additive only; existing
-- tables (projects, estimates, estimate_lines, change_orders, ...) are never
-- modified or dropped, so historical data survives the upgrade untouched.

CREATE TABLE IF NOT EXISTS expenses (
    project_id       TEXT NOT NULL REFERENCES projects(project_id),
    txn_ref          TEXT NOT NULL,
    category         TEXT NOT NULL
                     CHECK (category IN ('materials', 'labor',
                                         'subcontractors', 'other')),
    description      TEXT NOT NULL,
    txn_date         TEXT NOT NULL,
    amount_cents     INTEGER NOT NULL CHECK (amount_cents > 0),
    PRIMARY KEY (project_id, txn_ref)
);
CREATE INDEX IF NOT EXISTS idx_expenses_project
    ON expenses(project_id);

-- Customer payments: deposits, progress and final payments. Immutable once
-- recorded; the transaction reference is unique within the project ledger.
CREATE TABLE IF NOT EXISTS payments (
    project_id   TEXT NOT NULL REFERENCES projects(project_id),
    txn_ref      TEXT NOT NULL,
    txn_date     TEXT NOT NULL,
    description  TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    PRIMARY KEY (project_id, txn_ref)
);
CREATE INDEX IF NOT EXISTS idx_payments_project
    ON payments(project_id);
"""),
]


def current_version(conn):
    """Return the highest applied migration version (0 when none)."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "  version INTEGER PRIMARY KEY,"
        "  applied_at TEXT NOT NULL DEFAULT (datetime('now')))")
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    return row[0]


def migrate(conn):
    """Apply all pending migrations to `conn`. Idempotent; returns versions applied."""
    applied_now = []
    version = current_version(conn)
    for ver, sql in MIGRATIONS:
        if ver <= version:
            continue
        with conn:
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)", (ver,))
        applied_now.append(ver)
    return applied_now


def migrate_file(db_path):
    """Open `db_path`, apply pending migrations, close. Returns applied versions."""
    conn = sqlite3.connect(db_path)
    try:
        return migrate(conn)
    finally:
        conn.close()


def status(db_path):
    conn = sqlite3.connect(db_path)
    try:
        version = current_version(conn)
    finally:
        conn.close()
    latest = MIGRATIONS[-1][0] if MIGRATIONS else 0
    return {"current": version, "latest": latest,
            "pending": [v for v, _ in MIGRATIONS if v > version]}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    show_status = "--status" in argv
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print("usage: python3 migrations.py DB_PATH [--status]", file=sys.stderr)
        return 2
    info = status(args[0])
    if show_status:
        print(f"schema version {info['current']} (latest {info['latest']}); "
              f"pending: {info['pending'] or 'none'}")
        return 0
    applied = migrate_file(args[0])
    print("applied migrations: " + (", ".join(map(str, applied)) if applied else "none (already up to date)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())