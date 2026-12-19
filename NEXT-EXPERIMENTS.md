# Research roadmap — after the frozen 16 GB baseline

These are proposed experiments, not completed results. Preserve the original PUB02 research tree, archive, hashes and grader outputs. Add new runs in separately identified directories.

## Stage 1 — make comparison repeatable

- Record exact model and engine identifiers/hashes, OpenMono revision, config and quantization, expert profile provenance, GPU, RAM capacity and speed, storage and OS.
- Retain scripts, prompts, expected outputs, raw responses, timing/usage telemetry, stop reasons and failure logs. Publish only material whose redistribution rights have been verified and remove private data/credentials.
- Supply missing context and inference harness scripts where available; document any runs that cannot be exactly recreated.
- Keep grader versions and synthetic fixtures identical across arms; independently record pre-correction and final acceptance results.

## Stage 1.5 — untested production configuration (priority)

The two published benchmark configs (VR04 and B05) both ran at 16,384 context. The production agent runs at 262,144 context. Neither benchmark tested the best-performing feature set at the production context size.

| Config | Reserve | Trained profile | Adaptive swapping | Context | Conv tok/s | Struct tok/s |
|--------|---------|----------------|-------------------|---------|-----------|-------------|
| VR04 | 256 MiB | Yes | Yes (96 swaps, 0.85 decay) | 16K | 90.0 | 204.2 |
| B05 | 1024 MiB | No | No | 16K | 81.3 | 182.9 |
| Production | Unknown | Unknown | Unknown | 262K | Not measured | Not measured |

**The gap:** VR04 outperforms B05 by 10–12% across all test types at 16K. The production config (`ct256-nvfp4-spec8.json`) already includes VR04's best features (trained profile + adaptive swapping) but has never been benchmarked for raw tok/s. The actual production settings differ from both benchmark configs:

| Setting | VR04 (benchmark) | B05 (benchmark) | Production |
|---------|-----------------|-----------------|------------|
| Context | 16,384 | 16,384 | **262,144** |
| KV type | int8 | int8 | **nvfp4** |
| Reserve | 256 MiB | 1024 MiB | **512 MiB** |
| Prefill | 2,048 | 2,048 | **8,192** |
| Profile | trained | none | **trained** |
| Adaptive | 96 swaps / 0.85 decay | none | **96 swaps / 0.85 decay** |

nvfp4 KV is smaller than int8, so at 262K the KV cache may leave more room for expert cache than expected. The reserve difference (512 vs 256 vs 1024) also shifts the balance. No benchmark exists for any of these combinations.

**Proposed tests (priority order):**

1. **Baseline the production config.** Run `basalt-bench` against `ct256-nvfp4-spec8.json` with 3 repetitions. This gives the first-ever raw tok/s measurement at 262K with the actual settings the agent uses. Compare against VR04 (90 tok/s conv) and B05 (81 tok/s conv) at 16K.

2. **Reserve sweep at 262K.** Same config, vary `vram-reserve-mib`: 256, 384, 512, 768. The benchmarks showed 256 → 1024 costs 675 expert slots. At 262K the KV cache is larger, so the reserve-vs-expert tradeoff may hit differently.

3. **KV type comparison at 262K.** Same config, swap `nvfp4` for `int8`. nvfp4 saves VRAM but may have different accuracy characteristics at long context.

**Why this is high priority:** Agent output quality is validated at production level (zero fabrication, full synthesis, 15 tool calls on Task 8). The prompting methodology is solved. The only remaining lever is inference throughput — and there is no measurement of it at the production context size. Any speed gain applies to every future agent task at no additional cost.

**Success criteria:** (1) Establish the production tok/s baseline. (2) Determine whether reserve or KV type changes improve throughput at 262K without engine errors or OOM. (3) If a faster config is found, validate it with one agent task (Task 5 R2 repeat) to confirm quality is preserved.

## Stage 2 — hardware and cache effects

| Experiment | Proposed design | Primary measures |
|---|---|---|
| 16 GB vs. 32 GB | Match model, profile, tasks, configured context and sampling; repeat cold and warm trials on each configuration | Pass rate, time to validated completion, memory floors, decode/prefill, disk and PCIe activity |
| Context ceiling | Separate retrieval and tool-use ladders; repeat near 262K, 512K, 640K and higher only when safe | Correct retrieval, valid tool arguments, completed/pass counts, stop reason, available RAM |
| Cache reuse | Target 0%, 20%, 40%, 60%, 80%, 98% and near-100% prefix reuse; record actual cache counters, not nominal targets | Cold prefill, new prompt tokens/s, decode, TTFT, wall time and correctness |
| Wall power | Use a wall meter; record idle and workload energy separately with environmental conditions and duration | Watts, watt-hours per completed validated task, thermal and throughput context |

Adding a second memory module may change bandwidth as well as capacity; label the hardware change as a combined configuration change unless those effects can be isolated. Cache experiments should use the same prompt lengths, task class and output budget, control shared-prefix state, repeat independently, and avoid treating prefill and decode as interchangeable.

## Stage 3 — agent reliability and efficiency

- **Guidance ablation:** same checkpoint, requirements, model, settings and independently authored graders; guide enabled versus absent; fresh sessions, repeated trials, randomized order where practical. Count first-pass and final results, tool errors, corrective work, wall time and generated tokens.
- **Persistent requirements:** compare equivalent file-based and one-message delivery, independently of guidance. Record effective prompt delivery and interruptions.
- **Session recovery:** checkpoint known work, stop/restart, resume and verify task state, file integrity and continuity; separately record lost accounting metrics, replay overhead and unrecovered tasks.
- **Reasoning/output budget:** compare effective requested limits and actual retry limits; evaluate tool-call truncation, retry loops, costs and task completion.
- **Application extension:** keep independent graders and historical fixtures protected. Add real browser workflow tests, with synthetic data, including reload, reopening projects, persistence, and error handling.

## Stage 4 — hybrid collaboration

Only after single-agent reliability is characterized, evaluate local and cloud agents with shared versioned task state, explicit ownership, scoped access, review gates and independently verified handoffs. Compare against a single-agent baseline; avoid attributing improvements to collaboration where model quality, context or available compute differ.

## Release gates

Original owned research material has an MIT license. Public publication of the reviewed research was authorized by the researcher on December 18, 2026. The local artifact fingerprints are recorded in [ARTIFACT-PROVENANCE.json](ARTIFACT-PROVENANCE.json); exact upstream build/model conversion provenance remains unverified. Review new evidence for private data and verify upstream redistribution rights before adding third-party assets. Keep third-party engine binaries, weights and trained profiles excluded unless authorized. Exact inference reproduction, comparative hardware results, energy measurements and complete browser validation are still outstanding.

See [findings](FINDINGS.md), [original roadmap](research/ROADMAP.md), and [publication notes](PUBLICATION-NOTES.md).
