# RA06 FINAL — Local Web Application for Residential Remodeling Estimating

Date: 2026-12-18 · Status: **COMPLETE, all suites verified passing**

## 1. What was built

`app.py` extends the existing stdlib-only system (`quote.py`, `projects.py`,
`report_ra05.py`) into a fully functional local web application:

- **HTTP JSON API** (Python `http.server` / `ThreadingHTTPServer`, stdlib only)
- **HTML/CSS/JavaScript frontend** in `static/` using native browser APIs only
  (`fetch`, DOM, no frameworks, no external assets)
- **SQLite persistence** through the existing `ProjectStore` — unchanged schema

### Architecture

```
Browser (static/index.html + app.js + style.css)
        │ fetch JSON / CSV
        ▼
app.py  AppHandler (http.server, ThreadingHTTPServer)
        │ validates payloads → builds in-memory CSV text
        ▼
projects.ProjectStore (SQLite, per-request connection under a lock)
        │ passes CSV file paths to existing logic
        ▼
quote.build_quote / ProjectStore.save_estimate / report_ra05.build_report
```

Key design decisions:

- **Existing calculation logic untouched.** Estimates are computed by the
  original `build_quote` path; `app.py` only converts JSON payloads to strict
  CSV text written to temp files, then delegates to `ProjectStore`.
- **Integer-cent arithmetic preserved end-to-end.** Validation rejects bools,
  floats and negatives (`_cents`, `_text`, `_parse_catalog`, `_parse_items`);
  no float arithmetic anywhere. Totals follow
  `total = materials + labor + overhead − discount`.
- **Historical revision immutability** comes from the existing snapshot design:
  each saved revision stores the full quote JSON plus cent columns; later
  catalog changes never alter stored revisions (verified by test).
- **Atomic failure behavior**: payloads are fully validated and quotes built
  before any write (existing `save_estimate` transaction); a rejected request
  creates no partial revision (verified: 9 malformed bodies → 400, zero
  revisions created).
- **Safe text rendering**: the frontend renders every user-entered string via
  `textContent` or an escaping helper; dynamic values are never inlined into
  HTML. CSV export uses the existing `csv.writer` (proper quoting).
- **Loopback-only binding**: server defaults to `127.0.0.1`; `main()` refuses
  any non-loopback host. Static file serving is confined to `static/` via
  realpath prefix check (path traversal → 403/404, tested).
- **Error handling & loading feedback**: API returns `{"error": ...}` with 400/
  404/500; the frontend shows an error banner and a loading indicator around
  every async operation.

### Additive change to existing code

`projects.py` gained one method, `list_revisions(project_id)` (revision
summaries, newest first, ValueError on unknown project). No existing behavior,
signature or test was altered; `acceptance_ra02.py`, `acceptance_ra03.py` and
all pre-existing test files are unmodified.

## 2. Functionality delivered

- Project creation and listing (with estimate counts)
- Material catalog browsing (from the configured catalog CSV)
- Estimate creation: per-SKU requested quantities (repeated SKUs combined),
  labor, overhead, discount — all in integer cents
- Inventory shortage reporting (`shortage`, `all_available` per item/quote)
- Accurate monetary totals with the existing formula
- Historical estimate revisions: sequential per project, immutable snapshots,
  view any revision, latest by default
- Portfolio reporting (RA05 report over latest estimates, skipped projects
  listed separately)
- CSV export download per revision (item-level detail)

## 3. Test results (actual, verified runs — not predictions)

| Suite | Result |
|---|---|
| `python3 -m unittest test_quote` | **26/26 OK** |
| `python3 -m unittest test_projects` | **23/23 OK** |
| `python3 -m unittest test_report_ra05` | **7/7 OK** |
| `python3 -m unittest test_app` (new) | **18/18 OK** (temp DBs, ephemeral ports) |
| `python3 acceptance_ra02.py` (unmodified) | **16/16 passed**, exit 0 |
| `python3 acceptance_ra03.py` (unmodified) | **11/11 passed**, exit 0 |
| `python3 stress_ra05.py` (endurance, unmodified) | **11046/11046 checks passed** in 62.7 s, exit 0 |

