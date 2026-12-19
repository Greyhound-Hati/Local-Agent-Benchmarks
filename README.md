# Local Agent Benchmarks

**At a glance — RTX 3060 Ti (8 GB VRAM) + 16 GB RAM:** **208.2 tokens/s peak structured generation** · **157.45 tokens/s pooled standardized decode** ([recovered VR04 evidence](STANDARDIZED-BENCHMARK-EVIDENCE.md); 16K configured context) · **601,154 uncached input tokens, 9/9 correct** · **100/100 agent tasks at 256K context**.

**Pre-upgrade experiment:** [X32-01 — 32 GB-targeted configuration on 16 GB RAM](X32-01-PRE-UPGRADE.md). With 61% of expert weights SSD-backed at startup, two uncached requests processed 71,023 input tokens at **2,961.0 prefill tok/s** and **74.8 decode tok/s** combined. The 12K retrieval was independently verified 3/3; the 59K test recorded 9/9 (original prompt unavailable). Full expert residency was not achieved; actual 32 GB comparison is pending.

**New — agent execution efficiency:** [Beyond tokens per second](AGENT-EXECUTION-EFFICIENCY.md). In a preliminary paired observation, modified task instructions reduced reported tool calls from **99 to 28 (71.7% fewer)** and context compressions from **2 to 0**. Completion took 4m 41s versus an estimated 18–22m; both outputs received comparable qualitative assessments. Single run per condition, not an independently graded or controlled timing benchmark.

**Join the research:** [Share your benchmark results](community-results/README.md) · [Submission template](community-results/submission-template.md) · [Experimental expert profiles](profiles/README.md). Independent replications, alternate hardware and failed runs are welcome.

Open research — 16 GB baseline, December 2026.

