# Inventory & Project-Material Estimating Tool

A Python 3 application that builds material quotes from a product catalog and
a set of requests, plus a persistent project estimating layer backed by
SQLite, plus (RA06) a local web dashboard. **Standard library only** — no
third-party dependencies.

## Files

| File | Purpose |
|------|---------|
| `quote.py` | Library (`build_quote`) and CLI |
| `test_quote.py` | unittest suite for quote.py (26 tests) |
| `projects.py` | Persistent project store (`ProjectStore`) and CLI |
| `test_projects.py` | unittest suite for projects.py (23 tests) |
| `report_ra05.py` | RA05 latest-estimate reporting module |
| `app.py` | RA06 local web app: HTTP JSON API + static frontend server |
| `static/` | RA06 frontend (`index.html`, `style.css`, `app.js`) |
| `test_app.py` | RA06 API integration tests (18 tests, ephemeral ports) |
| `acceptance_ra02.py` | Independent acceptance suite (do not modify) |
| `sample_catalog.csv` | Example catalog input |
| `sample_requests.csv` | Example requests input |
| `sample_catalog_v2.csv` | Catalog with a changed price (BOLT-M8: 15 → 18) |
| `sample_requests_remodel.csv` | Smaller example request set for demos |
| `README.md` | This file |
| `STATUS.md` | Progress / validation record |

## CSV formats

Catalog (`sample_catalog.csv`):

```csv
sku,name,available,unit_price_cents
BOLT-M8,M8 hex bolt,500,15
```

Requests (`sample_requests.csv`) — repeated SKUs are combined:

```csv
sku,quantity
BOLT-M8,200
BOLT-M8,150
```

## Library API

```python
from quote import build_quote

quote = build_quote("catalog.csv", "requests.csv")
# {
#   "items": [
#     {"sku", "name", "quantity", "available", "shortage",
#      "unit_price_cents", "line_total_cents"}, ...
#   ],
#   "total_cost_cents": int,
#   "all_available": bool,
# }
```

Behavior:

- Repeated request SKUs are summed into one line item.
- Items are sorted by SKU.
- `shortage = max(0, quantity - available)`.
- All money is integer cents; no floating-point arithmetic anywhere.
- `all_available` is true only when every item has zero shortage.
- An empty requests file (valid header) yields `items: []`,
  `total_cost_cents: 0`, `all_available: true`.

## Validation (raises `ValueError`)

- Duplicate catalog SKUs; unknown request SKUs
- Missing required columns in either CSV
- Empty SKU or name fields
- Non-integer values for `available`, `unit_price_cents`, `quantity`
- Negative inventory counts or prices
- Requested quantities ≤ 0

## CLI

```bash
python quote.py catalog.csv requests.csv
```

- Success: valid JSON on stdout, exit code **0**.
- Invalid input (or wrong argument count): error message on stderr, exit code **2**.

Example with the sample files:

```bash
python quote.py sample_catalog.csv sample_requests.csv
```

The sample data intentionally includes a shortage (`PAINT-WHT` requests 10,
only 8 available), so `all_available` is `false` and that line shows
`"shortage": 2`.

## Project estimating (`projects.py`)

`ProjectStore(db_path)` persists projects and estimate revisions in a SQLite
database. Every saved estimate is an immutable snapshot of the material quote
at save time (via `quote.build_quote`), so later catalog price changes never
alter stored revisions. All money values are integer cents; totals follow
`total = materials + labor + overhead − discount`.

```python
from projects import ProjectStore

store = ProjectStore("projects.db")
store.create_project("p1", "Garage Remodel")          # unique, nonempty IDs/names
rev = store.save_estimate(
    "p1", "catalog.csv", "requests.csv",
    labor_cents=25000, overhead_cents=4000)           # revision 1 for p1
latest = store.get_estimate("p1")                     # latest revision
old    = store.get_estimate("p1", revision=1)         # unchanged snapshot
store.list_projects()                                 # sorted by project ID
store.export_estimate("p1", 1, "export.csv")          # item-level CSV
```

An estimate dict contains `project_id`, `revision`, `quote` (the full quote
snapshot), and `material_cents`, `labor_cents`, `overhead_cents`,
`discount_cents`, `total_cents`.

Validation (raises `ValueError`): empty/whitespace project IDs or names,
duplicate project IDs, unknown projects or revisions, negative amounts,
non-integer amounts, discounts exceeding the subtotal, and any invalid CSV
input. Failed saves are atomic — no partial revision is ever created.

### CLI

