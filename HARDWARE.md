# Hardware and Software Stack

Researcher-reported workstation:
- AMD Ryzen 5 7500X3D; MSI PRO B850M-VC WIFI6E.
- NVIDIA RTX 3060 Ti, 8 GB VRAM.
- One 16 GB DDR5-6000 module (F5-6000J3636F16G).
- Windows 11 Home, WSL2 Ubuntu 24.04, PCIe 4.0 NVMe storage.

Source summaries report 15,417 MiB visible physical RAM or 16 GB installed.
This does not establish memory-rank organization, memory bandwidth or PCIe saturation.

## Software and model identification

The configuration templates identify the model file
`Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-DFlash2.basalt`, served as `qwen4`.
NVFP4 is a KV-cache storage option in these experiments; it is not a statement
that the underlying model weights use NVFP4.

Software identifiers and evidence:
- Researcher-reported Basaltere v2.0 Windows x64 SM86 distribution; engine 0.8.0, commit 7e73a04154 (not independently confirmed).
- Supplied OpenMono source revision: 82104c51c0e7f83edfd4b329700eecacd816cd8e (see `provenance/openmono-revision.txt`).
- Supplied `provenance/engine-info.json`: basalt.exe, 166383104 bytes; FileVersion and ProductVersion are null. This is not evidence of the exact engine build.

The optimized 256K template sets spec 8, DFlash2, NVFP4 KV, prefill 8192,
KV-resident 16384, 512 MiB VRAM reserve, direct PLE I/O and a trained expert
profile. The profile is intentionally excluded pending redistribution review.
The frozen archive does not contain exact model and engine hashes or profile provenance. The later workstation-reported SHA-256 fingerprints and byte sizes are recorded in [ARTIFACT-PROVENANCE.json](ARTIFACT-PROVENANCE.json). These identify local artifacts, not an independently confirmed upstream release or proof of unchanged bytes throughout historical runs. Exact model conversion provenance remains outstanding.

Upstream links: https://github.com/ArminWylin/Basaltere and
https://github.com/StartupHakk/OpenMonoAgent.ai.
