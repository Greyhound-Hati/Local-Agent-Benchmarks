# Results

Every figure below is quoted from the supplied summary JSON files in `results/`
and `application/RA05-RESULTS.json`. Nothing was re-measured.

## Short-context agent cycles (64K configured context)

| Test | Outcome | Source |
|---|---|---|
| ST01 | Failed: 3 errors, stopped after "Three consecutive failures" | `ST01-20261217-162840-summary.json` |
| ST02 | 150 completed; 113 validated pass, 37 ungraded, 0 errors; weighted decode 97.44 tps; draft acceptance 79.74%; elapsed 2916.9 s; last saved stop reason "Running" (not a final stop reason) | `ST02-20261217-163126-summary.json` |

## Controlled sweeps at 64K context ("12k" workload, 3 runs each)

| Config | Weighted decode tps | Mean prefill tps | Min free RAM (MiB) | Acceptance % |
|---|---|---|---|---|
| VR reserve 256 | 103.93 | 1933.2 | 3056 | 90.37 |
| VR reserve 512 | 88.04 | 1818.7 | 3197 | 81.40 |
| VR reserve 768 | 86.47 | 1701.9 | 3131 | 87.95 |
| VR reserve 1024 | 85.85 | 1687.4 | 3130 | 88.74 |
| KV k8v4, reserve 512 | 91.39 | 1690.5 | 3419 | 81.89 |
| KV nvfp4, reserve 256 | 104.77 | 1947.0 | 3568 | 85.02 |
| KV nvfp4, reserve 512 | 105.83 | 1910.1 | 3423 | 91.87 |
| PF chunk 1024 | 96.18 | 1460.7 | 3187 | 86.67 |
| PF chunk 4096 | 90.36 | 2039.2 | 4066 | 85.90 |
| PF chunk 8192 | 89.76 | 2188.7 | 3319 | 87.16 |
| PF chunk 16384 | 87.22 | 2266.6 | 5365 | 84.91 |
| CP prefill CPU 0% | 88.21 | 2165.8 | 3661 | 84.51 |
| CP prefill CPU 30% | 84.44 | 2121.7 | 4446 | 85.22 |

The "reasoning" workload cells in these sweeps were recorded as **ungraded** (runs
executed, no pass/fail assigned); their throughput figures are present in the source
summaries but are not treated here as quality results.

## Extended-context ladder (NVFP4 KV, spec 8)

| Test | Configured context | Uncached input tokens | Correct / requested fields | Prefill t/s | Decode t/s | Elapsed s | Source |
|---|---:|---:|---:|---:|---:|---:|---|
| CT03 | 131,072 | 90,269 | 9/9 | 3,085.4 | 75.8 | 34.332 | `CT03-20261217-211338-summary.json` |
| CT04 | 131,072 | 121,645 | 9/9 | 3,019.1 | 74.6 | 43.808 | `CT04-20261217-211546-summary.json` |
| CT05 | 262,144 | 181,148 | 9/9 | 2,952.1 | 64.5 | 67.35 | `CT05-20261217-211953-summary.json` |
| CT06 | 262,144 | 240,744 | 9/9 | 2,965.7 | 66.3 | 86.907 | `CT06-20261217-212321-summary.json` |
| CT07 | 524,288 | 350,517 | 9/9 | 2,915.4 | 48.2 | 125.999 | `CT07-20261217-213137-summary.json` |
| CT10 | 524,288 | 500,942 | 9/9 | 2,790.2 | 55.2 | 186.801 | `CT10-20261217-213756-summary.json` |
| CT11 | 655,360 | 601,154 | 9/9 | 2,683.0 | 49.8 | 231.703 | `CT11-20261217-214653-summary.json` |

All input tokens in these runs were uncached. The nine fields are synthetic reference retrieval, arithmetic and latest-revision checks; one successful run per length is not a general context-quality guarantee.

## Agent-endurance sessions

| Test | Configured context | Completed / passed | Notes |
|---|---|---|---|
| AG-ST03 | 655360 | 2 / 0 | Initial document 601154 tokens; both tasks failed; max prompt 601675 |
| AG-ST04 | 131072 | 99 / 99 | Stopped by "Context headroom limit reached"; 19 recovery passes |
| AG-ST05 | 524288 | 5 / 3 | 2 failures; initial document 350517 tokens |
| AG-ST06 | 262144 | 100 / 100 | Stopped by task limit; 20 recovery passes |

AG-ST06 details: 181,148 initial document tokens; 217,369 maximum prompt tokens;
340 API calls; 240 tool calls; 20 recovery passes; 99.7004% aggregate cache reuse;
68.78 weighted decode tokens/s; 534.55 seconds elapsed; minimum free RAM 2,496 MiB.
Source: `AG-ST06-20261217-222224-summary.json`. The cumulative 67,847,302 prompt tokens
are not a simultaneous context window.

## Application benchmark (synthetic)

- RA13: new independent acceptance **20/20**, full unit suite **158/158**, reported stress-test assertions **11046/11046**, protected files **8/8**; historical RA09 acceptance was
  **21/23** (limitation: legacy migration-count assertions). Source:
  `results/RA13-summary.json`.
- RA05 regression results are in `application/RA05-RESULTS.json` (baseline suites all
  OK, Python 3.12.3).

## RA14 frontend repair and independent publication review

The supplied RA14 report records 163/163 unit tests, 5/5 targeted frontend
tests, and 11,046/11,046 stress assertions. The later publication review reran
and confirmed those counts. The original RA13 frontend failed two of the five
RA14 tests; the corrected frontend passed all five. All seven independent
acceptance suites together produced 106/108 passes, retaining the two known
legacy RA09 migration-count failures. This is an application validation
result, not a new inference measurement.

The four supplied CT03/05/07/11 documents and raw responses were also scored
independently in the publication review: 36/36 answer fields correct. Their
historical response token counts match the summaries; no new GPU run occurred.

## Claims deliberately NOT made

No world-record, comparative-superiority, universal-context-accuracy, production-readiness,
or energy-efficiency claims are made anywhere in this repository.