```bash
python3 projects.py create DB PROJECT_ID NAME
python3 projects.py save DB PROJECT_ID CATALOG_CSV REQUESTS_CSV \
    [--labor-cents N] [--overhead-cents N] [--discount-cents N]
python3 projects.py view DB PROJECT_ID [REVISION]   # default: latest, JSON on stdout
python3 projects.py list DB                          # JSON summaries sorted by ID
python3 projects.py export DB PROJECT_ID REVISION OUTPUT_CSV
```

Success exits **0**; invalid input prints `error: ...` to stderr and exits **2**.

Demo (fictional data):

```bash
python3 projects.py create demo.db p1 "Garage Remodel"
python3 projects.py save demo.db p1 sample_catalog.csv sample_requests_remodel.csv \
    --labor-cents 25000 --overhead-cents 4000        # revision 1: total 36725
python3 projects.py save demo.db p1 sample_catalog_v2.csv sample_requests_remodel.csv \
    --discount-cents 5000                            # revision 2 (new bolt price)
python3 projects.py view demo.db p1                  # latest revision, JSON
python3 projects.py export demo.db p1 1 export.csv   # item-level CSV
```

Revision 1 keeps the original BOLT-M8 price (materials 7725 cents) even after
`sample_catalog_v2.csv` raises it to 18 cents.

## Web application (`app.py`, RA06)

A local dashboard for a residential remodeling contractor: project creation
and listing, catalog browsing, estimate creation (quantities, labor, overhead,
discounts), inventory shortages, revision history with immutable snapshots,
portfolio reporting and CSV export. Standard library only; the server binds
to loopback (`127.0.0.1`) and is not intended for external exposure.

```bash
python3 app.py [--host 127.0.0.1] [--port 8642] [--db projects.db] \
               [--catalog sample_catalog.csv]
# then open http://127.0.0.1:8642 in a browser
```

JSON API (all money in integer cents; invalid input → 400 with `{"error": ...}`):

| Method & path | Purpose |
|---|---|
| `GET /api/health` | liveness check |
| `GET /api/projects` · `POST /api/projects` `{project_id, name}` | list / create projects |
| `GET /api/projects/<id>` | revision summaries (newest first) |
| `GET /api/projects/<id>/estimates[?revision=N]` | full estimate (default: latest) |
| `POST /api/projects/<id>/estimates` | save a new immutable revision; body `{catalog: [...], items: [{sku, quantity}], labor_cents, overhead_cents, discount_cents}` |
| `GET /api/projects/<id>/estimates/<rev>/export.csv` | item-level CSV download |
| `GET /api/catalog` | catalog rows from the configured catalog file |
| `GET /api/report` | RA05 report dict over latest estimates |

Project IDs in URLs must be percent-encoded (e.g. `Bath 101` →
`/api/projects/Bath%20101`); the server decodes them, so IDs containing spaces
or Unicode characters work consistently across retrieval, estimate saving,
revision history and CSV export. CSV downloads for IDs with non-latin-1
characters use an ASCII fallback filename (`project-export-rN.csv`).

The frontend renders all user-entered strings with `textContent` (no HTML
injection), shows loading indicators and error banners, and is responsive for
narrow screens. Failed saves never create partial revisions; totals follow
`total = materials + labor + overhead − discount` exactly in integer cents.

## Tests

```bash
python3 -m unittest test_quote -v       # 26 tests
python3 -m unittest test_projects -v    # 23 tests
python3 -m unittest test_report_ra05 -v # 7 tests
python3 -m unittest test_app -v         # 18 RA06 API tests (temp DBs, ephemeral ports)
python3 acceptance_ra02.py              # 16/16 (unmodified)
python3 acceptance_ra03.py              # 11/11 (unmodified)
python3 stress_ra05.py                  # endurance suite (unmodified)
```

`test_quote.py` coverage: normal quoting, combined requests, shortages,
boundary conditions, all validation errors, and CLI behavior.
`test_projects.py` coverage: persistence across reopened connections, multiple
projects, revision history and per-project numbering, changed catalog prices
leaving old revisions intact, exact integer arithmetic, invalid input, atomic
failure behavior, CSV export, and the projects CLI.
## RA08 — residential contractor management

RA08 extends the estimating app into a contractor management system built on
the same stdlib-only stack (Python + SQLite backend, native HTML/CSS/JS
frontend). Money is integer cents throughout; tax rates are integer basis
points (`tax_bps`, 0–5000).

### Business rules (`ra08_core.py`)

- **Lifecycle state machine:** `draft → quoted → approved → scheduled →
  in progress → completed → cancelled`. Transitions follow a fixed allow-list;
  invalid moves raise `ValueError` (API returns 400).
