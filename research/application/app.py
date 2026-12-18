#!/usr/bin/env python3
"""RA06 web application: local HTTP JSON API + browser frontend.

Extends quote.py / projects.py / report_ra05.py into a small dashboard for a
residential remodeling contractor. Standard library only. The server binds to
loopback (127.0.0.1) by default; it is not intended for external exposure.

Launch:
    python3 app.py [--host 127.0.0.1] [--port 8642] [--db projects.db]
                    [--catalog sample_catalog.csv]

API (JSON):
    GET    /api/health                                -> {"status": "ok"}
    GET    /api/projects                              -> project summaries
    POST   /api/projects          {project_id, name}  -> 201
    GET    /api/projects/<id>/estimates               -> revision summaries
    GET    /api/projects/<id>/estimates?revision=N    -> full estimate (default latest)
    POST   /api/projects/<id>/estimates               -> save new revision
           {catalog: [{sku,name,available,unit_price_cents}, ...],
            items: [{sku, quantity}, ...],
            labor_cents, overhead_cents, discount_cents}
    GET    /api/projects/<id>/estimates/<rev>/export.csv -> item-level CSV
    GET    /api/catalog                               -> catalog rows
    GET    /api/report                                -> RA05 report dict

RA08 additions (all additive; RA06 endpoints are unchanged):
    GET/POST /api/customers                           -> list / create customers
           POST {customer_id, name, email, phone, address}  -> 201
    GET      /api/customers/<id>                      -> customer + contacts + projects
    POST     /api/customers/<id>/contacts             -> add contact
           {kind: email|phone|address|other, value, note}   -> 201
    POST     /api/projects/<id>/customer              -> associate project
           {customer_id} (null clears)                -> 200
    GET/POST /api/projects/<id>/stage                 -> read / transition lifecycle
           POST {stage}                               -> 200 or 400 on invalid move
    GET      /api/projects/<id>/lines?revision=N      -> room-based estimate lines
    POST     /api/projects/<id>/lines                 -> save lines for a revision
           {revision, lines: [{room_id, kind, description, quantity, unit_cost_cents}]}
                                                              -> 201 (atomic)
    GET/POST /api/packages                            -> list / upsert service packages
           POST {package_id, name, package_type, material_cents, labor_cents, items}
                                                              -> 201
    GET      /api/projects/<id>/change-orders         -> change orders for a project
    POST     /api/projects/<id>/change-orders         -> create pending change order
           {description, amount_cents}                -> 201
    POST     /api/change-orders/<oid>/state           -> set state
           {state: pending|approved|rejected}         -> 200
    GET      /api/projects/<id>/financials?revision=N -> financial summary dict
    GET/POST /api/settings                            -> read / write settings
           POST {key, value}                          -> 200
    GET      /api/projects/<id>/proposal[?revision=N] -> printable HTML proposal
           (customer-facing: NO internal cost or profit information)

AE01 addition (read-only):
    GET      /api/portfolio-financials[?stage=STAGE]  -> portfolio financial
           report: per-project rows (latest revision), aggregate totals,
           projects_reported / projects_skipped and a skipped list of
           projects without estimates. Unknown stages -> 400.

All money values are integer cents; simulated tax rates are integer basis
points (tax_bps setting, 0..5000). Invalid input returns 400 with an
{"error": ...} body and never produces partial database changes. Project IDs
in URLs must be percent-encoded (e.g. "Bath 101" -> /api/projects/Bath%20101);
the server decodes them, so IDs with spaces or Unicode work consistently
across retrieval, estimate save, revision history and CSV export.

Deterministic rounding: tax = round-half-up(revenue * bps / 10000); margin is
reported in basis points, exactly 0 when revenue is 0. Gross profit (an
ESTIMATE of profitability, not actual job profit) = revenue excluding tax -
estimated direct costs (materials + direct installation labor; overhead
excluded). Only approved change orders affect the contract value; historical
revisions are immutable.
"""

import argparse
import csv
import io
import json
import os
import sqlite3
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

