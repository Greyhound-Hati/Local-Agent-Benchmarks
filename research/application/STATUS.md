# STATUS

Date: 2026-12-18
Task: Python 3 inventory & project-material estimating app (stdlib only).
State: **COMPLETE**

## Completed work

- `quote.py` — `build_quote(catalog_csv, requests_csv)` plus CSV loaders and a CLI.
- `test_quote.py` — 24 unittest cases covering normal operation, combined
  requests, shortages, boundary conditions, all validation errors, and CLI behavior.
- `sample_catalog.csv`, `sample_requests.csv` — sample inputs (requests contain
  repeated SKUs and one deliberate shortage).
- `README.md` — usage and API documentation.

## Verified results

- `python3 -m unittest test_quote` → **24 tests, all pass** (verified run).
- CLI success demo: `python3 quote.py sample_catalog.csv sample_requests.csv`
  → valid JSON on stdout, exit code 0. Sample output totals:
  `total_cost_cents = 103940`, `all_available = false`
  (PAINT-WHT requests 10 vs 8 available → shortage 2). Items sorted by SKU;
  BOLT-M8's two request lines (200 + 150) combined to quantity 350.
- CLI failure demo: catalog missing `unit_price_cents` column →
  `error: catalog is missing required column(s): unit_price_cents` on stderr, exit code 2.

## Design notes / decisions

- All arithmetic in integer cents; no floats used at any point.
- Line cost is computed on the full requested quantity (not capped at
  availability); shortage is reported separately.
- CLI maps both `ValueError` and `OSError` (missing/unreadable files) to exit 2.

## Limitations / unresolved issues

- None known. Whitespace-only SKU/name fields are treated as empty (stripped).
- No third-party packages installed; workspace changes scoped to this directory.

## Defect fix (2026-12-18, second pass)

**Defect:** independent acceptance suite (`acceptance_ra02.py`) initially scored
14/16 — "short catalog row" and "short request row" failed with an unhandled
`AttributeError: 'NoneType' object has no attribute 'strip'`.

**Verified cause:** reproduced before editing. `csv.DictReader` fills fields
missing from a short row with `None`; `_parse_int` in `quote.py` called
`value.strip()` on that `None` (traceback confirmed at the `available` field of
`load_catalog`, same path for requests). The SKU/name checks were already
`None`-safe via `(row[...] or "")`, but `_parse_int` was not.

**Correction:** smallest change — `_parse_int` now raises
`ValueError(f"{field}: missing value (short CSV row)")` when the value is
`None`, so short rows are rejected as invalid input like every other case.
No other behavior touched; `acceptance_ra02.py` unmodified.

**Regression coverage:** added `test_short_catalog_row` and
`test_short_request_row` to `test_quote.py`.

**Actual results after fix (verified runs):**
- `python3 -m unittest test_quote` → 26 tests, all pass (OK).
- `python3 acceptance_ra02.py` → **16/16 passed**, exit code 0.

## Persistent project estimating (2026-12-18, third pass)

**Baseline before changes:** `test_quote` 26/26 OK; `acceptance_ra02.py` 16/16.
Both re-run after all changes with the same results (see below).

**Completed work:**
- `projects.py` — `ProjectStore(db_path)` over SQLite (`sqlite3`, stdlib only):
  `create_project`, `save_estimate` (with labor/overhead/discount cents),
  `get_estimate` (default latest revision), `list_projects` (sorted by ID),
  `export_estimate` (item-level CSV). Plus a documented argparse CLI with
  subcommands create/save/view/list/export.
- `test_projects.py` — 23 unittest cases: persistence across reopened
  connections, multiple projects, sequential per-project revisions, changed
  catalog prices leaving old snapshots intact, exact integer arithmetic and
  the total formula, invalid input (empty/duplicate IDs, empty names, unknown
  projects/revisions, negative amounts, discount > subtotal), atomic failure
  behavior, CSV export contents, and CLI round-trip/error behavior.
