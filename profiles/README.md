# Experimental expert profiles

## Status: v1 released for independent testing

[Download gsq-spec8-trained-16gb-v1.prof](gsq-spec8-trained-16gb-v1.prof) (use GitHub’s Download raw file control).

The original 16 GB optimized baseline used a trained expert-placement profile named gsq-spec8-trained-16gb.txt. Both supplied copies are byte-identical; the .prof extension describes the binary format without altering its content. Size: 81,940 bytes. SHA-256:

    e20196a622ea42d374d2c8dd18ec96b9c0c31f2c33503b46b75fbbb03962f394

The hash was independently recomputed from the supplied bytes and exactly matches the earlier researcher-reported fingerprint. The researcher confirmed the profile was generated during our collaborative local experiments and authorized public redistribution under the repository's existing MIT research license (only the profile, not the engine or model).

### Static inspection

The file contains a 20-byte little-endian header with values 1, 40, 256, 10240, 10240; 10,240 distinct pairs of 16-bit integers covering the full 40 × 256 layer/expert index grid; and 10,240 distinct 32-bit integers covering 0–10239. No printable ASCII strings of eight or more consecutive characters were found. Interpretation is based on static structure and historical engine logs, not a new runtime test. No model weights or engine executable are included.

### Compatibility and reproducibility

- Original engine: Basaltere v2.0 Windows SM86; original model: Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-DFlash2.basalt.
- Refer to [artifact provenance](../ARTIFACT-PROVENANCE.json), [hardware](../HARDWARE.md) and [the frozen 256K configuration](../research/config-templates/ct256-nvfp4-spec8.json). Set the engine's expert-profile path to the downloaded artifact using the original configuration convention. Do not assume portability to other models or engines.
- The intended external comparison includes an RTX 3070 8 GB / 32 GB RAM system with Hermes, using a compatible inference engine. This is a proposed experiment, not an observed result.
- Use the [controlled comparison protocol](training-methodology.md) and [community submission workflow](../community-results/README.md). Compare default versus transferred profile before claiming a benefit; preserve memory guards and report failures and cache reuse.

The exact training commands/data and cross-hardware performance remain unverified. Original research archive and baseline tag remain unchanged; this is a separately released artifact on main.
