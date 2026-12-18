# Application case study: from CSV quoting to contractor management

**Proof of work on an 8 GB GPU and 16 GB of system RAM**

This experiment was designed to answer a question that raw tokens per second cannot: can a locally hosted model sustain useful software engineering work, preserve earlier functionality, respond to independently graded requirements, and repair real defects?

The result is a runnable, local remodeling contractor management application, developed incrementally by Qwen through OpenMono. Jesse Walden supplied the use case, operated the workstation, and exercised the application; ChatGPT assisted with requirements, independent grading, experiment design and publication review. The local agent implemented the software. This was a supervised research collaboration, not a claim of autonomous production deployment.

![Original workstation browser screenshot showing synthetic projects and estimate counts](application-showcase-projects.webp)

*Actual workstation screenshot, December 18, 2026, before the RA14 frontend repair. The interface uses synthetic demonstration projects. This is evidence of browser execution, not a substitute for comprehensive browser testing.*

## What was built

- Inventory and material quoting from CSV, with quantities, shortages and integer-cent calculations.
- SQLite-backed projects, immutable estimate revisions, historical CSV export and database migrations.
- A local HTTP API and browser dashboard for projects, customers, service packages, inventory and reports.
- Project lifecycle, room-based estimate lines, change orders, simulated tax, customer proposals and signed profitability.
- Portfolio reporting, actual expense and payment ledgers, idempotent transaction references, estimated versus actual costs, and outstanding balances.

The application uses Python's standard library, SQLite and native HTML/CSS/JavaScript. It runs locally on loopback. The [application source](research/application/), [application README](research/application/README.md), [requirements](research/application/REQUIREMENTS.md), tests and synthetic fixtures are included—not merely screenshots or a description.

## Development progression

| Milestone | Delivered or learned | Evidence |
|---|---|---|
| RA02 | CSV quoting and validation; 14/16 initial acceptance, then 16/16 after malformed-row correction | [Grader](research/application/acceptance_ra02.py) |
| RA03 | Project persistence and historical revisions; 11/11 first-pass acceptance | [Grader](research/application/acceptance_ra03.py) |
| RA05–06 | Endurance tests and local HTTP/browser dashboard | [RA05](research/application/RA05-FINAL.md), [RA06](research/application/RA06-FINAL.md) |
| RA07 | URL-encoded project identifiers and Unicode export repair; 15/16 then 16/16 | [Grader](research/application/acceptance_ra07.py) |
| RA08–11 | Expanded business workflows, signed loss reporting, reconciliation and immutability. RA09 initially 22/23, corrected to 23/23; RA11 11/11 first pass | [RA08](research/application/RA08-FINAL.md), [RA10](research/application/RA10-FINAL.md), [RA11 grader](research/application/acceptance_ra11.py) |
| AE01 | Portfolio reporting; baseline 8/11 initial, then 11/11 after response-schema correction | [Report](research/application/AE01-FINAL.md), [grader](research/application/acceptance_ae01.py) |
| RA12-R / RA13 | Persistent requirements, expense/payment ledgers and actual job costing; independent RA13 acceptance 20/20 on first run | [RA12](research/application/RA12-FINAL.md), [RA13 checkpoint](research/results/RA13-summary.json), [grader](research/application/acceptance_ra13.py) |
| RA14 | A real browser-reported loading defect isolated and repaired with two frontend call-site changes | [RA14 report](research/application/RA14-FINAL.md), [before/after evidence](research/case-studies/RA14/) |

Historical first-run scores describe the observed development sessions; the final review independently reran the supplied software tests, not the historical inference sessions.

## Quality and reproducibility

The final PUB02 review independently reran the application tests on temporary synthetic databases:

| Validation | Observed result |
|---|---:|
| Unit and integration tests | **163/163** |
| Independent acceptance checks across seven graders | **106/108** |
| Application stress assertions | **11,046/11,046** |
| RA14 regression suite with original frontend | **3/5** |
| RA14 regression suite with corrected frontend | **5/5** |