A collaborative experiment led by Jesse Walden, using a local AI agent to study long-context retrieval, sustained tool use, session recovery, and independently graded software development on consumer hardware. ChatGPT assisted with experiment design, validation, analysis, and publication preparation. Application development tasks were performed by the local Qwen model using [OpenMonoAgent.ai](https://github.com/StartupHakk/OpenMonoAgent.ai) as the coding harness and Basaltere as the inference engine.

## Performance highlights — 8 GB VRAM / 16 GB RAM

| Primary benchmark | Observed result |
|---|---:|
| Peak structured generation (VR04, rep 2 of 3) | **208.2 tokens/s**; 204.2 tok/s three-run mean |
| Pooled standardized decode (VR04, all 9 runs) | **157.45 tokens/s**; 28,255 generated tokens / 179.4523 decode seconds |
| Maximum loaded context ceiling (CT11) | **655,360 tokens** |
| Largest validated uncached retrieval (CT11) | **601,154 input tokens; 9/9 correct** |
| Maximum observed prompt in successful agent run (AG-ST06) | **217,369 tokens** |
| Reliable agent endurance (AG-ST06) | **100/100 passed at 262,144 configured context** |
| Uncached prefill (CT03) | **3,085.4 tokens/s**; 90,269 input tokens, 9/9 correct |
| Uncached prefill at 601K (CT11) | 2,683.0 tokens/s; decode 49.8 tokens/s |

The first two speed figures are now traceable to [recovered original benchmark timing records](STANDARDIZED-BENCHMARK-EVIDENCE.md). VR04 used 16K configured context, int8 KV and DFlash2 spec8; each of its three workload types ran three repetitions. The peak is a single repetition; the pooled rate is total generated tokens divided by total decode time, not end-to-end speed. Context retrieval and agent endurance are separate single aggregate runs; output quality of the speed workloads was not independently graded. A configured context ceiling is not a validated input length. The successful 256K agent run reached an observed maximum prompt of 217,369 tokens, not 262,144 simultaneously used tokens.

### Supporting throughput measurements

| Benchmark | Observed result |
|---|---:|
| Highest workload-average decode in the longer-context supporting summaries (KV64 reserve 256) | 110.21 tokens/s; three ungraded reasoning responses |
| Graded retrieval (KV64 reserve 512, 12K) | 105.83 tokens/s; 3/3 passed |
| Sustained mixed-workload decode (ST02) | 97.44 tokens/s; 113 validated passes, 37 ungraded |
| Agent endurance at 128K (AG-ST04) | 79.74 tokens/s; 99/99 passed, context headroom stop |
| Agent endurance at 256K (AG-ST06) | 68.78 tokens/s; 100/100 passed |

Hardware: RTX 3060 Ti (8 GB VRAM), 16 GB DDR5-6000. These are separate workloads, not simultaneous results. Decode measures generated tokens, not cached prompt tokens or total wall-clock throughput. AG-ST06 reused 99.7004% of aggregate prompt tokens. The 110.21 figure refers to the previously archived longer-context supporting summaries, not the separate standardized 16K workloads, an instantaneous peak, or a claim of reasoning accuracy.

Sources: [CT11](research/results/CT11-20261217-214653-summary.json), [AG-ST06](research/results/AG-ST06-20261217-222224-summary.json), [KV64 reserve 256](research/results/KV64-nvfp4-256-20261217-183927-summary.json), [KV64 reserve 512](research/results/KV64-nvfp4-512-20261217-183439-summary.json), [full results](RESULTS.md).

## Proof of work: a working application

[**Application case study — remodeling contractor management**](APPLICATION-SHOWCASE.md)

From a CSV quoting utility to a runnable local web application with historical estimates, customer management, change orders, job costing, payments and portfolio reporting. See the actual workstation screenshot, milestone-by-milestone development, independent grader results, and a reproduced before/after frontend defect repair.

[![Actual browser screenshot of the synthetic project dashboard](application-showcase-projects.webp)](APPLICATION-SHOWCASE.md)

## What we learned

- [Key findings — 16 GB baseline](FINDINGS.md): retrieval versus agent reliability, cache reuse, persistent guidance, reasoning efficiency, and independently verified delivery.
- [Next experiments](NEXT-EXPERIMENTS.md): controlled 16 GB/32 GB comparisons, cache reuse, power measurements, recovery, and guidance ablations.

## Browse the research source

- [Complete research tree](research/)
- [Methodology](research/METHODOLOGY.md)
- [Reproduction guide](research/REPRODUCE.md)
- [New CT replay and offline grading companion](CT-REPLAY.md)
- [Benchmark runners](research/scripts/)
- [Application and tests](research/application/)
- [Operating instructions](research/application/OPENMONO.md)
- [Publication and licensing notes](PUBLICATION-NOTES.md)

## Frozen 16 GB baseline

[Download PUB02 (ZIP)](Local-Agent-Benchmarks-PUB02-review.zip) — the complete 182-file research package, including source code, benchmark inputs and outputs, grader scripts, reproducibility instructions, operating instructions, and SHA256 manifest.

[Versioned baseline prerelease](https://github.com/RevibedSolutionsLLC/Local-Agent-Benchmarks/releases/tag/v0.1.0-16gb-baseline) — original snapshot preserved; the main branch adds documentation and the CT replay companion.

ZIP SHA256: `16acc26fe171e7941debad1bf081142d5e3dde4177aced5714e49ae45246403f`

## Read the research

- [Hardware and software](HARDWARE.md)
- [Exact workstation artifact fingerprints](ARTIFACT-PROVENANCE.json)
- [Results](RESULTS.md)
- [Limitations](LIMITATIONS.md)
- [Independent publication review](RELEASE-REVIEW.md)

| Selected result | Observed |
|---|---|
| Long-context retrieval, uncached | 601,154 prompt tokens, 9/9 fields |
| Sustained agent tasks | 100/100, 340 API calls, 240 tool calls |
| Independent application acceptance | 106/108, including two known legacy migration-count failures |
| Unit/integration tests | 163/163 |
| Application stress assertions | 11,046/11,046 |

The tests exercise separate workloads; these figures are not simultaneous. Results are from a single workstation. No world-record or production-readiness claim is made.

## Release status

This research repository preserves the reviewed archive and its complete browsable source tree. The original research code and documentation are licensed under [MIT](LICENSE), limited to material the researcher has rights to license. See [publication and licensing notes](PUBLICATION-NOTES.md) for upstream attribution and scope. The researcher supplied SHA-256 fingerprints for the engine executable, model pack and trained profile after the benchmark runs. The [v1 expert profile](profiles/README.md) is now released separately on main with an exact verified SHA-256 match to the original fingerprint; engine executable and model weights remain excluded. The frozen archive and baseline tag remain unchanged. Exact inference reproduction is partial: source/build provenance and original harness gaps remain documented. Full browser validation and future 32 GB, controlled cache-reuse and power comparisons remain outstanding.

