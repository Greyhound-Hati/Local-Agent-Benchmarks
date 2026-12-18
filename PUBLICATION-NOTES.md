# Publication and licensing notes

MIT licensing for the original research code and documentation was approved by
Jesse Walden on December 18, 2026. It applies only to original material the
researcher has rights to license. See [LICENSE](LICENSE). No upstream project,
third-party code, model or other asset is relicensed.

## Upstream attribution and artifact identification

- [Basaltere](https://github.com/ArminWylin/Basaltere) — reported inference
  engine distribution. The researcher provided the exact local executable
  size and SHA-256, and confirmed the distribution contains LICENSE and
  THIRD_PARTY_LICENSES files. Their contents were not supplied; the exact
  build-to-source mapping and redistribution terms have not been verified.
  The original [Basalt project](https://github.com/jesdga95/basalt)
  describes its own MIT license in its [about documentation](https://github.com/jesdga95/basalt/blob/main/docs/about.md).
  This is not verification of the Basaltere distribution or all its components.
  The reported fork URL was not independently accessible during review.
- [OpenMonoAgent.ai](https://github.com/StartupHakk/OpenMonoAgent.ai) — coding
  agent harness. The researcher reported the source revision
  `82104c51c0e7f83edfd4b329700eecacd816cd8e` and displayed the beginning of
  that revision's LICENSE (GNU AGPL version 3). The upstream [current
  LICENSE](https://github.com/StartupHakk/OpenMonoAgent.ai/blob/main/LICENSE)
  also identifies the AGPLv3. The harness itself is not bundled.
- Qwen — model family as identified in the local configuration. The exact
  local quantized pack is identified by its filename, size and hash in
  [ARTIFACT-PROVENANCE.json](ARTIFACT-PROVENANCE.json). Its upstream
  download location, exact conversion inputs and model-pack licensing are
  not independently established; no model-weight redistribution rights
  are asserted.

Third-party engine binaries, model weights and the trained expert profile
are **not distributed**. Their respective licenses and redistribution
obligations remain separate from this research project's license. Users
must obtain those dependencies from legitimate sources under their own
applicable terms. The project is not an official distribution of any upstream
tool or model.

## Evidence preservation and verification

The 182-file PUB02 archive and research/ tree are preserved byte-for-byte.
The archive SHA-256 and all 181 manifest entries were rechecked. The
artifact fingerprints were supplied from the workstation on December 18
after the benchmark sessions; they were not independently recomputed by
the publication reviewer or proven unchanged since each historical run.
Historical documents, including the tagged baseline, retain their original
pending-release wording. This file clarifies the later decisions without
altering the evidence.

The new [CT replay companion](CT-REPLAY.md) independently grades the four
available archived requests, 36/36 fields, and supports local replay.
It is not the missing historical generator or original benchmark runner.

## Release boundaries

The researcher authorized public publication of the reviewed original
research materials on December 18, 2026. Only the research repository
is in scope. Missing historical runners, exact build/quantization origin,
cache/power comparisons and full browser-level validation remain documented
limitations. Inference reproduction is partial; the application is a
synthetic local prototype, not a production service. No world-record or
comparative-superiority claim is made.