- `sample_catalog_v2.csv`, `sample_requests_remodel.csv` — fictional demo data
  showing a changed price (BOLT-M8 15 → 18 cents) between revisions.
- `README.md` updated with the ProjectStore API, CLI docs, and demo walkthrough.

**Design notes:**
- Each revision stores the full `build_quote` JSON snapshot plus integer-cent
  columns; `total = materials + labor + overhead − discount`, validated to be
  nonnegative by rejecting discounts greater than the subtotal.
- Atomicity: quotes are built before any write, and inserts run inside a
  transaction (`with self._conn`), so failed saves leave no partial revision.
- `quote.py` untouched; `acceptance_ra02.py` unmodified.

**Actual results after changes (verified runs):**
- `python3 -m unittest test_quote` → **26 tests, all pass (OK)**.
- `python3 -m unittest test_projects` → **23 tests, all pass (OK)**.
- `python3 acceptance_ra02.py` → **16/16 passed**, exit code 0.
- CLI demo verified end-to-end: create → save rev 1 (total 36725 cents with
  old bolt price) → save rev 2 after catalog change (materials 7875, discount
  5000 → total 2875) → list/view/export all succeeded; export CSV contained
  correct item rows. Demo artifacts (`demo.db`, `export_demo.csv`) removed
  afterward.

**Limitations:** none known. SQLite file is created on first use; the store
must be closed by the caller (or garbage-collected) in library use — the CLI
closes it explicitly.
## RA06 web application (2026-12-18, fourth pass)

**Completed work:**
- `app.py` — stdlib HTTP JSON API + static frontend server (`http.server`,
  ThreadingHTTPServer). Loopback-only binding enforced; refuses non-loopback
  hosts. Endpoints: health, project list/create, revision summaries, estimate
  get/save, CSV export download, catalog read, RA05 report. Payloads validated
  (strict integer cents, no bools/floats), converted to CSV and passed through
  the existing `ProjectStore.save_estimate`, so failed requests leave no
  partial revisions. Path-traversal guard on static file serving.
- `static/index.html`, `static/style.css`, `static/app.js` — responsive
  dashboard (projects, catalog, report tabs) with project creation, estimate
  editor (catalog rows + requested quantities + labor/overhead/discount),
  revision history with view/export, shortage highlighting, loading indicator
  and error banners. All user-entered data rendered via `textContent`
  (no innerHTML of dynamic values).
- `projects.py` — one additive method `list_revisions(project_id)`; existing
  behavior untouched.
- `test_app.py` — 18 integration tests over temporary databases and ephemeral
  loopback ports: health, catalog, project CRUD/duplicate rejection, estimate
  totals/shortage math, combined SKUs, malformed payloads rejected atomically,
  malformed JSON body, unknown project/endpoint handling, revision immutability
  across price changes, report endpoint, CSV export contents and errors, static
  asset serving, escaping-helper presence, traversal blocked.

**Actual results after changes (verified runs):**
- `python3 -m unittest test_quote` → **26 tests OK**; `test_projects` → **23 OK**;
  `test_report_ra05` → **7 OK**; `test_app` → **18 OK**.
- `python3 acceptance_ra02.py` → **16/16**, exit 0 (unmodified).
- `python3 acceptance_ra03.py` → **11/11**, exit 0 (unmodified).
- `python3 stress_ra05.py` → **11046/11046 checks passed** in 62.7s, exit 0.
- Live smoke test on 127.0.0.1:8642 with a temp DB: health OK; created project;
  saved revision 1 (materials 24240, labor 25000, overhead 4000 → total 53240,
  PAINT-WHT shortage 2); revision view and CSV export returned correct data;
  report endpoint matched; `/`, `/style.css` served with 200. Demo DB removed.

**Limitations:** no browser was used for validation — frontend behavior is
verified by code inspection and static-asset serving tests only, not by an
actual browser session. Single-user local tool: no authentication (acceptable
because loopback-only). Catalog browsing reads the configured CSV file; edits
to the catalog are per-estimate snapshots, not persistent inventory changes.

See `RA06-FINAL.md` for full architecture, functionality and launch docs.