- **Financials:** revenue = estimate total (already net of discounts) plus
  *approved* change orders only. Estimated direct costs are materials +
  direct installation labor; overhead is a business expense, not a direct cost
  (RA10). Gross profit is signed: `revenue − estimated direct costs`, negative
  when the project makes a loss (RA09 fix — earlier versions floored it at 0).
  Because costs are estimates, the metric is an *estimate of profitability*,
  not actual job profit. Margin is reported in basis points with matching sign,
  rounded half-away-from-zero; margin is exactly 0 when revenue is 0, and gross
  profit may never exceed revenue (guard restored in RA10). Tax is simulated as
  `round_half_up(revenue × tax_bps / 10000)`.
- **Room-line rules (RA10):** saved material/labor lines must reconcile exactly
  with the revision's `material_cents`/`labor_cents`; mismatches are rejected
  atomically. Revisions are immutable once lines are saved — an identical repeat
  is idempotent, a conflicting resubmission is rejected; changes belong in a new
  estimate revision.
- **Change orders:** only `approved` orders add to contract value; `pending`
  and `rejected` never do.
- **Service packages:** typed `tub_to_shower`, `replacement_shower`,
  `replacement_bathtub`, each with material/labor cents and a catalog item list.

### API additions

| Method & path | Purpose |
|---|---|
| `GET/POST /api/customers` · `GET /api/customers/<id>` | customers; detail adds contacts + linked projects |
| `POST /api/customers/<id>/contacts` | add a contact (`kind` email/phone/address/other) |
| `POST /api/projects/<id>/customer` | associate/clear a project's customer |
| `GET/POST /api/projects/<id>/stage` | read stage + allowed next; transition |
| `GET/POST /api/projects/<id>/lines[?revision=N]` | room-based estimate lines |
| `GET/POST /api/packages` | list / upsert service packages |
| `GET/POST /api/settings` | read / write settings (`tax_bps`) |
| `GET/POST /api/projects/<id>/change-orders` · `POST /api/change-orders/<oid>/state` | change orders + state |
| `GET /api/projects/<id>/financials[?revision=N]` | financial summary dict |
| `GET /api/projects/<id>/proposal[?revision=N]` | printable HTML proposal |

Migrations run automatically on first store open and are idempotent via the
`schema_migrations` tracking table.

### Tests

```bash
python3 -m unittest test_ra08 -v   # 41 RA08 tests (rules, lifecycle, migrations, signed-profit scenarios, line reconciliation/immutability, API)
```

RA08 regression status: `test_quote`, `test_projects`, `test_report_ra05`,
`test_app`, and the RA02/RA03/RA07 acceptance suites and RA05 stress suite all
pass unchanged. See STATUS.md for verified counts.

## RA12 — actual job costing and payment tracking

### Store (`projects.py`)

| Method | Purpose |
|---|---|
| `record_expense(project_id, txn_ref, category, description, txn_date, amount_cents)` | immutable actual expense; categories `materials/labor/subcontractors/other`; returns True when stored, False on identical idempotent repeat; raises ValueError on conflicts/malformed input |
| `list_expenses(project_id)` | ledger ordered by date then ref |
| `record_payment(...)` / `list_payments(project_id)` | customer payments (deposits/progress/final), same immutability rules |
| `get_job_cost_report(project_id)` | estimated-vs-actual profitability and balance due; read-only |

Migration 2 (`migrations.py`) adds the `expenses` and `payments` tables
additively; historical estimates, lines and change orders are untouched.

### API additions

| Method & path | Purpose |
|---|---|
| `GET/POST /api/projects/<id>/expenses` | list / record actual expenses (201 stored, 200 idempotent, 400 invalid) |
| `GET/POST /api/projects/<id>/payments` | list / record customer payments |
| `GET /api/projects/<id>/job-cost-report` | read-only report: `project_id`, `revision`, `revenue_cents`, `estimated_direct_cost_cents`, `actual_cost_cents`, `cost_variance_cents`, `actual_gross_profit_cents`, `actual_margin_bps`, `total_with_tax_cents`, `payments_received_cents`, `balance_due_cents` |

All amounts are integer cents (no floating point). Negative profits,
variances and balances (overpayments) are preserved; zero revenue yields a
zero margin. The dashboard has expense/payment entry forms, ledger tables and
a job-cost summary line.

### Tests

```bash
python3 -m unittest test_ra12 -v   # 24 RA12 tests (store + HTTP integration)
```
