# RA10 Final Report — Targeted Correctness & Efficiency Benchmark

Date: 2026-12-18 · Stack: Python 3 stdlib + SQLite backend, native HTML/CSS/JS
frontend. All money in integer cents; tax in integer basis points.

## 1. Implementation changes (three verified RA09 defects resolved)

### Defect 1 — Room-line reconciliation not enforced (`projects.py`)
`save_estimate_lines` now loads the target revision's `material_cents` and
`labor_cents`, sums the prepared material and labor line totals, and rejects
the submission with a `ValueError` (HTTP 400) when either sum does not match
exactly. Validation happens before any write, inside the existing single
transaction, so mismatched submissions are atomic — no partial rows persist.

### Defect 2 — Historical lines could be duplicated/rewritten (`projects.py`)
A revision may receive estimate lines exactly once:
- First valid submission stores the lines (unchanged behavior).
- An identical repeat submission is idempotent — it returns the line count and
  appends nothing.
- A conflicting resubmission raises `ValueError`; changes belong in a new
  estimate revision.
Existing historical rows are never deleted or rewritten by this path, so legacy
data (including any pre-existing inconsistent rows) is preserved untouched.

### Defect 3 — Direct-cost definition and metric labelling (`projects.py`, docs)
- `get_financial_summary` now defines estimated direct costs as **materials +
  direct installation labor**; overhead remains a business expense, excluded
  from the cost base. Customer-facing pricing (estimate totals, tax, proposals)
  is unchanged.
- The metric is labelled **estimated profitability**, not actual job profit:
  `ra08_core.py` and `app.py` docstrings, README.md, and the UI financials
  panel ("Est. costs" / "Est. profitability") were aligned with the rule.
- Restored the gross-profit upper-bound guard in `margin_bps`: with nonnegative
  direct costs, gross profit can never exceed revenue (raises `ValueError`).
  Signed loss reporting from RA09 is fully preserved — negative profits and
  negative margins remain supported; zero-revenue margin stays exactly 0.

### Frontend (`static/app.js`)
- Financials panel relabelled to "Est. costs" / "Est. profitability".
- The line-save revision selector now lists only revisions that have no saved
  lines yet; a blank field picks the latest such revision, so immutable
  revisions are never targeted by the UI.

## 2. Regression tests added (test_ra08.py: 37 → 41)

| Test | Covers |
|---|---|
| `test_lines_with_labor_reconcile` | labor lines reconcile against revision `labor_cents` |
| `test_mismatched_line_totals_rejected_atomically` | material and labor mismatches rejected, no rows written |
| `test_existing_revision_is_immutable` | conflicting resubmission rejected, original data preserved |
| `test_identical_resubmission_is_idempotent` | identical repeat appends nothing |

Also updated: `test_save_and_read_lines` (reconciling fixture), the margin test
(upper-bound guard assertion), and workflow/financials expectations for the
materials+labor cost base.

## 3. Actual results (verified runs)

- `python3 -m unittest test_ra08` — **41/41 OK**.
- Regression suites unchanged and green: `test_app`, `test_quote`,
  `test_projects`, `test_report_ra05` all OK; `acceptance_ra02` 16/16,
  `acceptance_ra03` 11/11, `acceptance_ra07` 16/16, `acceptance_ra09` **23/23**;
  `stress_ra05` 11046/11046 checks passed.
- Live HTTP verification against a running server: mismatched material lines →
  400 with reconciliation message; mismatched labor → 400; valid save → 201;
  identical repeat → no duplicate rows (still 2); conflicting resubmission →
  400 immutability message; financials with overhead 1000 → `direct_cost_cents`
  9500 (materials 6500 + labor 3000, overhead excluded), revenue 10500, profit
  1000.
- `node --check static/app.js` — syntax OK.

Preserved untouched: `OPENMONO.md`, all independent acceptance scripts
(`acceptance_ra02/03/07/09.py`), and the legacy RA06 migration fixture inside
`acceptance_ra09.py`.

## 4. Deliverable locations

- Backend: `/workspace/projects.py` (reconciliation + immutability + cost base),
  `/workspace/ra08_core.py` (upper-bound guard, docstring).
- Frontend: `/workspace/static/app.js` (labels, revision selector).
- Tests: `/workspace/test_ra08.py`.
- Docs: `README.md`, `STATUS.md` (RA10 section), this file.

## 5. Remaining limitations

- Legacy databases with pre-existing inconsistent line rows are preserved as-is;
  only new saves are enforced (no silent deletion, per requirements).
- Reconciliation compares revision-level totals, not per-room breakdowns — the
  estimate itself has no room structure to reconcile against.
- Still a single-user loopback tool without authentication; tax remains a
  simulated basis-point setting.