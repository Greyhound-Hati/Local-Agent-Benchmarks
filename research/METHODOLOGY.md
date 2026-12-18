# Methodology

All results in this repository come from supplied benchmark evidence only. Inference metrics are retained as workstation measurements. Independent application checks were subsequently rerun during publication review; these are distinguished in RELEASE-REVIEW.md.

## Workload families

- **ST** — short-context mixed request cycles (64K configured context). ST01 failed early with three
  consecutive errors; ST02 ran 150 cycles.
- **VR / KV / PF / CP** — controlled throughput sweeps at 64K configured context:
  VR varies VRAM reserve (256–1024 MiB), KV compares k8v4 vs nvfp4 KV caches, PF varies
  prefill chunk size (1024–16384), CP varies prefill CPU share (0% vs 30%). The supplied summaries include 12k, reasoning and 59k workloads, typically three runs per workload.
- **CT** — extended-context ladder at increasing configured context (128K → 640K) with
  growing single-shot prompts (90K → 601K prompt tokens).
- **AG-ST** — agent-endurance sessions (AG-ST03..06) at 655360 / 131072 / 524288 /
  262144 configured context, driven through the OpenAI-compatible API of a locally
  served model.
- **RA** — synthetic application-development assignments (quote/portfolio/projects
  apps) with independently authored acceptance graders.

## Measurement distinctions preserved in this repository

- Prompt prefill throughput vs generation (decode) throughput are reported separately.
- The labelled 12k and 59k context workloads vs reasoning workloads are kept separate; several
  reasoning cells were **ungraded** rather than passed or failed.
- Configured context capacity is distinct from actual input tokens actually used.
- Cached vs uncached prompt tokens are recorded (`cached_tokens`, `cache_n`).
- Cumulative session prompt tokens are distinct from active context size.
- Elapsed session time is distinct from active inference time (`decode_ms`, `prompt_ms`).
- First-pass acceptance results (e.g. RA13 20/20 new independent acceptance) are distinguished from historical suite results. The RA09 21/23 result reflects two migration-count expectations preserved unchanged, not two corrected results.
- Independently authored graders (`independent-grading/`) are separated from
  agent-authored unit tests (`application/test_*.py`).

## Unsuccessful experiments are included

ST01 (stopped after three consecutive failures), AG-ST03 (2 tasks, 0 passed), and the
ungraded reasoning-workload cells are retained in `results/` and discussed in
`RESULTS.md` and `LIMITATIONS.md`.
