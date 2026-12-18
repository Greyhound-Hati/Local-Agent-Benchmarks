# Reproduction Guide

## Application: runnable with the Python standard library

Use Python 3.12.x (original application environment), Node.js 18+ for the RA14 frontend harness, and run commands from the repository root. Without Node the five RA14 tests are skipped. The application is a synthetic, local-only prototype.

Windows PowerShell:

```powershell
Set-Location application
node --check static/app.js
python -m unittest discover -p "test_*.py"
python acceptance_ra13.py
python acceptance_ae01.py
python acceptance_ra02.py
python acceptance_ra03.py
python acceptance_ra07.py
python acceptance_ra09.py
python acceptance_ra11.py
python stress_ra05.py
```

The RA13 legacy SQLite fixture is now colocated with the unchanged grader; its
original counterpart is also retained in `independent-grading/`. Every RA13 check
copies the fixture to temporary storage. The RA09 grader predates the second
migration: expect 21/23 and the two known migration-count assertions, not a clean
23/23. Inspect actual counts; an exit code alone is insufficient.

For a browser demo, use a disposable database and bind only to loopback:

```powershell
if (Test-Path demo.db) { throw "Demo database already exists" }
Copy-Item ra13_legacy_fixture.db demo.db
python app.py --host 127.0.0.1 --port 8642 --db demo.db --catalog ra13_catalog.csv
```

Open http://127.0.0.1:8642. Do not use real customer data. This candidate includes the supplied RA14 frontend fix. The original pre-repair script is retained in `case-studies/RA14/before-app.js`. Full real-browser validation remains outstanding.

## Inference: partially reproducible, prerequisites missing

Required (not bundled): Windows, Python, the Basaltere engine and compatible
Qwen4-35B-A3B quantized model. OpenMonoAgent is needed for the coding-harness
experiments, not for the direct AG-ST API scripts.

The configuration templates replace workstation-specific paths with placeholders:
`<MODEL_PATH>` is the directory containing the named model file, and
`<PROFILE_PATH>` is the directory containing the trained expert-profile file.
Replace them with paths appropriate to your local installation. Some templates
reference the profile; its file is not yet released. Removing the profile
constitutes a different experiment and must be reported as such. The totals JSONs
are historical result metadata, not serving configurations. The highest context
templates include unsuccessful startup experiments; their presence does not imply
they can load. Keep the server on the local loopback interface.

The supplied AG-ST scripts use Windows GlobalMemoryStatusEx and a local
OpenAI-compatible server at 127.0.0.1:8080 with model alias qwen4. Start the engine
with the appropriate template and confirm its actual context capacity and model
status. The original runners do not send an API-key header, so an authenticated
server needs a documented compatible local client configuration; do not expose
an unauthenticated inference endpoint on a network.

| Runner | Required CT fixture directory pattern under benchmark root | Configured context | Expected records |
|---|---|---:|---:|
| AG-ST03 | extended-context-16gb/CT11-* | 655360 | 9600 |
| AG-ST04 | extended-context-16gb/CT03-* | 131072 | 1450 |
| AG-ST05 | extended-context-16gb/CT07-* | 524288 | 5600 |
| AG-ST06 | extended-context-16gb/CT05-* | 262144 | 2900 |

All four exact synthetic fixture sets are now included, each with `request.json`, `response.json`, `document.txt`, and `summary.json`. Their summary content, document record counts, and response prompt-token counts match the archived results. Do not substitute newly generated data and claim an identical reproduction.

For example, after resolving the missing prerequisites and loading the 256K server:

```powershell
$env:BENCHMARK_ROOT = (Get-Location).Path
python scripts/AG-ST06.py --minutes 60 --tasks 100
```

The runner selects the most recently modified matching fixture and writes a new
timestamped result directory. Preserve originals and record configuration and
actual starting memory. A run completing with a memory-floor stop is a result,
not necessarily a software error.

The ST/VR/KV/PF/CP/CT benchmark runner sources are absent. Results from these runs
are historical measurements backed by summaries, not a complete reproduction kit.
