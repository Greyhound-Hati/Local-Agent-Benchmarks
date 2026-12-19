# Research roadmap — after the frozen 16 GB baseline

These are proposed experiments, not completed results. Preserve the original PUB02 research tree, archive, hashes and grader outputs. Add new runs in separately identified directories.

## Stage 1 — make comparison repeatable

- Record exact model and engine identifiers/hashes, OpenMono revision, config and quantization, expert profile provenance, GPU, RAM capacity and speed, storage and OS.
- Retain scripts, prompts, expected outputs, raw responses, timing/usage telemetry, stop reasons and failure logs. Publish only material whose redistribution rights have been verified and remove private data/credentials.
- Supply missing context and inference harness scripts where available; document any runs that cannot be exactly recreated.
- Keep grader versions and synthetic fixtures identical across arms; independently record pre-correction and final acceptance results.

## Stage 1.5 — production configuration at 262K ✅ COMPLETED 2026-12-19

The two published benchmark configs (VR04 and B05) both ran at 16,384 context. The production agent runs at 262,144 context with nvfp4 KV. First-ever measurements at the production context size, plus a reserve sweep:

| Config | Reserve | Context | KV | Conv tok/s | Struct tok/s | Prose tok/s | Expert slots |
|--------|---------|---------|-----|-----------|-------------|------------|-------------|
| VR04 (ref) | 256 MiB | 16K | int8 | 90.0 ± 3.0 | 204.2 ± 5.8 | 89.9 ± 3.7 | 3,868 |
| B05 (ref) | 1024 MiB | 16K | int8 | 81.3 ± 8.9 | 182.9 ± 3.5 | 83.6 ± 5.4 | 3,193 |
| **Prod (old)** | **512 MiB** | **262K** | **nvfp4** | **66.4 ± 2.6** | **170.1 ± 6.4** | **78.0 ± 1.5** | **3,273** |
| **Prod (new)** | **256 MiB** | **262K** | **nvfp4** | **75.4 ± 2.0** | **187.0 ± 2.7** | **83.9 ± 1.7** | **3,601** |

3 repetitions each. Engine v0.8.0, commit 7e73a04154. RTX 3060 Ti @ 240 W.

### Finding: 256 MiB reserve is 10% faster

Reducing `vram-reserve-mib` from 512 to 256 freed 328 expert slots (3,273 → 3,601). Improvement: conv +13.6%, struct +9.9%, prose +7.5%.

Struct at 262K/256 reserve (187.0) **exceeds** B05 at 16K (182.9). Prose matches (83.9 vs 83.6). At 16× the context window. This is because nvfp4 KV is smaller than int8, so the 262K KV cache leaves more VRAM for expert cache than expected — 3,601 slots vs B05's 3,193.

### Quality validation

Production config updated to 256 MiB reserve. Validated with Task 9 (quality rerun of Task 5 — pattern scan data flow to 10 globals): 43 API calls, 1.35M tokens, zero engine errors, zero OOM, all synthesis targets hit, zero fabrication. Server stable throughout.

### Remaining from Stage 1.5

- ~~Baseline production config~~ ✅
- ~~Reserve sweep (256 vs 512)~~ ✅ — 256 wins, applied to production
- Reserve 384 not tested (diminishing returns likely; 256 validated stable)
- KV type comparison (nvfp4 vs int8 at 262K) — not yet tested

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
