# Beyond tokens per second: local agent execution efficiency

**December 19, 2026 — preliminary paired observation (16 GB baseline hardware)**

A local coding agent can spend considerable time repeating searches, reconstructing forgotten findings, or accumulating context that does not contribute to its deliverable. This follow-up explores whether changing task instructions can reduce that overhead without changing the model or inference configuration.

## Observed results

| Metric | Baseline instructions | Modified instructions |
|---|---:|---:|
| Total tool calls | 99 | 28 |
| Output writes/edits | 2 | 5 |
| Reported context compressions | 2 | 0 |
| Repetitive investigation calls | 19 | 0 |
| Task duration | ~18–22 min (estimated) | 4 min 41 sec (reported measured) |
| Required steps completed | 5/5 | 5/5 |
| Report lines | 129 | 131 |
| Supervisor-assessed output quality | High | High |

**71.7% fewer tool calls.** The reported durations imply roughly 3.8–4.7 times faster completion, but the baseline duration was estimated retrospectively, so this is not a precise measured speedup. Report length is not a quality metric; the quality assessment was qualitative.

The modified session reported 594,224 cumulative prompt tokens and 13,709 generated tokens. Cumulative prompt accounting is not the maximum simultaneous context occupancy; cached-token breakdown was not supplied for this experiment.

## Environment and scope

- RTX 3060 Ti, 8 GB VRAM; 16 GB DDR5-6000 system RAM (workstation hardware confirmed separately).
- Qwen4-35B-A3B GSQ-RCO-IQ3_XXS, Basaltere, OpenMonoAgent.ai.
- Reported inference configuration: ct256-nvfp4-spec8; 262,144-token configured context, NVFP4 KV and speculative width 8.
- Same analytical assignment and reported model, workspace and inference configuration in both runs. The instruction variants were different; this was not a new inference-speed benchmark.

## Interpretation

The comparison followed an exploratory tool-integration exercise using previously analyzed material. The earlier sessions illustrated the costs of repeated investigation and context compression, including an incomplete attempt that required a retry. The later pair of runs was intended to investigate execution overhead rather than demonstrate a new capability or discover novel findings.

Several aspects of the task instructions changed together. The results suggest that durable project records and clearer task boundaries can matter for software-maintenance workloads as much as raw token generation speed. They do not establish the independent effect of any particular instruction, or prove that the same improvement will occur on other tasks.

## Evidence and limitations

- One run per condition; no randomized ordering, repeated trials or isolated instruction ablation.
- Baseline timing was estimated, modified timing was reported from session statistics; the underlying full logs were not supplied with the case-study archive.
- Cache state and run-to-run variability were not controlled or fully documented.
- Five instruction changes were made simultaneously. The absence of compression in the modified run is an observation, not proof of causality.
- Both outputs were reviewed by the supervising agent against known findings. This is not comparable to the repository's executable independent application acceptance graders.
- Raw task inputs, private technical artifacts, detailed requirements and target-specific findings are intentionally excluded. Exact replication of this paired task from the public materials is therefore not possible.

## Provenance

Jesse Walden conducted the experiments on the existing local workstation. Claude supervised the analytical assignments and authored the retrospective reports; ChatGPT reviewed the supplied archive, checked arithmetic and qualifications, and prepared this public summary. The source archive reported a 99-call baseline and a 28-call modified run. No tasks were rerun for publication. The frozen 16 GB benchmark package and its prior results remain unchanged.

This is supplemental exploratory research, not a replacement for the [independently graded application case study](APPLICATION-SHOWCASE.md) or the [archived benchmark results](RESULTS.md). Future replication using a public, benign software-maintenance workload would help establish whether the observed effect generalizes.
