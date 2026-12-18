# RA14 FINAL — Browser Integration Defect Repair

Date: 2026-12-18
State: **COMPLETE** — verified root cause corrected, regression coverage added,
full validation suite run. No browser was used; see limitations.

## Verified root cause

`static/app.js` consumed `GET /api/projects/<id>/estimates` as if it returned a
revision list (`revs.revisions`). The backend contract is:

- `GET /api/projects/<id>/estimates` → a **single estimate object** (the latest,
  or the one named by `?revision=`). It never carries a `revisions` key.
- `GET /api/projects/<id>` → `{project, revisions}` — the revision history.

The frontend's `refreshLineRevisionOptions` and the room-line save fallback did
`const revs = await api(".../estimates")` then iterated `revs.revisions`, which
is `undefined` → **"revs.revisions is not iterable"** thrown inside
`loadRa08Panel`, aborting project open before expenses, payments, change orders
and the job-cost report were loaded. The data was intact server-side (matching
the reported independent HTTP observations).

## Correction (smallest change, frontend only)

Two call sites in `static/app.js` now fetch the revision list from the project
detail endpoint instead of the estimates endpoint:

1. `refreshLineRevisionOptions` — `api(`/api/projects/${id}`)` then iterates
   `revs.revisions`.
2. The `#line-save` fallback branch (blank revision) — same endpoint, same
   iteration; RA10 rules unchanged (latest revision without saved lines is the
   target; revisions with saved lines are never offered or overwritten).

Other consumers of `/estimates` were inspected and are correct as-is: the
POST-save handler (creates a revision), `showEstimate` (`?revision=` for one
estimate), and CSV export. No backend, schema, financial-calculation or API
contract changes were made.

## Tests added

`test_frontend_ra14.py` — 5 regression tests, stdlib + node only:

- Backend contract assertions: the estimates endpoint never returns a
  `revisions` key (with and without `?revision=`); the project detail endpoint
  always does, including an empty list for projects without estimates.
- Node DOM-harness execution of the **real** `static/app.js` against a live
  server instance: reopening a project populates expenses, payments, change
  orders and the job-cost report; the room-line fallback save lands on revision
  2 (the open revision) leaving revision 1 untouched (immutability); a project
  without estimates loads cleanly with the API error surfaced via the banner.

## Verified results (actual counts, this pass)

- `node --check static/app.js` → syntax OK.
- `python3 -m unittest test_frontend_ra14 -v` → **5/5 OK**.
- Full unit suite `python3 -m unittest discover -p "test_*.py"` →
  **163 tests OK** (158 pre-existing + 5 new; pre-existing suites unmodified).
- Acceptance graders (all preserved unmodified):
  - AE01 **11/11**, RA02 **16/16**, RA03 **11/11**, RA07 **16/16**,
    RA11 **11/11**, RA13 **20/20**.
  - RA09 **21/23** — the two known historical migration-count failures
    (`COUNT(*) FROM schema_migrations == 1` vs. RA12's additive migration);
    not hidden, grader unmodified.
- `stress_ra05.py` → **11046/11046 checks passed** (~64s).

## Files changed

- `static/app.js` — two endpoint call-site fixes (frontend only).
- `test_frontend_ra14.py` — new regression suite.
- `RA14-FINAL.md`, `STATUS.md` — documentation.

`RA14-REQUIREMENTS.md`, all acceptance scripts, `OPENMONO.md` and other
requirements documents are unchanged.

## Limitations

- **No browser-level validation.** Validation ran the real frontend script in a
  Node DOM stub against a live HTTP server; Chrome behavior (the original
  report) was not directly observed.
- Single-user loopback app with no auth; synthetic data only; no dependencies
  installed.