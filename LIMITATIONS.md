# Limitations and Missing Evidence

## Failed and incomplete experiments (retained as evidence)

- **ST01**: stopped after three consecutive errors at 64K context; no agent or context
  checks completed.
- **AG-ST03** (655360 configured context): only 2 tasks ran, both failed. This is the
  weakest endurance data point and stopped at the memory-floor guard. Task failures also involved incorrect project identifiers; causation is not established.
- **AG-ST05**: 2 of 5 tasks failed at 524288 configured context.
- **ST02**: stop reason "Running" — this is the last recorded summary, not a confirmed final stop reason; 37 of 150
  runs were ungraded.
- Several "reasoning"-workload cells in the VR/KV/PF/CP sweeps are recorded as
  **ungraded** (executed but never scored).

## Missing evidence

- Engine/model/profile hashes were subsequently supplied by the researcher and are recorded in [ARTIFACT-PROVENANCE.json](ARTIFACT-PROVENANCE.json). Exact quantization provenance and upstream build mapping remain unverified. The supplied OpenMono source revision is recorded in provenance; engine executable metadata does not contain a file or product version.
- No energy/power measurements exist — no efficiency claims can be supported.
- The four CT fixture sets needed by AG-ST are bundled. The original ST/VR/KV/PF/CP/CT harnesses remain missing; a new [CT replay companion](CT-REPLAY.md) supports the four archived requests. Inference reproduction is partial. See REPRODUCE.md.
- CT08, CT09 and other gaps in the CT numbering have no summaries; the ladder is not
  contiguous.
- No repeated hardware-level verification (e.g., ECC, thermals) was supplied.

## Environment constraints

- The AG-ST scripts query Windows memory status via `ctypes.windll.kernel32` and are
  Windows-specific as written; they were only syntax-checked here, never executed.
- No live inference server was available during publication review. The application was independently rerun; GPU inference was not.

## Interpretation constraints

- Configured context capacity is not the same as demonstrated accuracy at that size;
  passing tasks used less than the configured maximum in several sessions.
- Throughput figures are from a single 16GB, consumer machine with one DDR5
  module; they do not generalize.

Additional limitations: the RA13 application had a browser integration bug; the supplied RA14 repair is included and the original script is retained. Node DOM-harness checks are not a full real-browser test. Do not deploy the prototype as a production service.
