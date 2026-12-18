# RA14 - Browser Integration Defect Repair

## Observed behavior

The application loads successfully in Chrome. Project creation, portfolio reports and customer payment submission work.

After refreshing the browser and reopening Project A, the frontend displays:

revs.revisions is not iterable

The expense ledger, payment ledger, change orders and job-cost report are not populated.

Independent HTTP requests confirm that the database still contains both payment records, totaling 10100 cents, with an outstanding balance of 6679 cents.

## Investigation targets

Inspect the actual estimate-list endpoint response and frontend consumers.

In static/app.js, refreshLineRevisionOptions and the room-line save logic access revs.revisions.

Determine whether this expectation matches the existing backend contract.

## Required correction

Fix the verified frontend response-contract mismatch with the smallest appropriate change.

Inspect other consumers of the same endpoint for the identical defect.

Ensure reopening a project loads all applicable detail sections, including existing expenses, payments, change orders and job-cost reports.

Preserve room-line reconciliation, historical revision immutability and restrictions on saving lines to revisions that already have saved lines.

Handle projects both with and without existing estimates.

Do not change the financial calculations, database schema or established API response contracts unless evidence demonstrates that a change is necessary.

Do not implement unrelated features or redesign the interface.

## Validation

Create targeted frontend regression coverage for the corrected behavior using existing available tools.

Run JavaScript syntax validation, the full Python unit suite, all independent acceptance graders including acceptance_ra13.py, and stress_ra05.py.

Preserve all independent acceptance scripts, OPENMONO.md and existing requirements documents unchanged.

Report actual pass and fail counts, not just exit codes. The two historical RA09 migration-count failures are known and must not be hidden by modifying that grader.

Document the verified root cause, correction, tests and limitations in RA14-FINAL.md.

Do not claim browser-level validation unless a browser was actually used.

Do not install dependencies or alter agent configuration. Use synthetic data only.

Stop when the focused correction is validated.
