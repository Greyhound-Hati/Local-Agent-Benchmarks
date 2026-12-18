# AE01 FINAL — Portfolio Financial Reporting Module

## What was accomplished

Added a read-only portfolio financial reporting module and exposed it via HTTP,
without touching any existing endpoints or records.

### New file: `portfolio.py`
- `build_portfolio_report(store, stage=None)` builds the report from a
  `ProjectStore`. For each project it uses the **latest estimate revision**
  and the **existing RA08 financial calculation** (`get_financial_summary`,
  which includes approved change orders in revenue, keeps signed losses, and
  applies the configured `tax_bps` with half-away-from-zero rounding).
- Per-project rows (sorted deterministically by `project_id`) contain:
  `project_id`, `name`, `stage`, `revision`, `revenue_cents`,
  `direct_cost_cents`, `gross_profit_cents`, `margin_bps`, `tax_cents`,
  `total_with_tax_cents`.
- Aggregate totals sum the monetary values; **aggregate margin is recomputed
  from total gross profit / total revenue** using the existing signed
  rounding rules (`ra08_core.margin_bps`) — it is not an average of
  individual margins. Margin is exactly 0 when total revenue is 0.
- Projects without any saved estimate are listed in a separate `skipped`
  list; the `totals` dict carries `projects_reported` / `projects_skipped`
  counts alongside the monetary aggregates.
- Optional `stage` filter: projects in other stages are excluded from both
  rows and skipped; unknown stages raise `ValueError`.
- The module performs only reads — no inserts, updates or deletes.

### Modified: `app.py` (additive only)
- New route `GET /api/portfolio-financials[?stage=STAGE]` returning the
  report dict with HTTP 200; unknown stages return HTTP 400 via the existing
  ValueError → 400 handling. Docstring API list updated.

### New tests: `test_portfolio.py` (17 tests)
- Library level: empty database; profitable project row + totals; signed
  loss-making project (discount-driven, negative margin rounded
  half-away-from-zero); deterministic sort by project_id; aggregate margin
  recomputed from totals (2500 bps, explicitly not the average of individual
  margins); tax totals at 825 bps; approved change orders included while
  pending/rejected are excluded; stage filtering (match, no-match, and
  filtered-out projects absent from skipped); unknown stage rejected;
  projects without estimates skipped; latest revision used with historical
  revisions not leaking in; read-only guarantee (store state identical
  before/after).
- HTTP level: endpoint reports rows/skips correctly; `?stage=draft` filter
  works and `?stage=banana` returns 400; a change order approved through the
  API flows into the portfolio revenue.
- Regression: `test_response_shape_counts_inside_totals` pins the exact
  response shape — top-level keys are exactly `projects`/`totals`/`skipped`,
  and both counts live inside `totals` (see incident below).

## AE01 acceptance incident and correction (verified)

- **Initial result:** the independent grader `acceptance_ae01.py` scored
  **8/11 passed** on first run. The three failures were all
  `KeyError: 'projects_reported'` / `KeyError: 'projects_skipped'` raised by
  the "Weighted portfolio margin and tax totals", "Approved project
  filtering" and "Draft project filtering" checks.
- **Root cause:** implementation-side, not a grader bug. The original task
  spec was ambiguous about where the reported/skipped counts belong; the
  implementation placed them at the top level of the report dict, while the
  grader reads them from `report["totals"]`. The grader's placement is a
  legitimate reading of the spec and its expected monetary values matched the
  implementation exactly, so the smallest compatible correction was applied.
- **Correction:** moved `projects_reported` and `projects_skipped` into the
  `totals` dict in `portfolio.py`; no financial calculation, rounding rule,
  database access or other endpoint was changed. Ten existing test assertions
  were updated to read the counts from `report["totals"]`, and one regression
  test (`test_response_shape_counts_inside_totals`) was added to pin the shape.
- **Final result:** `acceptance_ae01.py` **11/11 passed (exit code 0)**;
  full unit suite **134 tests OK** (re-run and re-verified on 2026-12-18).

## Actual results (verified)

| Suite | Result |
|---|---|
| `python3 -m unittest test_portfolio` | **17/17 OK** |
| Full unit suite (`test_app`, `test_projects`, `test_quote`, `test_ra08`, `test_report_ra05`, `test_portfolio`) | **134/134 OK** |
| `acceptance_ae01.py` (initial run) | 8/11 passed — counts placed outside `totals` |
| `acceptance_ae01.py` (after correction) | **11/11 passed, exit code 0** |
| `acceptance_ra02.py` | 16/16 passed |
| `acceptance_ra03.py` | 11/11 passed |
| `acceptance_ra07.py` | 16/16 passed |
| `acceptance_ra09.py` | 23/23 passed |
| `acceptance_ra11.py` | 11/11 passed |
| `stress_ra05.py` | 11046/11046 checks passed (63.3 s) |

All pre-existing acceptance scripts and OPENMONO.md are preserved unchanged;
no dependencies were installed and no agent configuration was altered.

## Notes / limitations

- "Profitable" projects under the RA10 cost base (direct costs = materials +
  direct labor, both inside the estimate total) reach positive gross profit
  only via approved change orders or discounts below cost coverage; the loss
  test uses a discount so revenue falls below direct costs. This mirrors the
  existing `get_financial_summary` semantics exactly — no new math was invented.
- Aggregate margin is defined as 0 bps when total revenue is 0 (existing rule).
- The report is still loopback-only and unauthenticated, consistent with the
  rest of the app.

## Files changed

- `portfolio.py` (new)
- `test_portfolio.py` (new)
- `app.py` (additive route + docstring)
- `AE01-FINAL.md` (this document)