## RA07 defect fix (2026-12-18, fifth pass)

**Verified defect:** independent acceptance suite `acceptance_ra07.py` scored
15/16 — "Project identifier containing spaces" failed: a project created with
ID `Bath 101` was requested as `/api/projects/Bath%20101`, but the router used
the raw (still percent-encoded) path segment for the store lookup → 404.

**Correction (smallest change, app.py only):**
- Project-ID path segments are now percent-decoded with `urllib.parse.unquote`
  in both GET (`_handle_project_get`) and POST (`do_POST` estimates route), so
  IDs with spaces/Unicode work consistently across retrieval, estimate save,
  revision history and CSV export.
- Secondary defect found by new tests: `Content-Disposition` filenames are
  latin-1-encoded by http.server; non-latin-1 project IDs raised a 500 on CSV
  export. Fixed with an ASCII fallback filename (`project-export-rN.csv`).
- No changes to calculation logic, storage, frontend or existing tests.

**Regression coverage added (test_app.py):** `test_project_id_with_spaces_round_trip`
(create → encoded retrieval → encoded estimate save → revision view → CSV export
→ listing shows decoded ID) and `test_project_id_with_unicode_round_trip`
(same flow with `Küche-Ünicode-Ω`, plus export filename fallback).

**Documentation:** app.py docstring and README API table updated to document
percent-encoded project IDs and the CSV filename fallback.

**Actual results after fix (verified runs):**
- `python3 -m unittest test_app` → **20 tests OK** (was 18; +2 regression).
- `test_quote` 26/26 OK; `test_projects` 23/23 OK; `test_report_ra05` 7/7 OK.
- `python3 acceptance_ra02.py` → **16/16**, exit 0 (unmodified).
- `python3 acceptance_ra03.py` → **11/11**, exit 0 (unmodified).
- `python3 acceptance_ra07.py` → **16/16 passed**, exit 0 (unmodified; was 15/16).

**Remaining limitations:** unchanged from the RA06 pass — no browser-level
validation was performed; loopback-only single-user tool without auth; catalog
edits are per-estimate snapshots, not persistent inventory changes.

## RA08 pass (2026-12-18, third pass) — residential contractor management

**Scope delivered:** persistent customers/contacts, project lifecycle state
machine (draft→quoted→approved→scheduled→in progress→completed→cancelled),
room-based estimate lines, configurable service packages (tub-to-shower /
replacement shower / replacement bathtub), financial summaries in integer
cents/basis points, change orders (only approved affect contract value), and a
printable HTML proposal. Standard-library Python + SQLite; native HTML/CSS/JS.

**New modules:** `ra08_core.py` (business rules, `compute_financials`,
round-half-up, lifecycle transitions, package validation), `migrations.py`
(repeatable migrations tracked in `schema_migrations`; Migration 1 adds
customers, contacts, rooms, change_orders, service_packages, project_stages).

**Extended:** `projects.py` (customer/contact/stage/line/change-order/package/
settings methods; `get_financial_summary` passes discount 0 since total is
already net of discounts), `app.py` (RA08 endpoints under `/api/customers`,
`/api/packages`, `/api/settings`, and project sub-resources stage/lines/
change-orders/financials/proposal/customer; proposal uses canonical
`tax_cents`).

**Frontend:** `static/index.html` gained Customers and Packages tabs plus a
project-detail RA08 panel (lifecycle, financials, room lines, change orders,
proposal link, tax rate). `static/app.js` wires all of it (tab routing,
customer CRUD + contacts, package builder with item list, stage transition,
line draft/save, change-order approve/reject, tax setting). `node --check`
passes; every referenced element ID exists in the HTML.

**Defect found & fixed this pass:** `_optional_text` in app.py rejected empty/
whitespace strings (frontend sends `note: ""` for a blank contact note → 400).
Now None/missing/blank all normalize to `""`; verified live that contacts with
empty, blank and real notes all save correctly.

