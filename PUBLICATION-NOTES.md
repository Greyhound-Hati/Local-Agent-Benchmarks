# Publication and licensing notes

MIT licensing for the original research code and documentation was approved
by Jesse Walden on December 18, 2026. It applies only to original material the
researcher has rights to license. See [LICENSE](LICENSE). No upstream project,
third-party code, model or other asset is relicensed.

## Upstream attribution

- [Basaltere](https://github.com/ArminWylin/Basaltere) — reported inference
  engine distribution. Exact release license and engine build have not been
  independently confirmed. The original [Basalt project](https://github.com/jesdga95/basalt)
  describes itself as MIT-licensed in its
  [about documentation](https://github.com/jesdga95/basalt/blob/main/docs/about.md);
  that is not verification of the Basaltere fork or all of its components.
- [OpenMonoAgent.ai](https://github.com/StartupHakk/OpenMonoAgent.ai) —
  coding-agent harness. The upstream project identifies itself as GNU AGPLv3;
  the license of the exact reported revision was not independently retrieved.
- Qwen — model family used by the local inference setup. No model-weight
  redistribution rights are asserted.

Third-party engine binaries, model weights and the trained expert profile are
not included. Their individual license and redistribution obligations are
separate from this research project's license.

## Evidence preservation

The 182-file PUB02 archive and research/ tree are preserved byte-for-byte.
Historical documentation within that snapshot may describe its former
unpublished status and pending license decision; this file records the later
licensing decision without altering the evidence.

## Release boundaries

This repository is still private pending public-release approval.
Exact engine and model identifiers/hashes and several original benchmark
runners remain outstanding. Inference reproduction is partial. Browser-level
validation and controlled 32 GB, cache-reuse and power comparisons are future
work. The contractor-management application is a synthetic local research
prototype, not a production service.
