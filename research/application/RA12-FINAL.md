# RA12 — Actual Job Costing and Payment Tracking — Final Report

Date: 2026-12-18 · Stack: Python 3 standard library only (no dependencies added).

## 1. What was accomplished

Extended the existing contractor management application with actual job
costing and payment tracking per project, plus an estimated-versus-actual
job-cost report exposed over HTTP and on the dashboard.

### Files changed

| File | Change |
|---|---|
| `migrations.py` | Added migration version 2 (additive): `expenses` and `payments` tables with per-project unique `txn_ref`, CHECK-constrained categories (`materials/labor/subcontractors/other`) and positive integer-cent amounts, plus project indexes. Existing tables are never modified or dropped; re-running migrations is a no-op. |
| `projects.py` | Added `record_expense`, `list_expenses`, `record_payment`, `list_payments`, `get_job_cost_report`; validators `_require_date` (ISO `YYYY-MM-DD`) and `_require_positive_cents`; constant `EXPENSE_CATEGORIES`. Ledger entries are immutable: an identical repeat submission is idempotent (returns `False`, writes nothing); a conflicting submission raises `ValueError` atomically. All monetary arithmetic is integer cents; margin uses the existing signed half-away-from-zero rounding (`round_half_up_div`). |
| `app.py` | Added POST/GET `/api/projects/<id>/expenses`, POST/GET `/api/projects/<id>/payments`, and GET `/api/projects/<id>/job-cost-report`, following existing HTTP conventions (percent-encoded IDs via the shared unquote path, JSON errors with 400/404). |
| `static/index.html` | Dashboard panels: expense entry form (ref, category, description, date, amount), payment entry form, ledger tables for both, and a job-cost summary line. |
| `static/app.js` | `loadExpenses`, `loadPayments`, `loadJobCostReport` and submit handlers with client-side validation; ledgers and the report refresh after each recording. |
| `test_ra12.py` | New 24-test suite (19 store-level, 5 HTTP integration) — see §3. |
| `test_ra08.py` | One assertion updated: expected schema version is now 2 (RA06 base + RA12 additive migration), with inline rationale. No behavior changed. |
| `README.md`, `STATUS.md` | RA12 documentation and verification record appended. |

`REQUIREMENTS.md`, `OPENMONO.md` and all acceptance graders are preserved
unchanged.

## 2. API contracts

### POST `/api/projects/<id>/expenses`
Body: `{txn_ref, category, description, txn_date, amount_cents}`
- 201 `{"project_id", "txn_ref", "stored": true}` — new entry stored.
- 200 `{"project_id", "txn_ref", "stored": false}` — identical repeat (idempotent).
- 400 — malformed input: unknown project, invalid date, unsupported category,
  nonpositive/non-integer amount, empty ref/description, or conflicting
  `txn_ref` with different content (rejected atomically; nothing written).

### GET `/api/projects/<id>/expenses`
200 `{"project_id", "expenses": [{txn_ref, category, description, txn_date, amount_cents}, ...]}`
ordered by date then ref. 404 for unknown project.

### POST `/api/projects/<id>/payments` / GET `/api/projects/<id>/payments`
Same semantics as expenses; payment body is `{txn_ref, description, txn_date,
amount_cents}` (deposits, progress and final payments all supported).

### GET `/api/projects/<id>/job-cost-report` (read-only)
200 with exactly these fields:

```
project_id, revision, revenue_cents, estimated_direct_cost_cents,
actual_cost_cents, cost_variance_cents, actual_gross_profit_cents,
actual_margin_bps, total_with_tax_cents, payments_received_cents,
balance_due_cents
```

Rules (per REQUIREMENTS.md §3):
- Revenue, estimated direct costs and total-with-tax reuse the existing
  financial summary (direct cost = materials + labor; overhead excluded).
- `actual_cost_cents` = sum of recorded expenses; `payments_received_cents`
  = sum of recorded payments.
- `cost_variance_cents` = estimated − actual; `actual_gross_profit_cents` =
  revenue − actual; `balance_due_cents` = total-with-tax − payments received.
- Negative profits, negative variances and negative balances (overpayments)
  are preserved; zero revenue yields a zero margin.
- 400 when the project has no estimate; 404 for unknown project. Reporting
  never mutates ledgers or estimates.

## 3. Validation performed (all verified runs, this pass)

`test_ra12.py` covers every §6 category with synthetic data only: migration
from the existing schema, repeatable migrations, exact arithmetic, profitable
and loss-making projects, actual costs exceeding estimates, partial payments
and overpayments, idempotent submissions, conflicting-transaction rejection,
malformed input with atomic failure (including invalid calendar dates like
2026-02-30), project isolation, persistence after database reopening,
read-only reporting, preservation of historical estimates, and HTTP
integration (including percent-encoded project IDs).

| Suite | Result |
|---|---|
| `python3 -m unittest test_ra12` | **24/24 OK** |
| `python3 -m unittest discover -p "test_*.py"` (full unit suite) | **158 tests OK** |
| `acceptance_ae01.py` | 11/11 passed |
| `acceptance_ra02.py` | 16/16 passed |
| `acceptance_ra03.py` | 11/11 passed |
| `acceptance_ra07.py` | 16/16 passed |
| `acceptance_ra11.py` | 11/11 passed |
| `acceptance_ra09.py` | **21/23** — see limitation below |
| `stress_ra05.py` | 11046/11046 checks passed (~64 s) |

## 4. Remaining limitations

1. **RA09 grader conflict (inherent, not an implementation defect).** Two RA09
   acceptance checks hard-assert `COUNT(*) FROM schema_migrations == 1`. That
   grader predates RA12; REQUIREMENTS.md §4 mandates repeatable additive
   migrations on top of the existing schema, which necessarily adds migration
   version 2 and a second tracking row. Since graders must be preserved
   unmodified, these two checks cannot pass simultaneously with the RA12
   requirement. Migration application remains idempotent (repeated requests
   apply nothing) and the `PRAGMA integrity_check` assertion passes; all other
   21 RA09 checks — including legacy RA06 data integrity through the upgrade —
   pass.
2. No browser-level DOM validation was performed; JS was syntax-checked and
   the API layer exercised end-to-end over HTTP.
3. Still single-user loopback with no authentication; tax remains a simulated
   basis-point setting, not real tax jurisdiction logic.