# Community result submission

**Title:** Community result: GPU / RAM / engine / workload

- Contributor / public attribution preference:
- Date, benchmark revision or commit, run IDs:
- Permission to publish supplied evidence (only material you may redistribute):
- Evidence label: Submitted (maintainers may update after review)

## System and configuration

- CPU, GPU, VRAM, system RAM, channels/speed, storage, OS, driver:
- Engine version/build/hash; agent framework/version (e.g. Hermes/OpenMono):
- Model and quantization, exact artifact hash if available:
- Context configured; initial document/prompt; maximum observed prompt:
- KV type, prefill batch, speculative decoding, expert cache/profile/hash, RAM/VRAM reserve:
- Sampling settings, seed if supported, tool/output limits, concurrency:
- Persistent instructions, requirements, recovery/compaction policy:

## Workload and method

- Benchmark/task, fixture and independent grader versions (hashes if available):
- Cold/warm cache conditions, reset procedure, number of repetitions, test order:
- Exact commands/config (sanitized), and deviations from published baseline:
- Human intervention, retries, restarts and correction passes:

## Results (per run)

| Metric | Observed |
|---|---|
| Tasks passed / attempted (first pass; final) | |
| Wall-clock time to validated completion | |
| Correct tasks/minute | |
| API / tool calls, recovery passes | |
| Total prompt / cached / fresh / generated tokens | |
| Prompt cache reuse (%) | |
| Cold / warm prefill throughput | |
| TTFT / decode throughput | |
| Peak VRAM / minimum free system RAM | |
| SSD I/O or expert cache statistics (if available) | |
| Wall power / energy measurement method (if available) | |
| Failure details and stop reason | |

Report units, whether timings include startup/corrections, and how counts are defined. Separate measured from estimated values. Use not measured for missing metrics; don't guess. A cached prompt-token count is not generated tokens.

## Evidence and conclusions

- Raw logs/summaries, hashes or public sanitized artifact links:
- Independent grader output and exit status, if applicable:
- What worked, what failed, and what remains unverified:
- Differences preventing direct comparison:

Do not submit secrets, real customer data, private workstation paths, proprietary binaries or model weights without redistribution authorization.
