# Local Agent Benchmarks

**Join the research:** [Share your benchmark results](community-results/README.md) · [Submission template](community-results/submission-template.md) · [Experimental expert profiles](profiles/README.md). Independent replications, alternate hardware and failed runs are welcome.

Open research — 16 GB baseline, December 2026.

A collaborative experiment led by Jesse Walden, using a local AI agent to study long-context retrieval, sustained tool use, session recovery, and independently graded software development on consumer hardware. ChatGPT assisted with experiment design, validation, analysis, and publication preparation. Application development tasks were performed by the local Qwen model using [OpenMonoAgent.ai](https://github.com/StartupHakk/OpenMonoAgent.ai) as the coding harness and Basaltere as the inference engine.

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

