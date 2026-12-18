# Key findings — 16 GB baseline

**Recorded December 17–18, 2026 | Single consumer workstation | Basaltere + Qwen + OpenMono**

The practical research question is not how quickly a local model can generate text, but whether it can perform reliable, sustained, verifiable work within a constrained hardware budget. This document separates observations from interpretations and next experiments. It does not introduce new measurements.

## 1. Retrieval capacity is not reliable agent capacity

| Workload | Configured context | Observed outcome |
|---|---:|---|
| CT11, uncached retrieval | 655,360 | 601,154 prompt tokens; 9/9 fields; 2,683 prefill and 49.8 decode tokens/s |
| AG-ST03, long-context agent | 655,360 | 0/2 completed tasks passed; memory-floor stop |
| AG-ST05, agent | 524,288 | 3/5 completed tasks passed; memory-floor stop |
| AG-ST04, agent | 131,072 | 99/99 passed; context-headroom stop |
| AG-ST06, agent | 262,144 | 100/100 passed; task-limit stop |

At the larger contexts, legitimate but incorrect project identifiers were selected as tool arguments. Memory-floor stops and incorrect outputs are distinct failure modes. Earlier startup attempts at 720,896, 786,432 and 1,048,576 configured context also encountered insufficient available system RAM (historical console observations, not independently replayed). These are workstation-specific observations—not universal model limits.

**Interpretation:** The 262,144-token configuration was the most useful demonstrated 16 GB agent baseline, not the maximum configured or successfully queried context. Workload, available memory and context composition differ between the runs; further matched repetitions are required to establish a reliability ceiling.

Sources: [extended-context results](research/RESULTS.md), [CT11](research/results/CT11-20261217-214653-summary.json), [AG-ST03](research/results/AG-ST03-20261217-220144-summary.json), [AG-ST04](research/results/AG-ST04-20261217-220947-summary.json), [AG-ST05](research/results/AG-ST05-20261217-221729-summary.json), [AG-ST06](research/results/AG-ST06-20261217-222224-summary.json).

## 2. Cache reuse must be reported separately from cold processing

CT11 was entirely uncached. Its 601,154-token prompt took 224.06 s to process. AG-ST06 accumulated 67,847,302 prompt tokens across 340 calls, of which 99.7004% were reported cached; its weighted decode rate was 68.78 tokens/s. Neither figure implies millions of tokens simultaneously in context.

**Interpretation:** Cache reuse is materially important to repeated-context agent work. The runs differ in workload, prompt size and reuse; their speeds cannot establish a controlled cache-performance curve. Report cold prefill, cache-reused prompt, decode, end-to-end time and correctness separately. The proposed 0–100% cache matrix has not yet been run.

## 3. Workflow guidance and external state are promising

The agent consumed [OPENMONO.md](research/application/OPENMONO.md), a persistent project operating guide addressing scope, evidence, validation, permission boundaries, documentation and resource discipline. Explicit [requirements](research/application/REQUIREMENTS.md), status notes and checkpoints supplied durable task state. A historical multiline terminal-input problem caused the final instruction to arrive late; persistent requirements reduced reliance on that input behavior.

RA13 records 20/20 new independent checks on the first grading run, 8/8 protected files preserved, 137 API calls, 154 tool calls, and 20 min 26 s of development for that pass. The case study records the subsequent frontend repair. A historical session was recovered after accidentally closing the CLI: 42 messages loaded, but usage statistics did not immediately return. This was an observed recovery, not a systematic recovery test.

**Interpretation:** Guidance, explicit task files and independent grading appear valuable. Persistent files are not proof of unlimited memory or absence of drift. A controlled guidance ablation and recovery protocol are still needed to establish effect sizes.

Sources: [RA13 checkpoint](research/results/RA13-summary.json), [application case study](APPLICATION-SHOWCASE.md).

## 4. More output headroom is not automatically better

The RA08 session encountered truncated tool arguments, retries reaching a 1,024-token cap and a per-turn safety limit. The work was resumed and validated. The historical AE01 comparison scored 8/11 on the baseline first attempt and 6/11 in the alternate output-budget run, with response-envelope errors rather than failed arithmetic. Both were corrected to 11/11.

**Interpretation:** Measure task quality, tool-call completion, corrective work and actual time to validated delivery—not only generation speed or configured output cap. The comparison was not replicated, and effective retry limits and other conditions may have differed. It does not prove that a particular output limit is optimal.

## 5. A working application is stronger evidence than throughput alone

The local model implemented a multi-module contractor-management prototype: CSV quoting, historical estimates, SQLite persistence, HTTP and browser interface, lifecycle and change orders, job-cost ledgers and portfolio reporting. Independent review reran the software tests:

| Evidence | Result |
|---|---:|
| Unit and integration tests | 163/163 |
| Independent acceptance checks | 106/108 |
| Application stress assertions | 11,046/11,046 |
| RA14 pre-repair frontend regression | 3/5 |
| RA14 repaired frontend regression | 5/5 |

Two RA09 failures are retained because the historical grader expects one migration while a later version adds a second. They were not relabeled or silently changed. The separate RA13 migration tests passed. The operator used the application in a real browser and identified a loading defect; its correction was reproduced with the original and repaired JavaScript against a live API using a Node DOM harness.

**Interpretation:** A meaningful, supervised software-engineering workflow was demonstrated within the hardware constraints. This is not production readiness, full browser coverage, general autonomous reliability, or evidence of a new benchmark record.

Sources: [case study](APPLICATION-SHOWCASE.md), [independent review](research/RELEASE-REVIEW.md), [reproduction guide](research/REPRODUCE.md).

## Current research boundary

The 16 GB baseline documents what was observed on one machine, including unsuccessful runs and known gaps. Engine/model identification and missing original inference runners still limit exact inference reproduction. No comparative-superiority, wall-power, production-readiness or causal guidance-efficiency conclusion is established.

Next: [research roadmap](NEXT-EXPERIMENTS.md).
