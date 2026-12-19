# Experimental expert profiles

## Status: artifact not released

The original 16 GB optimized baseline used a trained expert-placement profile named gsq-spec8-trained-16gb.txt. Its researcher-reported size is 81,940 bytes and SHA-256 is:

    e20196a622ea42d374d2c8dd18ec96b9c0c31f2c33503b46b75fbbb03962f394

These fingerprints were supplied after the benchmark runs. The original profile bytes and redistribution provenance are pending review; no compatibility or performance improvement is established for other machines. The profile is not an independent model, quantization or engine build. See [artifact provenance](../ARTIFACT-PROVENANCE.json) and [hardware](../HARDWARE.md) for the corresponding model and engine identifiers.

The intended first external experiment is an 8 GB RTX 3070 / 32 GB RAM system using Hermes, with the exact inference engine/model compatibility checked separately. This is a proposed comparison, not a completed run or endorsement of a particular configuration.

Use the [controlled comparison protocol](training-methodology.md) and submit results through the [community workflow](../community-results/README.md). A profile will only be added after content review, verification against the reported hash, and confirmation of redistribution rights. No third-party engine, model weights or other binary artifacts are included here.
