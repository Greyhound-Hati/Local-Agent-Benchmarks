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
import json
import sqlite3
import sys

from quote import build_quote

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


def _require_text(value, field):
    """Validate a nonempty string; return it stripped."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: must be a nonempty string")
    return value.strip()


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