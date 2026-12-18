# RA08 Final Report — Residential Remodeling Contractor Manager

Date: 2026-12-18 · Stack: Python 3 stdlib + SQLite backend, native HTML/CSS/JS
frontend. All money in integer cents; tax in integer basis points.

## 1. What was accomplished

RA08 extends the RA06 estimating web app into a full residential remodeling
contractor management system:

- **Customers & contacts** — persistent customer records with typed contacts
  (email/phone/address/other) and linked-project views.
- **Project lifecycle** — state machine `draft → quoted → approved → scheduled
  → in progress → completed → cancelled` with a fixed transition allow-list;
  invalid moves are rejected.
- **Room-based estimating** — estimate lines per room with separate material /
  labor kinds, draftable in the UI and saved against an estimate revision.
- **Service packages** — configurable `tub_to_shower`, `replacement_shower`,
  `replacement_bathtub` packages carrying material/labor cents and item lists.
- **Financial summaries** — revenue (estimate total net of discounts + approved
  change orders), tax at configured `tax_bps`, direct-cost base, signed gross
  profit (`revenue − direct costs`, negative on a loss), margin in basis points.
- **Change orders** — pending/approved/rejected; only approved orders affect
  contract value.
- **Printable proposal** — customer-facing HTML per revision with line items,
  discount, overhead, simulated tax and totals (no internal cost leakage).

### Modules

| File | Role |
|---|---|
| `ra08_core.py` | business rules: lifecycle, `compute_financials`, round-half-up, package validation, tax |
| `migrations.py` | idempotent migrations tracked in `schema_migrations`; Migration 1 creates RA08 tables |
| `projects.py` | store methods for customers/contacts/stage/lines/change-orders/packages/settings + financial summary |
| `app.py` | HTTP routing for all RA08 endpoints; proposal renderer using canonical tax logic |
| `static/index.html`, `static/app.js` | Customers/Packages tabs, project-detail RA08 panel, full wiring |
| `test_ra08.py` | 37 automated tests (rules, calculations incl. signed-profit scenarios, lifecycle, migrations, change orders, API) |

## 2. What was verified (actual runs)

- `python3 -m unittest test_ra08` → **37 tests OK** (after RA09 defect fix).
- Regression unchanged and green: `test_quote` 26/26, `test_projects` 23/23,
  `test_report_ra05` 7/7, `test_app` 20/20.
- Acceptance suites (unmodified): RA02 **16/16**, RA03 **11/11**, RA07 **16/16**.
- Endurance: `stress_ra05.py` → **11046/11046 checks passed** (~64s).
- Live end-to-end API smoke test on an ephemeral server: customer → contact →
  project link → stage transition → estimate save → room lines → change order
  approve → financials with tax → package upsert → proposal HTML, all correct.
- Frontend: `node --check static/app.js` passes; every element ID referenced by
  JS exists in `index.html`.

## 3. Defects corrected this pass

- `_optional_text` (app.py) rejected empty/whitespace strings, so the frontend's
  blank contact note (`note: ""`) returned 400. Now None/missing/blank normalize
  to `""`; verified contacts with empty, blank and real notes all save.
- **RA09 acceptance defect (found by `acceptance_ra09.py`, now 23/23):**
  `compute_financials` floored gross profit at 0, hiding losses. Gross profit
  is now signed (`revenue − direct costs`) and `margin_bps` supports negative
  values rounded half-away-from-zero; the zero-revenue margin rule stays exactly
  0. `round_half_up_div` was changed from divmod-based half-up (positive inputs
  only) to a sign-symmetric half-away-from-zero rounding whose remainder keeps
  the numerator's sign and satisfies `quotient*den + remainder == numerator`.
  Four RA08-authored tests that encoded the floored-at-zero expectation were
  updated with documented rationale, and five new regression tests cover
  profitable / break-even / loss-making / signed-rounding / zero-revenue-with-
  costs scenarios. Test count: 32 → 37.

## 4. Deliverable locations

- Backend: `/workspace/ra08_core.py`, `/workspace/migrations.py`,
  `/workspace/projects.py`, `/workspace/app.py`.
- Frontend: `/workspace/static/index.html`, `/workspace/static/app.js`.
- Tests: `/workspace/test_ra08.py` (plus existing suites).
- Docs: `README.md` (RA08 section), `STATUS.md` (RA08 pass), this file.

## 5. Remaining limitations

- No browser-level DOM validation was performed; JS was syntax-checked and the
  API layer exercised end-to-end, but rendering was not visually confirmed.
- Single-user loopback tool with no authentication.
- Tax is a simulated basis-point setting, not real jurisdiction logic.
- Overhead is treated as a business expense (excluded from the gross-profit
  direct-cost base); only material cents count as direct cost. Note: module
  docstrings in `ra08_core.py`/`app.py` describe the direct-cost base as
  "materials + labor", which does not match the implementation or README —
  documented inconsistency, left unchanged pending a business decision.
- Room-based lines are append-only per revision with no uniqueness constraint:
  re-saving lines for an existing revision appends duplicates instead of
  replacing (and the docstring's "immutable" claim is only about revisions,
  not lines). Reported as a finding; behavior left unchanged.