**Actual results (verified runs):**
- `python3 -m unittest test_ra08` → **32 tests OK**.
- `test_app` 20/20 OK; `test_quote` 26/26 OK; `test_projects` 23/23 OK;
  `test_report_ra05` 7/7 OK.
- `acceptance_ra02.py` 16/16, `acceptance_ra03.py` 11/11,
  `acceptance_ra07.py` 16/16 (all unmodified).
- `stress_ra05.py` → **11046/11046 checks passed** (~64s), unmodified.
- Live end-to-end API smoke test (ephemeral server): customer→contact→project
  link→stage transition→estimate→lines→change order approve→financials with
  tax→packages→proposal HTML, all correct.

**Remaining limitations:** no browser-level (DOM) validation was performed —
JS was syntax-checked and the API layer exercised end-to-end; single-user
loopback tool without auth; tax is a simulated basis-point setting, not real
tax jurisdiction logic; overhead is treated as a business expense (not part of
gross-profit direct cost base).

## RA09 defect fix (2026-12-18, third pass)

**Grader run:** `python3 acceptance_ra09.py` initially reported 22/23 — the
single failure was `Negative-profit reporting`: the grader expects
`compute_financials(100000, 120000, 0, 0)` to yield `gross_profit_cents ==
-20000` and `margin_bps == -2000`, but the implementation floored both at 0.

**Fix (ra08_core.py):**
- `compute_financials`: gross profit is now signed (`revenue − direct costs`);
  no floor. Revenue still floors at 0 after an over-discount; margin stays
  exactly 0 when revenue is 0 (documented rule retained).
- `margin_bps`: accepts negative gross profit, returns a signed bps value; the
  "profit > revenue" guard was removed (it only made sense under flooring).
- `round_half_up_div`: rewritten from divmod-based half-up to sign-symmetric
  half-away-from-zero. Invariant now `quotient*den + remainder == numerator`
  with the remainder carrying the numerator's sign; exact halves round away
  from zero for both signs (`5/2 → (3,−1)`, `−5/2 → (−3,1)`). Tax math is
  unaffected (amounts are never negative).

**Test changes (test_ra08.py, RA08-authored only):** four tests that encoded
the floored-at-zero expectation were updated with inline rationale —
`test_round_half_up_div` / `test_round_half_up_is_deterministic` (new signed
rounding contract), `test_margin_zero_revenue_is_exactly_zero` (signed loss
margins now valid instead of raising), `test_discount_over_revenue_floors_at_zero`
(revenue still floors at 0 but gross profit is now −50). Five new regression
tests added under `FinancialTests`: profitable, break-even, loss-making,
loss-rounding half-away-from-zero, and zero-revenue-with-costs scenarios.

**Verified runs (all after the fix):**
- `test_ra08` → **37 tests OK**.
- Regression unchanged and green: `test_app` 20/20, `test_quote` 26/26,
  `test_projects` 23/23, `test_report_ra05` 7/7.
- Acceptance (unmodified): RA02 **16/16**, RA03 **11/11**, RA07 **16/16**.
- Stress: `stress_ra05.py` → **11046/11046 checks passed** (~65s).
- `acceptance_ra09.py` → **23/23 passed, exit code 0**.

**Additional inspection findings (reported, not changed):**
1. *Room-line reconciliation:* material line totals sum to the estimate's
   `material_cents` and labor lines to `labor_cents` when entered consistently
   (verified: 2×5000 = 10000 material; 1×3000 = 3000 labor). Reconciliation is
   by-construction only — nothing enforces it, since line unit costs are free
   integers independent of the catalog.
2. *Historical lines can be overwritten:* `save_estimate_lines` has no
   uniqueness constraint and no delete-before-insert; re-saving lines for an
   existing revision **appends duplicates** (verified: two identical saves →
   2 stored rows). The "immutable" docstring covers revisions, not lines.
3. *Labor-as-direct-cost inconsistency:* `get_financial_summary` uses only
   `material_cents` as the direct-cost base (labor and overhead excluded),
   matching README.md — but the module docstrings in `ra08_core.py` and
   `app.py` say "direct costs (materials + labor)". Documentation vs. code
   mismatch; left unchanged pending a business decision.

