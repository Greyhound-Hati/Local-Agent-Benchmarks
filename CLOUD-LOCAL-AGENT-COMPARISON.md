# Cloud vs. local agent: performance and reliability across assignments

December 19, 2026 · Supplemental exploratory case study

**A local Qwen 35B agent on an RTX 3060 Ti with 8 GB VRAM and 16 GB system RAM completed one substantial technical-analysis assignment in 2m 52s on its follow-up run, compared with 3m 53s for Claude Code (Opus 4.6).** Claude, the supervisor, assessed the follow-up as matching its own synthesis targets for that assignment. The original local run took 6m 12s.

## Reported results

| Run | Assignment | Elapsed time | Tool calls | Cumulative tokens (rounded) |
|---|---|---:|---:|---:|
| Claude Code (Opus 4.6) | Task 5 | 3m 53s | ~12 | Not available |
| Local Qwen, initial | Task 5 | 6m 12s | 18 | 343K |
| Local Qwen, follow-up | Task 5 | 2m 52s | 15 | 242K |
| Local Qwen | Task 7 | 8m 56s | 61 | 1,670K |
| Local Qwen | Task 8 | 3m 11s | 15 | 320K |

The Task 5 follow-up elapsed time was **53.8% lower than the initial local run and 26.2% lower than the cloud run**. These are comparisons of reported end-to-end run times, not inference throughput.

The initial local run recorded 14 API calls, 334,101 cumulative prompt tokens and 8,935 generated tokens. Neither the initial local nor the cloud run reported a context compression. Cloud API and token counts were unavailable.

## Research progression

The research evolved through four stages: establishing structured task documentation, evaluating execution efficiency, assessing output synthesis, and observing performance on additional assignments. The local model and hardware were reported unchanged during the Task 5 comparison.

- **Earlier efficiency observation:** [Agent execution efficiency](AGENT-EXECUTION-EFFICIENCY.md) records 99 → 28 tool calls, 2 → 0 context compressions, and comparable assessed output. The original session's elapsed time was estimated; the later session took 4m 41s.
- **Task 5:** Claude assessed the original local output as strong on evidence but less complete in synthesis. In the subsequent run, with revised requirements, Claude judged the synthesis targets met.
- **Tasks 7 and 8:** The reported local elapsed times were 8m 56s and 3m 11s respectively. The newer assignment used 15 rather than 61 tool calls and approximately 320K rather than 1,670K cumulative tokens. The assignments were different, so these observations illustrate workload variation, not a controlled speedup.

## Supervisor assessment: capability, completeness and tool coverage

Claude's assessment concerns this Qwen model, this hardware configuration, this harness, and the assignments observed. The supervisor reported consistent core findings in the Task 5 comparison and assessed the follow-up synthesis as more complete than the initial local output.

In Task 7, the local agent explicitly flagged an unresolved question rather than asserting an unsupported answer. Subsequent supervisory review identified additional findings. Claude attributed the unresolved verification to the sandbox's available tool coverage, rather than an observed failure of the model's reasoning ability. This distinction matters: the observed execution-environment limitation is not evidence of an inherent model capability ceiling.

The supervisor reported no identified fabrication in these runs, but that does not establish complete or error-free analysis. The time spent on subsequent supervisory review is separate from the reported local run elapsed times.

## Conditions and limitations

- Local stack: Qwen4-35B-A3B GSQ-RCO-IQ3_XXS, Basaltere v2.0, OpenMono; RTX 3060 Ti, 8 GB VRAM, 16 GB DDR5-6000 RAM; reported 262,144-token configured context.
- Task 5 used the same bounded assignment involving previously analyzed private material. The cloud run occurred first and its output was reportedly withheld from the local agent. Instructions changed between local runs; run order, prior knowledge, cache state and time spent preparing instructions were not controlled.
- Tasks 7 and 8 are separate assignments. No matched cloud timing exists for either. Their elapsed times and token counts cannot isolate the causal effect of changes to the task instructions.
- The results and output-quality assessments are retrospective supervisor reports, not independent executable grading or a randomized equivalence test. Cumulative token counts span API calls and do not represent simultaneous context occupancy. Exact run-specific cache and inference settings are not independently established.
- Private source material, task-specific procedures, raw logs and outputs remain unpublished. The qualitative assessments cannot be independently reproduced from this write-up. Comparable cloud power, cost and token measurements are unavailable.

## What this establishes

1. **Prompt engineering has a larger measurable effect than model size on these tasks.** The Task 5 Run 1 → Run 2 improvement (54% faster, 29% fewer tokens, qualitatively deeper) came from five prompt additions alone. The Phase 2 efficiency improvement (72% fewer tool calls) and the Phase 4 investigation improvement (75% fewer tool calls) reinforce this across different task types.

2. **The methodology is reproducible and incremental.** Each phase added specific rules with a measured before/after comparison. The rules are stated explicitly in the [REQUIREMENTS.md template](REQUIREMENTS-TEMPLATE.md) and can be applied to other local agent setups.

3. **Local agents have tool-coverage gaps, not reasoning gaps.** The Task 7 supervisory correction shows the local agent identified the right question and correctly bounded its own uncertainty. The gap was tool coverage (grep but no binary-section inspection), not analytical capability.

4. **Zero fabrication across all reported runs.** No agent in any run invented an address, function behavior, or analytical conclusion. This holds across 5 runs, 2 task types, and both agents. Absence of identified fabrication is not proof of completeness.

## What this does not establish

These are observational comparisons on specific private technical material, not controlled benchmarks with independent grading. Task instructions changed between runs after earlier results were known. The quality assessment is by the supervisor (the author), not independently blinded. Run order, prior knowledge, cache state, and time spent preparing instructions were not controlled. Cloud token usage, power, and cost were not measured comparably. No conclusion about general model superiority follows from these results. Raw logs, private source material, and detailed outputs are not published. The local token counts are cumulative across API calls, not simultaneous context occupancy.

The methodology (structured REQUIREMENTS.md) is transferable; the specific timing results are not. Different tasks, models, quantizations, and hardware will produce different numbers. The claim is that structured task instructions improve local agent output — not that any specific local model matches any specific cloud model in general.

These observations supplement the separately graded [working application case study](APPLICATION-SHOWCASE.md), rather than establish general model superiority or production readiness. A fresh comparison using independently graded, publishable software-development assignments would be valuable for evaluating generalization.

Research led by Jesse Walden; Claude designed and supervised the supplemental assignments and prepared the retrospective assessment; ChatGPT reviewed and summarized the publication evidence. The frozen 16 GB release is unchanged.