from projects import ProjectStore
from quote import CATALOG_COLUMNS, REQUEST_COLUMNS, load_catalog
from ra08_core import (ALLOWED_TRANSITIONS, LIFECYCLE_STAGES,
                       tax_cents as compute_tax_cents)

_NEXT_STAGES = ALLOWED_TRANSITIONS  # stage -> set of reachable next stages
from portfolio import build_portfolio_report
from report_ra05 import build_report

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

MAX_BODY_BYTES = 1_000_000


# --- helpers -----------------------------------------------------------------

def _cents(value, field):
    """Strict nonnegative integer cents validation (rejects bools/floats)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field}: must be an integer number of cents")
    if value < 0:
        raise ValueError(f"{field}: must be >= 0 (got {value})")
    return value


def _text(value, field, max_len=200):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: must be a nonempty string")
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"{field}: too long (max {max_len} characters)")
    return value


def _parse_catalog(payload):
    """Validate the catalog list payload and return CSV text."""
    if not isinstance(payload, list) or not payload:
        raise ValueError("catalog: must be a nonempty list of items")
    if len(payload) > 500:
        raise ValueError("catalog: too many items (max 500)")
    seen = set()
    rows = []
    for i, row in enumerate(payload):
        if not isinstance(row, dict):
            raise ValueError(f"catalog item {i}: must be an object")
        sku = _text(row.get("sku"), f"catalog item {i} sku", 100)
        name = _text(row.get("name"), f"catalog item {i} name", 200)
        available = _cents(row.get("available"), f"catalog item {i} available")
        price = _cents(row.get("unit_price_cents"),
                       f"catalog item {i} unit_price_cents")
        if sku in seen:
            raise ValueError(f"catalog: duplicate SKU {sku!r}")
        seen.add(sku)
        rows.append((sku, name, available, price))

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CATALOG_COLUMNS)
    writer.writerows(rows)
    return buf.getvalue()


def _parse_items(payload):
    """Validate the requested-items list and return CSV text."""
    if not isinstance(payload, list) or not payload:
        raise ValueError("items: must be a nonempty list of {sku, quantity}")
    if len(payload) > 500:
        raise ValueError("items: too many lines (max 500)")
    quantities = {}
    for i, row in enumerate(payload):
        if not isinstance(row, dict):
            raise ValueError(f"item {i}: must be an object")
        sku = _text(row.get("sku"), f"item {i} sku", 100)
        quantity = row.get("quantity")
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValueError(f"item {i} quantity: must be an integer")
        if quantity <= 0:
            raise ValueError(
                f"item {i} quantity: must be > 0 (got {quantity})")
        quantities[sku] = quantities.get(sku, 0) + quantity

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(REQUEST_COLUMNS)
    for sku in sorted(quantities):
        writer.writerow([sku, quantities[sku]])
    return buf.getvalue()


def _optional_text(value, field, max_len=200):
    """Optional string field: None/missing/blank -> '', otherwise validated."""
    if value is None:
        return ""
    if not isinstance(value, str) or not value.strip():
        return ""
    return _text(value, field, max_len)


def _cents_to_str(cents):
    """Format integer cents as a dollar string for customer-facing output."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100}.{cents % 100:02d}"