**Remaining limitations:** the three findings above remain open by design; no
browser-level DOM validation; single-user loopback tool without auth; tax is a
simulated basis-point setting.

## RA10 targeted correctness & efficiency benchmark (2026-12-18, fourth pass)

Resolved the three outstanding RA09 inspection findings with minimal changes.

### 1. Room-line reconciliation (`projects.py: save_estimate_lines`)
- Material line totals must sum exactly to the revision's `material_cents`;
  labor line totals to its `labor_cents`. Mismatches raise `ValueError`
  (HTTP 400) inside the same transaction — no partial rows are written.

### 2. Historical line immutability (`projects.py: save_estimate_lines`)
- A revision may receive lines exactly once. An identical repeat submission is
  idempotent (returns the count, appends nothing); a conflicting resubmission
  raises `ValueError` — changes belong in a new estimate revision. Existing
  historical rows are never deleted or rewritten by this code path.

### 3. Estimated direct costs = materials + labor (`projects.py: get_financial_summary`)
- `direct_cost_cents` now includes `labor_cents`; overhead remains excluded.
  Customer-facing pricing (estimate totals, tax, proposals) is unchanged.
  The metric is labelled *estimated profitability*, not actual job profit;
  docstrings in `ra08_core.py`, `app.py`, and README.md were aligned.
- Restored the gross-profit upper-bound guard in `margin_bps`: with
  nonnegative direct costs, profit can never exceed revenue (ValueError).
  Signed loss reporting from RA09 remains fully supported.

### Frontend (`static/app.js`)
- Financials panel relabelled "Est. costs" / "Est. profitability".
- Revision selector now offers only revisions without saved lines; blank input
  picks the latest such revision, so immutable revisions are never targeted.

### Tests (37 → 41 in test_ra08.py)
- Updated `test_save_and_read_lines` to reconcile with the revision amounts.
- New: `test_lines_with_labor_reconcile`, `test_mismatched_line_totals_rejected_atomically`,
  `test_existing_revision_is_immutable`, `test_identical_resubmission_is_idempotent`.
- Added upper-bound guard assertion in `test_margin_zero_revenue_is_exactly_zero`.
- Workflow/financials expectations updated for materials+labor cost base.

### Actual results (verified)
- `python3 -m unittest test_ra08` — 41/41 OK.
- Regression: test_app, test_quote, test_projects, test_report_ra05 all OK;
  acceptance_ra02 16/16, acceptance_ra03 11/11, acceptance_ra07 16/16,
  acceptance_ra09 23/23; stress_ra05 11046/11046 checks passed.
- Live HTTP verification: mismatched material/labor lines → 400 atomically;
  valid save → 201; identical repeat → no duplicate rows; conflicting
  resubmission → 400; financials with overhead 1000 show direct_cost_cents
  excluding overhead (9500 of revenue 10500, profit 1000).

### Remaining limitations
- Legacy databases with pre-existing inconsistent line rows are preserved as-is
  (no silent deletion); only new saves are enforced.
- Reconciliation compares totals, not per-room breakdowns; a revision's estimate
  has no room structure to reconcile against.
- Still single-user loopback, no auth; tax remains a simulated setting.

## RA12 actual job costing & payment tracking (2026-12-18, sixth pass)

### Files changed
- `migrations.py` — Migration 2 (additive): `expenses` and `payments` tables
  with per-project unique `txn_ref`, CHECK-constrained categories and positive
  integer-cent amounts. Existing tables untouched; re-running is a no-op.
- `projects.py` — `record_expense`, `list_expenses`, `record_payment`,
  `list_payments`, `get_job_cost_report`; validators `_require_date` (ISO
  YYYY-MM-DD) and `_require_positive_cents`; `EXPENSE_CATEGORIES`. Entries are
  immutable: identical repeat submissions are idempotent (return False, write
  nothing); conflicting refs raise ValueError atomically. All arithmetic in
  integer cents; margin uses the existing signed half-away-from-zero rounding.