The two outstanding RA09 checks are historical migration-count assertions: the original grader expects exactly one migration while RA12 legitimately adds another. They are retained as failures rather than edited away. RA13's migration and historical-preservation checks pass. The RA12/RA13 checkpoint also records eight of eight protected files preserved. Agent-authored unit tests and separately authored acceptance graders are distinct kinds of evidence.

See the [independent review](research/RELEASE-REVIEW.md), [reproduction instructions](research/REPRODUCE.md) and [full results](research/RESULTS.md). These counts represent different suites and must not be treated as a single accuracy rate.

## The workflow mattered

The workstation used an RTX 3060 Ti (8 GB VRAM), 16 GB system RAM and the local Basaltere engine. The stable agent baseline was a configured 262,144-token context, NVFP4 KV cache, speculative decoding setting 8 and prefill chunk 8192. A separately measured synthetic endurance run (AG-ST06) completed 100/100 tasks over 340 API calls and 240 tool calls, reaching 217,369 prompt tokens. That is not a software-development accuracy score.

Rather than continually increase context or generation limits, the experiment used a persistent [OPENMONO.md](research/application/OPENMONO.md) covering evidence, scope, tool use, validation, context management and handoffs. We later moved long assignments into a persistent requirements file because multiline terminal input had sometimes queued the final instruction after work had already started.

The successful RA12-R development pass recorded:

| Measurement | RA13 checkpoint |
|---|---:|
| Development time | **20 min 26 sec** |
| API calls | 137 |
| Tool calls | 154 |
| Cumulative prompt tokens processed | 4,600,188 |
| Generated tokens | 30,141 |
| New independent acceptance | 20/20, zero correction passes |
| Protected files | 8/8 |

Source: [RA13 checkpoint](research/results/RA13-summary.json). Cumulative prompt tokens include repeated context and are not unique tokens or a context-window size; development time includes the surrounding agent workflow. This is one observed development pass, not the time to build the entire application.

Persistent guidance and file-based requirements appeared helpful in this workflow. We did not conduct a replicated controlled ablation that isolates their effects. In a separate AE01 comparison, a changed output-budget configuration did not improve the first-pass grader result (6/11 versus the baseline's 8/11); this is not evidence of a universal optimal setting.

## A real defect, not a perfect demo

During manual browser use, refreshing returned the operator to the main page. Reopening a project revealed `revs.revisions is not iterable`, and some detail sections appeared empty. Independent HTTP queries showed the two test payments still existed and the job-cost report still calculated a $66.79 balance. The data had not been lost.

The local agent found that two JavaScript call sites requested an endpoint returning one estimate but attempted to iterate a revision list. It corrected both to request the project-detail endpoint. The [RA14 report](research/application/RA14-FINAL.md) documents the repair; the frozen pre-repair JavaScript fails two regression checks while the corrected version passes all five. The real frontend was exercised against a live API using a Node DOM harness. The operator subsequently reported that the repaired interface looked good. Full browser-level testing, including navigation-state restoration on refresh, remains outstanding.

## Run the prototype

From the extracted or checked-out `research/application` directory:

```sh
python3 app.py
```

Open **http://127.0.0.1:8642**. Use only synthetic data for evaluation. To run the tests with Python and Node installed, follow the [reproduction guide](research/REPRODUCE.md). In particular, test fixtures should not be used as real business databases.

## What this demonstrates—and what it does not

The project is concrete evidence that the tested local system can deliver and incrementally maintain a useful, multi-module application under externally specified requirements, with documented mistakes, regression tests and independent verification. It is not an assertion that every local model performs similarly, that the system has no drift, or that the application is production-ready. It is a single-user, unauthenticated loopback prototype with simulated tax, synthetic data and incomplete browser validation. Inference reproduction remains partial; no power-efficiency or record-setting claim is made.

The original research archive and its manifest remain unchanged. This case study is an explanatory companion to that evidence.
