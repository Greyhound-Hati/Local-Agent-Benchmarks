# Community benchmark results

We welcome independent replication, alternate hardware, inference engines and agent frameworks (including Hermes). The frozen December 2026 baseline remains unchanged. Community results are separate evidence, not automatically verified claims.

## Submit a result

1. Copy the [submission template](submission-template.md). Mark unavailable measurements as not measured.
2. Open a [GitHub issue](https://github.com/RevibedSolutionsLLC/Local-Agent-Benchmarks/issues/new) titled **Community result: GPU / RAM / engine / workload**, or open a pull request adding a Markdown report in [submitted-results](submitted-results/).
3. Include reproducible commands/configuration, raw summaries and relevant logs where possible. Remove secrets, private paths, personal/customer information and artifacts you cannot redistribute.
4. State whether you permit public attribution and redistribution of submitted material. Maintainers can review evidence, ask questions and link accepted reports. Failed and incomplete runs are welcome.

## Priority experiments

- 8 GB VRAM with 16 versus 32 GB RAM; RTX 3060 Ti and RTX 3070 comparisons.
- Cold versus warm prompt processing, including low-cache-reuse workloads.
- Correct completed tasks per minute and total time to independently verified completion, not just tokens per second.
- Session recovery, persistent guidance, drift, memory pressure and wall power when available.
- [Expert-profile comparison protocol](../profiles/training-methodology.md), with exact compatibility recorded.

## Evidence labels

- **Submitted:** contributor-reported observations, not independently checked.
- **Reviewed:** artifacts and methodology examined for consistency.
- **Replicated:** an independent rerun supports the specific result under documented conditions.

Keep hardware, model, quantization, context, prompt-cache reuse and workload differences visible. Do not compare throughput as if these differences were controlled. No leaderboard or record claim is implied.

[Original findings](../FINDINGS.md) · [Frozen baseline](../README.md) · [Profile status](../profiles/README.md)
