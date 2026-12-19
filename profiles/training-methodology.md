# Expert-profile training and evaluation methodology

## Historical evidence versus proposed protocol

The 16 GB baseline reports a trained expert-placement profile; see [profile status](README.md). The exact training workload, commands and data provenance have not yet been independently recovered. Do not treat this proposed protocol as a reconstruction of the original training run.

## Paired comparison

On each system, compare (A) engine default/no custom profile, (B) original transferred profile once available and compatible, and optionally (C) a locally trained profile. Record the training workload, duration, engine version, commands, data sources and output hash for C. Keep training inputs separate from held-out evaluation tasks. Confirm engine support for each configuration; do not assume a profile is portable across models or engines.

Hold model hash, quantization, engine build, context length, KV format, speculative settings, prefill, expert cache size, sampling, concurrency and agent version constant within a comparison wherever possible. Verify effective settings from logs rather than just configuration files. If a variable needs to change, label the run separately. Use identical synthetic fixtures, instructions and independent graders. Repeat each arm at least three times where practical and vary run order. Report all attempts, including failures.

## Workloads

- Cold runs: restart or use a documented supported cache reset; verify cache reuse from counters. Record startup independently.
- Warm runs: repeat same prefix/workload and measure actual reuse. Also test low reuse with new prefixes (report observed percentage, not nominal target).
- Agent endurance: compare same task set, context and guard limits; record first-pass and final accuracy, recovery passes and exact stop reason.
- Software work: identical frozen starting project and requirements, separate independent grader, no grader modifications; measure time to validated completion including corrections.

## Metrics

Record TTFT, cold/warm prefill, weighted decode throughput, fresh and cached prompt counts, generation counts, tool/API calls, wall time, correct tasks/minute, peak VRAM, minimum free RAM, SSD I/O and expert-cache counters if available. Record wall energy and measurement method if available. Report accuracy and memory failures even if throughput improves. Distinguish time waiting for human input from autonomous work, but include total elapsed time.

Start at a previously stable context and keep memory guards intact. If a run stops at the memory floor, report it, rather than disabling protections. Report per-run values and median/range when repeated; comparisons across hardware, frameworks and models are observational unless controlled.

Submit the [community template](../community-results/submission-template.md) with configuration and sanitized evidence. No performance benefit from the transferred profile has yet been independently established.
