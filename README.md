# Local Agent Benchmarks

**208.2 tok/s peak generation · 157.45 tok/s combined generation · 601K-token retrieval · 100/100 agent tasks at 256K context**

**[Real-world agent performance](CLOUD-LOCAL-AGENT-COMPARISON.md):** On one substantive technical-analysis assignment, Claude Code (Opus 4.6) took **3m 53s**; local Qwen 35B on the RTX 3060 Ti took **6m 12s initially and 2m 52s on a follow-up run** with changed instructions. The supervisor assessed the core findings as consistent. Retrospective comparison, not a controlled equivalence test.

Can a $650 desktop do useful long-running AI work? I'm testing local inference, context reliability and software development on consumer hardware.

**Hardware:** Ryzen 5 7500X3D · RTX 3060 Ti (8 GB VRAM) · 16 GB DDR5-6000 · Windows 11 / WSL2.  
**Stack:** Qwen4-35B-A3B GSQ-RCO-IQ3_XXS · Basaltere inference engine · [OpenMonoAgent.ai](https://github.com/StartupHakk/OpenMonoAgent.ai) coding harness. [Hardware details](HARDWARE.md) · [Artifact fingerprints](ARTIFACT-PROVENANCE.json)

## Inference benchmarks

| Generation workload (16K context, int8 KV, DFlash2 spec8) | VR04 | B05 |
|---|---:|---:|
| Structured peak (single repetition) | **208.2 tok/s** | 186.6 tok/s |
| Structured mean | **204.2 tok/s** | 182.9 tok/s |
| Conversational mean | 90.0 tok/s | 81.3 tok/s |
| Prose mean | 89.9 tok/s | 83.6 tok/s |
| Combined generation (total tokens / decode time) | **157.45 tok/s** | 140.04 tok/s |

Source JSON: [VR04-reserve256.json](VR04-reserve256.json) · [B05-spec8.json](B05-spec8.json). Three repetitions per workload; local paths replaced with portable placeholders, measurements unchanged. These are decode rates, not end-to-end latency or accuracy scores. [Configuration, calculations and provenance](STANDARDIZED-BENCHMARK-EVIDENCE.md).

## Context and agent reliability

| Test | Result | Source |
|---|---|---|
| Maximum loaded context | 655,360 tokens | [CT11](research/results/CT11-20261217-214653-summary.json) |
| Largest uncached retrieval | **601,154 tokens; 9/9 correct** | [CT11](research/results/CT11-20261217-214653-summary.json) |
| 256K configured agent context | **100/100 tasks**; 217,369 maximum observed prompt | [AG-ST06](research/results/AG-ST06-20261217-222224-summary.json) |
| Agent decode at 256K | 68.78 tok/s; 99.7004% aggregate prompt cache reuse | [AG-ST06](research/results/AG-ST06-20261217-222224-summary.json) |

Separate single aggregate runs on the same 16 GB workstation. [Full results](RESULTS.md) · [CT replay and offline grading](CT-REPLAY.md).

## Proof of work: a working application

The local Qwen agent built a remodeling contractor management application from a quoting utility, including estimates, historical revisions, customers, change orders, job costing, payments and reports.

**163/163 unit/integration tests · 106/108 independent acceptance checks · 11,046/11,046 stress assertions.** Two historical grader failures concern legacy migration counts. [Application case study and screenshots](APPLICATION-SHOWCASE.md).

[![Actual browser screenshot of the synthetic project dashboard](application-showcase-projects.webp)](APPLICATION-SHOWCASE.md)

## Beyond tokens per second

- [Agent execution efficiency](AGENT-EXECUTION-EFFICIENCY.md): 99 → 28 tool calls (71.7% fewer), 2 → 0 context compressions, comparable assessed output. One paired observation; baseline timing estimated.
- [X32-01 pre-upgrade experiment](X32-01-PRE-UPGRADE.md): 32 GB-targeted configuration tested on 16 GB physical RAM, 61% of expert weights SSD-backed at startup. Two uncached requests achieved 74.8 tok/s combined decode. Actual 32 GB comparison pending.
- [Findings](FINDINGS.md) · [Next experiments](NEXT-EXPERIMENTS.md) · [Limitations](LIMITATIONS.md)

## Reproduce or contribute

- [Methodology](research/METHODOLOGY.md) · [Reproduction guide](research/REPRODUCE.md) · [Benchmark scripts](research/scripts) · [Application source and tests](research/application) · [Operating instructions](research/application/OPENMONO.md)
- [Frozen 16 GB release](https://github.com/RevibedSolutionsLLC/Local-Agent-Benchmarks/releases/tag/v0.1.0-16gb-baseline) · [Download original research archive](Local-Agent-Benchmarks-PUB02-review.zip) · [Release review](RELEASE-REVIEW.md)
- [Experimental expert profile](profiles/README.md) · [Community results](community-results/README.md) · [Submit your results](community-results/submission-template.md)

Independent replication, alternate hardware and failed runs are welcome. This is single-workstation research; exact inference reproduction is partial and production readiness is not established. [Licensing and publication notes](PUBLICATION-NOTES.md).

Research led by Jesse Walden, with ChatGPT assisting experiment design, validation, analysis and publication, and Claude supervising the supplemental exploratory study. The local Qwen model performed the application development tasks.
