# Cloud vs. local agent: three reported runs

December 19, 2026 · Supplemental exploratory case study

## Follow-up observation (December 19, 2026)

The supervisor subsequently reported another local run of the same assignment with changed task instructions. All three reported elapsed times are retained here:

| Run | Reported wall-clock time |
|---|---:|
| Claude Code (Opus 4.6) | 3m 53s |
| Local Qwen, initial run | 6m 12s |
| Local Qwen, follow-up run | 2m 52s |

The follow-up finished 61 seconds before the cloud run and 200 seconds before the initial local run (53.8% less elapsed time than the initial local run). The supervisor assessed the core findings as consistent and judged the follow-up synthesis more complete than the original local output. The reported local model and hardware were unchanged.

These are retrospective observations on one repeated assignment, not matched-condition repetitions. Task instructions changed after earlier results were known; run order, prior knowledge, cache state, and time spent preparing instructions were not controlled. The quality evaluation is subjective, not independently blinded or executable. Raw run logs, private technical material and detailed task procedures are not included. No conclusion about general model superiority, causal speedup or zero operating cost follows from these timings.

## Separate assignment and follow-up review (Task 7)

The December 19 retrospective also reports a different, less bounded technical-analysis assignment on the local system. It is included here to show variation across workloads, not as a fourth repetition of the original comparison.

| Reported metric | Task 5, local follow-up | Task 7, local |
|---|---:|---:|
| Elapsed time | 2m 52s | 8m 56s |
| Tool calls | 15 | 61 |
| Cumulative tokens (prompt + completion, rounded) | 242K | 1,670K |

A subsequent supervisory review identified additional findings the local output had missed. The local agent also explicitly marked an unresolved question rather than asserting an unsupported answer. The reviewer reported no fabricated claims for these runs, but absence of identified fabrication is not a measure of completeness. The agents did not have identical tool coverage; this limited what could be verified locally. The additional review is not included in the reported local elapsed time, and no matched cloud timing for Task 7 is available.

This makes the distinction between initial completion time and time to a fully reviewed result especially important. The assignments differ in scope, so the timing and token-count differences cannot establish the causal effect of any single variable. Cumulative tokens are not simultaneous context occupancy. The source is a retrospective supervisor report, not an independent scoring exercise; private technical details and raw artifacts remain unpublished.

## Original comparison

A local 35B-parameter quantized model running on an RTX 3060 Ti (8 GB VRAM) and 16 GB system RAM completed a bounded technical-analysis assignment in **6m 12s**, compared with **3m 53s** for Claude Opus 4.6 through Claude Code. The retrospective supervisor judged the core findings consistent between outputs. The cloud run produced broader synthesis; the local run supplied more granular evidence. This is a qualitative assessment, not a formal equivalence test.

| Reported metric | Claude Code (Opus 4.6) | Local Qwen / OpenMono |
|---|---:|---:|
| Wall-clock completion | 3m 53s | 6m 12s |
| Tool calls | ~12 | 18 |
| API calls | Not available | 14 |
| Cumulative prompt tokens | Not available | 334,101 |
| Generated tokens | Not available | 8,935 |
| Context compressions reported | 0 | 0 |

The local run took 139 seconds longer (approximately 60% more elapsed time). For this particular assignment, the result is interesting because the local system completed substantive work on inexpensive consumer hardware, rather than merely generating a short answer quickly.

## Conditions

- Local stack: Qwen4-35B-A3B GSQ-RCO-IQ3_XXS, Basaltere v2.0, OpenMono; RTX 3060 Ti, 8 GB VRAM, 16 GB DDR5-6000 RAM; reported configured context of 262,144 tokens.
- Both agents worked on the same bounded retrospective assignment involving previously analyzed private material.
- The cloud run occurred first. Its output was reportedly withheld from the local agent. The comparison was not planned as a blinded or randomized experiment.
- The supervisor assessed both outputs retrospectively. Both acknowledged limits and no fabrication was reported for this particular assignment; there was no independent executable grader.

## What this establishes — and what it does not

This is one observational comparison of an actual agent workload, including elapsed time and tool use. It complements the separately graded [application benchmark](APPLICATION-SHOWCASE.md) and the [agent execution efficiency observation](AGENT-EXECUTION-EFFICIENCY.md).

The results do not demonstrate general model parity, equal accuracy, or comparable inference hardware performance. Prior familiarity, different harnesses, differing infrastructure, and unmatched cache state can affect the comparison. The 334,101 prompt tokens are cumulative across API calls, not a single context window. Exact run-specific cache and inference settings are not independently established. Timing and tool counts are reported retrospective figures; private source material, raw logs, and outputs are not published, so readers cannot independently reproduce or validate the qualitative assessment. Cloud token usage, power and cost were not measured comparably.

Research led by Jesse Walden; Claude supervised the original work and prepared the retrospective report; ChatGPT reviewed and summarized the publication evidence. No tasks were rerun for this supplement. The frozen 16 GB release is unchanged.
