# X32-01 — 32 GB-targeted configuration tested on 16 GB

**Historical run: December 17, 2026. Evidence recovered December 18, 2026.** This is a retrospective supplement to the frozen 16 GB baseline, not a new inference run, a 32 GB hardware result, or proof of full expert residency.

## Setup and memory fallback

RTX 3060 Ti (8 GB VRAM), 16 GB DDR5-6000, Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-DFlash2, Basaltere. The [X32-01 configuration](research/config-templates/X32-01-full-resident.json) requested an 8 GiB resident expert budget, 65,536-token context, NVFP4 KV, DFlash2 spec 8, 8192 prefill, 512 MiB VRAM reserve, direct PLE I/O and the 16 GB-trained profile. Runtime log reported 20,480 of 65,536 KV cells per QSA layer in VRAM and 0.35 GiB pinned RAM (the configured KV-resident setting was 16,384).

| Expert placement at startup | GiB | Share | Expert count |
|---|---:|---:|---:|
| GPU | 3.9 | 35% | 3,596 |
| RAM (page-locked) | 0.4 | 4% | 375 |
| SSD-backed | 6.9 | 61% | 6,269 |
| Total | 11.3 | 100% | 10,240 |

Rounded GiB figures are reported by the engine; exact pinned complement was 0.41 GiB. Requested 8 GiB exceeded the 0.4 GiB available-room estimate; 7.9 GiB was available before allocation. The engine warned of insufficient spare RAM for adaptive swap places. Startup free VRAM was 628 MiB. Full expert residency was **not achieved**.

## Original request results

| Workload | Input tokens | Output tokens | Reused prompt tokens | Prefill tok/s | Decode tok/s | Wall s | Correctness |
|---|---:|---:|---:|---:|---:|---:|---|
| 12K retrieval | 12,039 | 84 | 0 | 3,006.9 | 59.8 | 5.728 | 3/3 independently checked against archived prompt |
| 59K retrieval/arithmetic | 58,984 | 258 | 0 | 2,951.8 | 81.5 | 23.263 | 9/9 recorded by original grader; prompt absent |
| Combined | 71,023 | 342 | 0 | 2,961.0 | 74.8 | 28.991 | See individual grades |

Combined rates are token-weighted phase rates: 71,023 / 23.9859 s prefill; 342 / 4.5720 s decode. The two original response timings sum exactly to the [archived server totals](research/config-templates/X32-01-full-resident.totals.json). Total wall time is the sum of the two per-request elapsed measurements, not continuous session duration. The 59K completion includes 143 reasoning tokens. Zero prompt-cache reuse does not establish cold OS/disk caches.

The first response correctly identified Alpha OAK-2547 (record 5), Bravo PINE-2583 (record 275), and Charlie ELM-2596 (record 545). These match the original synthetic document and requested record numbers. Its historical exact_original_answer_match flag was false; this is not a literal-string-match pass. The status file reported 3/3 semantic correctness, which was independently verified on December 18. The second raw response contains nine fields, and the original result records correct=9, total=9, accuracy_pct=100. The source document and expected-answer key were not recovered, so that grade is not independently revalidated. The response itself reports OMEGA_QUANTITY=26, OMEGA_TOTAL=1118, SIGMA_BUDGET=9250, SIGMA_REVISION=2 and five reference values.

## Expert caching is not prompt caching

| Request | Expert-cache hits / lookups | Decode expert-cache hit rate |
|---|---:|---:|
| 12K | 20,509 / 31,680 | 64.7% |
| 59K | 75,589 / 96,960 | 78.0% |

The runtime expanded elastic KV to 65,528 backed cells (+72 MiB), reducing GPU expert cache slots from 3596 to 3457 in 69.7 ms. It moved the outgoing 12,122-token conversation to RAM (208 MiB in 32 ms). Neither request reused prompt tokens. The RAM guard returned a mapped expert view at 3006 MiB free; the original status file records 3555 MiB free RAM and 623 MiB free VRAM after inference. Allocation shares are not traffic measurements: the SSD-backed proportion does not show actual disk reads per token, PCIe saturation, or power consumption.

## Selected original engine-log evidence

Recovered from timestamp-matched engine log (local workstation path redacted; Dec 17 Central time). Line numbers refer to the original log:

    10428 20:50:23 warning: --resident-budget-gib 8.0 exceeds available-room estimate 0.4 (7.9 GiB available, 7.5 GiB reserve/cache/driver overhead); total-room cap 7.3
    10431 20:50:23 FileExpertSource: RAM budget 0.41 GiB: 375 of the 7.33 GiB of experts the GPU cache does not hold, by profile rank; the rest are read from the files
    10640 20:50:25 experts live in VRAM 3.9 GiB (35%), peer GPU 0.0 GiB (0%), RAM 0.4 GiB (4%), file (SSD) 6.9 GiB (61%); 11.3 GiB in all
    10641 20:50:25 warning: 6269 experts on SSD (6.9 GiB)
    10667 20:50:32 628 MiB of VRAM free with everything loaded
    10670 20:52:06 RAM guard: mapped experts view given back at 3006 MiB free
    10672 20:52:07 decode expert cache hit rate: 64.7% (20509 hits / 31680 lookups)
    10673 20:53:07 elastic KV: 65528 cells backed (+72 MiB), the expert cache 3596 -> 3457 slots, in 69.7 ms
    10674 20:53:07 conversation cache: the outgoing conversation of 12122 tokens went to RAM (208 MiB) in 32 ms
    10682 20:53:30 decode expert cache hit rate: 78.0% (75589 hits / 96960 lookups)

Selected excerpts omit logger prefixes and one nonessential warning remedy. Original per-request artifacts and status report recovered from the experimental-32gb folder:

| Original artifact | SHA-256 |
|---|---|
| X32-01-16gb-12k-20261217-205207.json | f1fb34f1e1043f91d6190c7d795ef75692297f77a4fc94ebba54dcff9345b41a |
| X32-01-16gb-59k-20261217-205330.json | 101fc39927c57ef0246c13109c464af2c3e53f43c842a46c357b852a207ba5df |
| X32-01-16gb-STATUS.txt | 5d8309b3223bfc9677251c0817cf57597f3cc4ffc632e11794167ed30eb78199 |

These are fingerprints of recovered original files retained privately; full original per-request artifacts are not bundled in this supplement. The original benchmark configuration and aggregate timing totals are included in the frozen research tree. The complete log, raw 59K prompt, benchmark runner and power/PCIe traffic measurements remain outstanding.

## Controlled follow-up

Repeat the unchanged X32-01 config, model, profile and workloads after verifying 32 GB installed RAM. Capture actual expert placement, GPU and available host memory, prompt reuse, expert hits, per-request latency, accuracy, SSD/PCIe traffic and wall power; compare repeat runs and report any memory-channel/bandwidth changes from the second module. Only then tune the config. Two successful 16 GB requests demonstrate functional fallback, not statistical performance superiority. Preserve the frozen tag and ZIP unchanged.