def _html_escape(text):
    """Minimal HTML escaping for the printable proposal (user data only)."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def render_proposal(store, project_id, revision=None):
    """Customer-facing printable HTML proposal for one estimate revision.

    Shows only customer-visible information: project name, customer name,
    line items with prices, discount and simulated tax totals. Internal cost,
    direct-cost, gross-profit and margin data is deliberately excluded.
    Raises ValueError for unknown projects/revisions (-> HTTP 400).
    """
    est = store.get_estimate(project_id, revision)
    project = store.get_project(project_id)
    customer = None
    if project["customer_id"]:
        customer = store.get_customer(project["customer_id"])
    lines = store.get_estimate_lines(project_id, est["revision"])
    tax_bps = store.get_setting_int("tax_bps", 0)

    rows_html = []
    if lines:
        for line in lines:
            rows_html.append(
                "<tr>"
                f"<td>{_html_escape(line['room_id'])}</td>"
                f"<td>{_html_escape(line['description'])}</td>"
                f"<td class='num'>{line['quantity']}</td>"
                f"<td class='num'>{_cents_to_str(line['unit_cost_cents'])}</td>"
                f"<td class='num'>{_cents_to_str(line['line_total_cents'])}</td>"
                "</tr>")
    else:
        for item in est["quote"]["items"]:
            rows_html.append(
                "<tr>"
                f"<td>{_html_escape(item['name'])}</td>"
                f"<td class='num'>{item['quantity']}</td>"
                f"<td class='num'>{_cents_to_str(item['unit_price_cents'])}</td>"
                f"<td class='num'>{_cents_to_str(item['line_total_cents'])}</td>"
                "</tr>")

    customer_name = customer["name"] if customer else "Valued Customer"
    tax_amount_cents = compute_tax_cents(est["total_cents"], tax_bps)
    total_with_tax = est["total_cents"] + tax_amount_cents

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Proposal — {_html_escape(project['name'])}</title>
<style>
  body {{ font-family: Georgia, serif; margin: 2rem auto; max-width: 720px;
         color: #222; }}
  h1 {{ border-bottom: 2px solid #444; padding-bottom: .3rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
  th, td {{ border-bottom: 1px solid #ccc; padding: .4rem .5rem; text-align: left; }}
  td.num, th.num {{ text-align: right; }}
  tfoot td {{ font-weight: bold; border-top: 2px solid #444; }}
  .meta {{ color: #555; font-size: .9rem; }}
  @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
<h1>Remodeling Proposal</h1>
<p class="meta">Project: {_html_escape(project['name'])} &middot;
   Prepared for: {_html_escape(customer_name)} &middot;
   Revision {est['revision']}</p>
<table>
<thead><tr><th>Room / Item</th><th>Description</th><th class="num">Qty</th>
<th class="num">Unit</th><th class="num">Amount</th></tr></thead>
<tbody>{''.join(rows_html)}</tbody>
<tfoot>
{'<tr><td colspan="4">Subtotal (materials + labor)</td><td class="num">' + _cents_to_str(est['material_cents'] + est['labor_cents']) + '</td></tr>' if lines else ''}
{('<tr><td colspan="4">Discount</td><td class="num">&minus;' + _cents_to_str(est['discount_cents']) + '</td></tr>') if est['discount_cents'] else ''}
{('<tr><td colspan="4">Overhead</td><td class="num">' + _cents_to_str(est['overhead_cents']) + '</td></tr>') if est['overhead_cents'] else ''}
<tr><td colspan="4">Estimated Total (excl. tax)</td>
    <td class="num">{_cents_to_str(est['total_cents'])}</td></tr>
{('<tr><td colspan="4">Estimated Tax</td><td class="num">' + _cents_to_str(tax_amount_cents) + '</td></tr>') if tax_bps else ''}
<tr><td colspan="4">Total (incl. estimated tax)</td>
    <td class="num">{_cents_to_str(total_with_tax)}</td></tr>
</tfoot>
</table>
<p class="meta">This proposal is an estimate only; final pricing may change with
site conditions. Approved change orders are billed separately.</p>
<script>window.addEventListener("load", () => {{
  if (new URLSearchParams(location.search).has("print")) window.print();
}});</script>
</body>
</html>
"""


def _csv_text(text):
    """Write CSV text to a temp file, returning (path, cleanup callback)."""
    fd, path = tempfile.mkstemp(suffix=".csv", prefix="ra06_")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as handle:
        handle.write(text)

    def cleanup():
        try:
            os.unlink(path)
        except OSError:
            pass
    return path, cleanup


# --- request handler ----------------------------------------------------------