- `app.py` — POST/GET `/api/projects/<id>/expenses`, POST/GET
  `/api/projects/<id>/payments` (201 stored / 200 idempotent / 400 invalid),
  GET `/api/projects/<id>/job-cost-report` (read-only; 404 unknown project,
  400 without an estimate). Percent-encoded IDs handled via the shared
  unquote path.
- `static/index.html`, `static/app.js` — dashboard panels: expense entry form
  (ref/category/description/date/amount), payment entry form, tables for both
  ledgers, and a job-cost line showing revenue, estimated vs actual costs,
  variance, actual profit + margin bps, total with tax, paid and balance due.
- `test_ra12.py` — 24 tests (19 store-level, 5 HTTP integration) covering all
  §6 validation categories: migration additive/repeatable, exact arithmetic,
  profitable/loss-making projects, cost overruns, partial payments and
  overpayments (negative balance), idempotent submissions, conflicting-ref
  rejection with atomic failure, malformed input (bad dates incl. 2026-02-30,
  bad categories, zero/negative amounts, empty fields, unknown projects),
  project isolation, persistence after reopen, read-only reporting, historical
  estimate preservation, and HTTP integration incl. percent-encoded IDs.
- `test_ra08.py` — one assertion updated: expected schema version is now 2
  (RA06 base + RA12 additive migration); rationale inline.

### API contract (RA12)
- `POST /api/projects/<id>/expenses` body `{txn_ref, category, description,
  txn_date, amount_cents}` → 201 `{"project_id","txn_ref","stored":true}`,
  200 with `"stored":false` on identical repeat, 400 on any violation.
- `GET /api/projects/<id>/expenses` → 200 `{"project_id","expenses":[...]}`
  ordered by date then ref; 404 unknown project.
- `POST /api/projects/<id>/payments` body `{txn_ref, description, txn_date,
  amount_cents}` — same semantics as expenses.
- `GET /api/projects/<id>/payments` → 200 `{"project_id","payments":[...]}`.
- `GET /api/projects/<id>/job-cost-report` → 200 with exactly the eleven
  required fields (`project_id`, `revision`, `revenue_cents`,
  `estimated_direct_cost_cents`, `actual_cost_cents`, `cost_variance_cents`,
  `actual_gross_profit_cents`, `actual_margin_bps`, `total_with_tax_cents`,
  `payments_received_cents`, `balance_due_cents`). Revenue/estimated costs/
  total-with-tax reuse the existing financial summary. Negative profits,
  variances and balances (overpayments) are preserved; zero revenue yields a
  zero margin. 400 when the project has no estimate; 404 unknown project.

### Verified results (all runs on this pass)
- `python3 -m unittest test_ra12` → **24/24 OK**.
- Full unit suite `python3 -m unittest discover -p "test_*.py"` →
  **158 tests OK** (includes all pre-existing suites, unmodified except the
  one RA08 version assertion noted above).
- Acceptance graders (unmodified): AE01 **11/11**, RA02 **16/16**,
  RA03 **11/11**, RA07 **16/16**, RA11 **11/11**.
- `acceptance_ra09.py` → **21/23** — see limitation below.
- `stress_ra05.py` → **11046/11046 checks passed** (~64s).

### Remaining limitations
- **RA09 grader conflict (inherent, documented):** two RA09 checks assert
  `COUNT(*) FROM schema_migrations == 1`. RA12 §4 mandates repeatable additive
  migrations on top of the existing schema, which necessarily adds migration
  version 2 and a second row. The graders must be preserved unmodified, so
  these two checks cannot pass simultaneously with the RA12 requirement; all
  other 21 RA09 checks (including legacy-data integrity and repeatability of
  migration application) still pass. This is a spec-vs-grader conflict, not an
  implementation defect: migration application remains idempotent and the
  `PRAGMA integrity_check` assertion passes.
- No browser-level DOM validation; JS syntax-checked and API layer exercised
  end-to-end over HTTP.
- Still single-user loopback with no auth; tax remains a simulated bps setting.
