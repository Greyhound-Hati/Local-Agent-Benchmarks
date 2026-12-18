# Local Agent Benchmarks

Independent research into practical local AI agents on affordable consumer hardware.
This repository distinguishes inference throughput from functional long-context
accuracy, sustained tool use, session recovery and independently graded software.

**Release candidate — not approved for publication.** 16 GB research snapshot, with the RA14 application repair and original endurance input fixtures.
Measurements are from one workstation, not a general performance guarantee.

## Selected results

| Benchmark | Observed result |
|---|---|
| CT11, uncached synthetic document | 601,154 input tokens; 9/9 requested fields correct; 2,683 prefill tokens/s; 49.8 decode tokens/s |
| AG-ST06, sustained synthetic tasks | 100/100 passed; 340 API calls; max prompt 217,369 tokens; 68.78 weighted decode tokens/s; 99.70% aggregate prompt-cache reuse |
| RA12-R / RA13, application development | 20/20 independent acceptance checks on the first pass; 158 unit tests; 11,046 reported stress-check assertions |

These are separate experiments, not simultaneous performance figures. See
[Results](RESULTS.md) for the source summary files, failed experiments and boundaries
of each measurement. The application is a local-only research prototype.

## Contents

- [Hardware](HARDWARE.md), [Methodology](METHODOLOGY.md), [Results](RESULTS.md),
  [Limitations](LIMITATIONS.md), [Reproduction guide](REPRODUCE.md).
- `scripts/`: AG-ST03–06 runners, adapted for local paths.
- `config-templates/`: historical configuration templates and totals.
- `results/`: 28 original numerical summary files.
- `application/`: RA13 synthetic contractor-management prototype plus the supplied RA14 frontend repair and tests.
- `case-studies/RA14/`: original frontend and repair comparison.
- `extended-context-16gb/`: four original synthetic document/request/response/summary sets used by AG-ST03–06.
- `provenance/`: supplied OpenMono source revision and engine executable metadata.
- `independent-grading/`: original independent graders and synthetic legacy fixture.
- `application/OPENMONO.md`: operating instructions used by the coding agent.
- [Roadmap](ROADMAP.md), [Release review](RELEASE-REVIEW.md).

## Upstream projects

- [Basaltere](https://github.com/ArminWylin/Basaltere) — inference engine.
- [OpenMonoAgent](https://github.com/StartupHakk/OpenMonoAgent.ai) — coding harness.

Engine binaries, model weights and the trained expert profile are not included.
The OpenMono source revision is supplied; exact engine/model version provenance and redistribution rights for excluded assets remain open.
No license has yet been selected for this research package.