class AppHandler(BaseHTTPRequestHandler):
    server_version = "RA06/1.0"
    db_path = "projects.db"
    catalog_path = "sample_catalog.csv"
    store_lock = threading.Lock()

    def log_message(self, fmt, *args):  # keep test output quiet by default
        if os.environ.get("RA06_VERBOSE"):
            super().log_message(fmt, *args)

    # -- plumbing -------------------------------------------------------------

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_csv(self, status, text, filename):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition",
                         f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            raise ValueError("request body is required")
        if length > MAX_BODY_BYTES:
            raise ValueError("request body too large")
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError(f"invalid JSON body: {exc}")
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        return payload

    def _with_store(self, fn):
        """Open a per-request store (thread-safe), run fn(store), close it."""
        with self.store_lock:
            store = ProjectStore(self.db_path)
            try:
                return fn(store)
            finally:
                store.close()

    # -- static files -----------------------------------------------------------

    def _serve_static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        full = os.path.realpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep):
            self._send_json(403, {"error": "forbidden"})
            return
        if not os.path.isfile(full):
            self._send_json(404, {"error": "not found"})
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }.get(os.path.splitext(full)[1], "application/octet-stream")
        with open(full, "rb") as handle:
            body = handle.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # -- routing ------------------------------------------------------------------

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/health":
                return self._send_json(200, {"status": "ok"})
            if path == "/api/projects":
                projects = self._with_store(lambda s: s.list_projects())
                return self._send_json(200, {"projects": projects})
            if path == "/api/catalog":
                return self._handle_catalog_get()
            if path == "/api/report":
                report = self._with_store(build_report)
                return self._send_json(200, report)
            if path == "/api/customers":
                customers = self._with_store(lambda s: s.list_customers())
                return self._send_json(200, {"customers": customers})
            if path.startswith("/api/customers/"):
                parts = path.split("/")  # ['', api, customers, ID] or [..., contacts]
                customer_id = unquote(parts[3])
                if len(parts) == 4:
                    customer = self._with_store(lambda s: s.get_customer(customer_id))
                    return self._send_json(200, customer)
                raise ValueError("unknown API endpoint")
            if path == "/api/packages":
                packages = self._with_store(lambda s: s.list_packages())
                return self._send_json(200, {"packages": packages})
            if path == "/api/settings":
                settings = self._with_store(
                    lambda s: {"tax_bps": s.get_setting_int("tax_bps", 0)})
                return self._send_json(200, settings)
            if path == "/api/change-orders":
                orders = self._with_store(lambda s: s.list_change_orders())
                return self._send_json(200, {"change_orders": orders})
            if path == "/api/portfolio-financials":
                stage = parse_qs(parsed.query).get("stage", [None])[0]
                report = self._with_store(
                    lambda s: build_portfolio_report(s, stage=stage))
                return self._send_json(200, report)
            if path.startswith("/api/projects/"):
                return self._handle_project_get(path)
        except ValueError as exc:
            return self._send_json(400, {"error": str(exc)})
        except OSError as exc:
            return self._send_json(500, {"error": f"server error: {exc}"})
        if path.startswith("/api/"):
            return self._send_json(404, {"error": "unknown API endpoint"})
        return self._serve_static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()
            if path == "/api/projects":
                project_id = _text(payload.get("project_id"), "project_id", 100)
                name = _text(payload.get("name"), "name")
                self._with_store(
                    lambda s: s.create_project(project_id, name))
                return self._send_json(201, {"project_id": project_id,
                                             "name": name})
            if path == "/api/customers":
                customer_id = _text(payload.get("customer_id"), "customer_id", 100)
                name = _text(payload.get("name"), "name")
                email = _optional_text(payload.get("email"), "email")
                phone = _optional_text(payload.get("phone"), "phone")
                address = _optional_text(payload.get("address"), "address")
                self._with_store(lambda s: s.create_customer(
                    customer_id, name, email, phone, address))
                return self._send_json(201, {"customer_id": customer_id,
                                             "name": name})
            if path.startswith("/api/customers/") and \
                    path.endswith("/contacts"):
                parts = path.split("/")  # ['', api, customers, ID, contacts]
                customer_id = unquote(parts[3])
                kind = _text(payload.get("kind"), "kind", 20)
                value = _text(payload.get("value"), "value")
                note = _optional_text(payload.get("note"), "note")
                contact_id = self._with_store(
                    lambda s: s.add_contact(customer_id, kind, value, note))
                return self._send_json(201, {"contact_id": contact_id})
            if path.startswith("/api/change-orders/") and \
                    path.endswith("/state"):
                parts = path.split("/")  # ['', api, change-orders, ID, state]
                order_id = int(parts[3])  # ValueError -> 400
                state = _text(payload.get("state"), "state", 20)
                new_state = self._with_store(
                    lambda s: s.set_change_order_state(order_id, state))
                return self._send_json(200, {"change_order_id": order_id,
                                             "state": new_state})
            if path == "/api/packages":
                package_id = _text(payload.get("package_id"), "package_id", 100)
                name = _text(payload.get("name"), "name")
                package_type = _text(payload.get("package_type"), "package_type", 50)
                material_cents = _cents(payload.get("material_cents", 0),
                                        "material_cents")
                labor_cents = _cents(payload.get("labor_cents", 0), "labor_cents")
                items = payload.get("items")
                self._with_store(lambda s: s.save_package({
                    "package_id": package_id, "name": name,
                    "package_type": package_type,
                    "material_cents": material_cents,
                    "labor_cents": labor_cents, "items": items}))
                return self._send_json(201, {"package_id": package_id})
            if path == "/api/settings":
                key = _text(payload.get("key"), "key", 100)
                value = payload.get("value")
                if not isinstance(value, str):
                    raise ValueError("value: must be a string")
                self._with_store(lambda s: s.set_setting(key, value))
                return self._send_json(200, {"key": key, "value": value})
            if path.startswith("/api/projects/") and \
                    path.endswith("/estimates"):
                parts = path.split("/")  # ['', api, projects, ID, estimates]
                project_id = unquote(parts[3])
                return self._handle_save_estimate(project_id, payload)
            if path.startswith("/api/projects/"):
                parts = path.split("/")
                project_id = unquote(parts[3])
                if len(parts) == 5 and parts[4] == "customer":
                    customer_id = payload.get("customer_id")
                    self._with_store(lambda s: s.assign_project_customer(
                        project_id, customer_id))
                    return self._send_json(200, {"project_id": project_id,
                                                 "customer_id": customer_id})
                if len(parts) == 5 and parts[4] == "stage":
                    stage = _text(payload.get("stage"), "stage", 30)
                    new_stage = self._with_store(
                        lambda s: s.set_stage(project_id, stage))
                    return self._send_json(200, {"project_id": project_id,
                                                 "stage": new_stage})
                if len(parts) == 5 and parts[4] == "lines":
                    revision = payload.get("revision")
                    lines = payload.get("lines")
                    count = self._with_store(
                        lambda s: s.save_estimate_lines(project_id, revision, lines))
                    return self._send_json(201, {"project_id": project_id,
                                                 "revision": revision,
                                                 "line_count": count})
                if len(parts) == 5 and parts[4] == "change-orders":
                    description = _text(payload.get("description"), "description")
                    amount_cents = _cents(payload.get("amount_cents"), "amount_cents")
                    order_id = self._with_store(lambda s: s.create_change_order(
                        project_id, description, amount_cents))
                    return self._send_json(201, {"change_order_id": order_id,
                                                 "project_id": project_id,
                                                 "state": "pending"})
                # RA12 sub-resources -----------------------------------------
                if len(parts) == 5 and parts[4] == "expenses":
                    txn_ref = _text(payload.get("txn_ref"), "txn_ref", 100)
                    category = _text(payload.get("category"), "category", 30)
                    description = _text(payload.get("description"), "description")
                    txn_date = _text(payload.get("txn_date"), "txn_date", 20)
                    amount_cents = _cents(payload.get("amount_cents"),
                                          "amount_cents")
                    stored = self._with_store(
                        lambda s: s.record_expense(project_id, txn_ref, category,
                                                   description, txn_date,
                                                   amount_cents))
                    return self._send_json(201 if stored else 200, {
                        "project_id": project_id, "txn_ref": txn_ref,
                        "stored": stored})
                if len(parts) == 5 and parts[4] == "payments":
                    txn_ref = _text(payload.get("txn_ref"), "txn_ref", 100)
                    description = _text(payload.get("description"), "description")
                    txn_date = _text(payload.get("txn_date"), "txn_date", 20)
                    amount_cents = _cents(payload.get("amount_cents"),
                                          "amount_cents")
                    stored = self._with_store(
                        lambda s: s.record_payment(project_id, txn_ref,
                                                   description, txn_date,
                                                   amount_cents))
                    return self._send_json(201 if stored else 200, {
                        "project_id": project_id, "txn_ref": txn_ref,
                        "stored": stored})
                raise ValueError("unknown API endpoint")
        except ValueError as exc:
            return self._send_json(400, {"error": str(exc)})
        except OSError as exc:
            return self._send_json(500, {"error": f"server error: {exc}"})
        if path.startswith("/api/"):
            return self._send_json(404, {"error": "unknown API endpoint"})
        self._send_json(405, {"error": "method not allowed"})

    # -- endpoints ------------------------------------------------------------------

    def _handle_catalog_get(self):
        catalog_path = os.path.realpath(self.catalog_path)
        if not os.path.isfile(catalog_path):
            raise ValueError(f"catalog file not found: {self.catalog_path}")
        catalog = self._with_store(
            lambda s: load_catalog(catalog_path))
        items = sorted(catalog.values(), key=lambda r: r["sku"])
        return self._send_json(200, {"items": items})

    def _handle_project_get(self, path):
        parts = path.split("/")  # ['', api, projects, ID, estimates?, rev?, export.csv?]
        if len(parts) < 4 or not parts[3]:
            raise ValueError("project_id is required")
        project_id = unquote(parts[3])  # decode %20 etc. so IDs with spaces work
        query = parse_qs(urlparse(self.path).query)

        known = self._with_store(
            lambda s: any(p["project_id"] == project_id
                          for p in s.list_projects()))
        if not known:
            return self._send_json(404, {"error": f"unknown project {project_id!r}"})

        # ['', 'api', 'projects', ID, 'estimates', REV, 'export.csv']
        if len(parts) == 7 and parts[4] == "estimates" and parts[6] == "export.csv":
            revision = int(parts[5])
            fd, tmp = tempfile.mkstemp(suffix=".csv", prefix="ra06_export_")
            os.close(fd)
            try:
                self._with_store(
                    lambda s: s.export_estimate(project_id, revision, tmp))
                with open(tmp, "rb") as handle:
                    body = handle.read()
            finally:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            # Content-Disposition headers must be latin-1 encodable; use an
            # ASCII fallback name when the project ID has other characters.
            filename = f"{project_id}-r{revision}.csv"
            try:
                filename.encode("latin-1")
            except UnicodeEncodeError:
                filename = f"project-export-r{revision}.csv"
            return self._send_csv(200, body.decode("utf-8"), filename)

        # RA08 sub-resources -------------------------------------------------
        if len(parts) == 5 and parts[4] == "stage":
            project = self._with_store(lambda s: s.get_project(project_id))
            return self._send_json(200, {"project_id": project_id,
                                         "stage": project["stage"],
                                         "allowed_next": sorted(
                                             _NEXT_STAGES[project["stage"]])})
        if len(parts) == 5 and parts[4] == "lines":
            if "revision" in query:
                revision = int(query["revision"][0])  # ValueError -> 400
            else:
                revisions = self._with_store(lambda s: s.list_revisions(project_id))
                if not revisions:
                    raise ValueError(
                        f"no estimates saved for project {project_id!r}")
                revision = revisions[0]["revision"]
            lines = self._with_store(
                lambda s: s.get_estimate_lines(project_id, revision))
            return self._send_json(200, {"project_id": project_id,
                                         "revision": revision, "lines": lines})
        if len(parts) == 5 and parts[4] == "change-orders":
            orders = self._with_store(
                lambda s: s.list_change_orders(project_id))
            return self._send_json(200, {"project_id": project_id,
                                         "change_orders": orders})
        if len(parts) == 5 and parts[4] == "financials":
            revision = int(query["revision"][0]) if "revision" in query else None
            summary = self._with_store(
                lambda s: s.get_financial_summary(project_id, revision))
            return self._send_json(200, summary)
        # RA12 sub-resources -------------------------------------------------
        if len(parts) == 5 and parts[4] == "expenses":
            # Unknown projects are rejected here too (RA12: no silent empty ledgers).
            self._with_store(lambda s: s.get_project(project_id))
            expenses = self._with_store(lambda s: s.list_expenses(project_id))
            return self._send_json(200, {"project_id": project_id,
                                         "expenses": expenses})
        if len(parts) == 5 and parts[4] == "payments":
            self._with_store(lambda s: s.get_project(project_id))
            payments = self._with_store(lambda s: s.list_payments(project_id))
            return self._send_json(200, {"project_id": project_id,
                                         "payments": payments})
        if len(parts) == 5 and parts[4] == "job-cost-report":
            report = self._with_store(
                lambda s: s.get_job_cost_report(project_id))
            return self._send_json(200, report)
        if len(parts) == 5 and parts[4] == "proposal":
            revision = int(query["revision"][0]) if "revision" in query else None
            html = self._with_store(
                lambda s: render_proposal(s, project_id, revision))
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return None

        if len(parts) == 4 or (len(parts) == 5 and parts[4] == "estimates"):
            if len(parts) == 4:
                def _detail(s):
                    return {"project": s.get_project(project_id),
                            "revisions": s.list_revisions(project_id)}
                detail = self._with_store(_detail)
                project = detail["project"]
                return self._send_json(200, {"project_id": project_id,
                                             "name": project["name"],
                                             "stage": project["stage"],
                                             "customer_id": project["customer_id"],
                                             "revisions": detail["revisions"]})
            if "revision" in query:
                revision = int(query["revision"][0])  # ValueError -> 400
                estimate = self._with_store(
                    lambda s: s.get_estimate(project_id, revision))
            else:
                estimate = self._with_store(
                    lambda s: s.get_estimate(project_id))
            return self._send_json(200, estimate)

        raise ValueError("unknown API endpoint")

    def _handle_save_estimate(self, project_id, payload):
        catalog_csv = _parse_catalog(payload.get("catalog"))
        requests_csv = _parse_items(payload.get("items"))
        labor = _cents(payload.get("labor_cents", 0), "labor_cents")
        overhead = _cents(payload.get("overhead_cents", 0), "overhead_cents")
        discount = _cents(payload.get("discount_cents", 0), "discount_cents")

        catalog_path, clean_catalog = _csv_text(catalog_csv)
        requests_path, clean_requests = _csv_text(requests_csv)
        try:
            revision = self._with_store(
                lambda s: s.save_estimate(project_id, catalog_path,
                                          requests_path, labor_cents=labor,
                                          overhead_cents=overhead,
                                          discount_cents=discount))
            estimate = self._with_store(
                lambda s: s.get_estimate(project_id, revision))
        finally:
            clean_catalog()
            clean_requests()
        return self._send_json(201, {"revision": revision, "estimate": estimate})


# --- server -----------------------------------------------------------------------

def create_server(host="127.0.0.1", port=8642, db_path="projects.db",
                  catalog_path="sample_catalog.csv"):
    """Create a configured (not yet serving) HTTP server bound to `host`."""
    handler = type("BoundHandler", (AppHandler,), {
        "db_path": os.path.abspath(db_path),
        "catalog_path": os.path.abspath(catalog_path),
    })
    return ThreadingHTTPServer((host, port), handler)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="app.py", description="RA06 local web app (loopback only).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8642)
    parser.add_argument("--db", default=os.path.join(BASE_DIR, "projects.db"))
    parser.add_argument("--catalog",
                        default=os.path.join(BASE_DIR, "sample_catalog.csv"))
    args = parser.parse_args(argv)

    if args.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("error: refusing to bind beyond loopback "
                         "(use 127.0.0.1)")
    server = create_server(args.host, args.port, args.db, args.catalog)
    actual_host, actual_port = server.server_address[:2]
    print(f"RA06 app running at http://{actual_host}:{actual_port} "
          f"(db: {args.db}) — press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())