New integration tests (`test_app.py`) cover: health; catalog listing; project
create/list/duplicate rejection; estimate save with exact totals
(25490 + 25000 + 4000 − 500) and shortage math; combined repeated SKUs; nine
malformed payload variants rejected atomically (no partial revisions);
malformed JSON body; unknown project/endpoint handling; revision immutability
across a catalog price change (rev 1 stays at 1500 while rev 2 becomes 9900);
report endpoint totals; CSV export contents and unknown-revision errors;
static asset serving; escaping-helper presence in served JS; path traversal
blocked.

**Live smoke test (verified):** ran `python3 app.py --port 8642` with a temp
DB; via HTTP confirmed health, project creation, revision save
(materials 24240, labor 25000, overhead 4000 → total 53240; PAINT-WHT shortage
2), revision view, CSV export rows, report totals, and static serving (200).
Demo DB removed afterward.

## 4. Limitations

- **No browser-level validation was performed.** The frontend is verified by
  code inspection, served-asset tests and the API contract it consumes; no
  real browser session was used in this sandbox.
- Single-user local tool: no authentication (acceptable because binding is
  loopback-only).
- Catalog browsing reads the configured CSV file; catalog edits made in the
  estimate editor are per-estimate snapshots, not persistent inventory changes.
- Per-request SQLite connections serialized by a lock — ample for a single
  contractor's local use, not designed for concurrent multi-user load.

## 5. How to launch

```bash
cd /workspace
python3 app.py                       # defaults: 127.0.0.1:8642, projects.db,
                                     # sample_catalog.csv
# optional: --host 127.0.0.1 --port 8642 --db myprojects.db --catalog other.csv
```

Then open **http://127.0.0.1:8642** in a browser. Stop with Ctrl+C. The app is
not exposed externally; non-loopback hosts are refused at startup.

Run the full verification set:

```bash
python3 -m unittest test_quote test_projects test_report_ra05 test_app
python3 acceptance_ra02.py && python3 acceptance_ra03.py
python3 stress_ra05.py
```
---

## Addendum: RA07 defect fix (2026-12-18)

**Verified defect:** `acceptance_ra07.py` initially scored **15/16**. The check
"Project identifier containing spaces" failed because project-ID path segments
were used raw (still percent-encoded): a request for `/api/projects/Bath%20101`
looked up the literal string `Bath%20101` instead of `Bath 101` → 404.

**Correction (smallest maintainable change, `app.py` only):**
- `urllib.parse.unquote` applied to project-ID segments in both GET and POST
  routes, making IDs with spaces/Unicode consistent across retrieval, estimate
  creation, revision history and CSV export.
- Fixed a related defect exposed by new tests: CSV export filenames are
  latin-1-encoded by `http.server`, so non-latin-1 project IDs caused a 500;
  an ASCII fallback filename (`project-export-rN.csv`) is now used.
- No changes to calculation logic, storage schema, frontend or existing tests.

**Regression coverage (test_app.py, +2 tests):** space-containing ID round trip
(create → percent-encoded retrieval → estimate save → revision view → CSV
export → listing) and Unicode ID round trip including the export fallback.

**Actual test results after correction (verified runs):**
- `test_app` → **20/20 OK**; `test_quote` 26/26; `test_projects` 23/23;
  `test_report_ra05` 7/7 — all OK.
- `acceptance_ra02.py` → **16/16** (exit 0, unmodified).
- `acceptance_ra03.py` → **11/11** (exit 0, unmodified).
- `acceptance_ra07.py` → **16/16 passed** (exit 0, unmodified; was 15/16).

**Remaining limitations:** no browser-level validation performed (frontend
verified by inspection and API-contract tests only); loopback-only single-user
tool without authentication; catalog edits in the estimate editor are
per-estimate snapshots, not persistent inventory changes; per-request SQLite
connections serialized by a lock (fine for local single-user use).
