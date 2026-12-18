# Local Agent Benchmarks

Private research staging — 16 GB baseline, December 2026.

A collaborative experiment led by Jesse Walden, using a local AI agent to study long-context retrieval, sustained tool use, session recovery, and independently graded software development on consumer hardware. ChatGPT assisted with experiment design, validation, analysis and publication preparation; OpenMono with the local Qwen model performed the application development tasks.

## Reviewed release candidate

[Download PUB02 (ZIP)](Local-Agent-Benchmarks-PUB02-review.zip) — the complete 182-file research package, including source code, benchmark inputs and outputs, grader scripts, reproducibility instructions, operating instructions, and SHA256 manifest.

ZIP SHA256: `16acc26fe171e7941debad1bf081142d5e3dde4177aced5714e49ae45246403f`

## Read the research

- [Hardware and software](HARDWARE.md)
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

This private staging repository holds the reviewed archive intact, with selected documents surfaced for review. The full file tree and additional methodology are available inside the archive. Before public release, confirm licensing, expand the source tree for convenient browsing, and record available engine/model identifiers. The trained profile, third-party binaries and model weights remain excluded. Exact inference reproduction is partial. Full browser validation and future 32 GB, controlled cache-reuse and power comparisons remain outstanding.

The existing business website repository is separate.
