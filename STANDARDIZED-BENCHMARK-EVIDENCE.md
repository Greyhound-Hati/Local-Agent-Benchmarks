# Standardized generation benchmarks — recovered source evidence

December 19, 2026: two original engine-generated JSON results were recovered from the pre-upgrade 16 GB workstation archive. No inference was rerun. The frozen release remains unchanged. This supplement transcribes the original per-run timing fields and source fingerprints; it resolves the previously missing provenance for BOTH README headline speeds.

## Headline results (VR04-reserve256)

- **208.212 generated tokens/s** in structured workload repetition 2 (208.2 rounded); speculative acceptance 93.9471%.
- **204.186 generated tokens/s** structured mean across three repetitions; sample standard deviation 5.82531 tokens/s (as reported by the engine).
- **157.4513116 generated tokens/s** pooled decode throughput across all nine measurements: 28,255 generated tokens / 179.4523 decode seconds. This reproduces the historical 157.45 headline. This is total tokens divided by total decode time, not an arithmetic average of workload rates or end-to-end API throughput.

## Environment

Both files identify NVIDIA GeForce RTX 3060 Ti, 240 W configured power limit (not measured power draw), engine 0.8.0, commit 7e73a04154, Release, CUDA toolkit 13.4.92, driver 621.40. The model filename is Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-DFlash2.basalt; the engine's own quant field is IQ3_S. Both runs used 16,384 configured context, int8 KV, DFlash2 width 8, prefill 2048 and resident experts enabled. VR04 used 256 MiB VRAM reserve and the trained expert profile with adaptive swapping; B05 used 1024 MiB reserve and did not explicitly specify the profile or adaptation options. These are distinct configurations, not an isolated reserve-size ablation or a measurement at 256K context.

## Three-repetition generation means

| Workload | VR04 mean ± sample SD (tok/s) | B05 mean ± sample SD (tok/s) |
|---|---:|---:|
| Conversational | 89.9561 ± 2.958 | 81.2656 ± 8.86891 |
| Structured | 204.186 ± 5.82531 | 182.946 ± 3.53382 |
| Prose | 89.8607 ± 3.68257 | 83.647 ± 5.35569 |
| Pooled decode (all 9 runs) | 157.4513 | 140.0361 |

Means and deviations are from engine summaries (minor rounding of individual records). Pooled values are recomputed from the individual reported tokens and decode milliseconds. Different workloads have different token counts, so this pooled result depends on the workload mix.

## Original per-run timing fields (VR04-reserve256.json)

| Repetition | Test | Generated tokens | Decode ms | Reported tok/s | Acceptance % |
|---:|---|---:|---:|---:|---:|
| 1 | conv | 1200 | 13538.3 | 88.6374 | 66.3919 |
| 2 | conv | 1004 | 10755.9 | 93.3441 | 68.4382 |
| 3 | conv | 1169 | 13301.2 | 87.8868 | 69.7417 |
| 1 | struct | 7230 | 36606.4 | 197.506 | 92.6189 |
| 2 | struct | 7230 | 34724.2 | 208.212 | 93.9471 |
| 3 | struct | 7230 | 34954.6 | 206.84 | 93.5846 |
| 1 | prose | 980 | 11286.3 | 86.8309 | 61.6734 |
| 2 | prose | 1200 | 13514.8 | 88.7915 | 60.7609 |
| 3 | prose | 1012 | 10770.6 | 93.9595 | 61.5018 |

## Original per-run timing fields (B05-spec8.json)

| Repetition | Test | Generated tokens | Decode ms | Reported tok/s | Acceptance % |
|---:|---|---:|---:|---:|---:|
| 1 | conv | 1200 | 14901.8 | 80.5272 | 66.9627 |
| 2 | conv | 1200 | 16486 | 72.789 | 68.0997 |
| 3 | conv | 1200 | 13262.5 | 90.4807 | 78.2143 |
| 1 | struct | 7230 | 38749 | 186.585 | 93.6686 |
| 2 | struct | 7230 | 40272.2 | 179.528 | 93.8926 |
| 3 | struct | 7230 | 39568 | 182.723 | 93.4558 |
| 1 | prose | 1200 | 15490.8 | 77.4653 | 60.0872 |
| 2 | prose | 1178 | 13557 | 86.8924 | 61.3542 |
| 3 | prose | 1200 | 13859.5 | 86.5832 | 62.6494 |

B05 pooled total: 28,868 tokens / 206.1468 decode seconds = 140.0361 tokens/s.

## Provenance and limitations

Original SHA-256 fingerprints (before publication redaction or transcription):

- VR04-reserve256.json: 99a68abc91269924d182bd6898dc8334489c31869a34964bc4f07fb7b89b2fa4
- B05-spec8.json: c86d3409c4147bbb0edd885ff97b0a293a979be4720cfee4b3f7279d51a1c452

This page publishes the timing fields and relevant configuration from the original JSONs, not their byte-for-byte contents. Private workstation paths and extraneous telemetry are omitted. The arithmetic is independently checkable from these tables; inference has not been independently rerun. No independent output-quality grading accompanies these standardized generation measurements. The context retrieval and 100-task agent endurance results in the frozen research are separate single aggregate runs, not three-repetition generation benchmarks. The application tests are assertions rather than independent repeated hardware experiments. All measurements describe one workstation; configured GPU power limit is not energy or whole-system consumption.
