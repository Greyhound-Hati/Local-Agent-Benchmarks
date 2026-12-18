# Roadmap

Planned next steps (not yet done; nothing here is committed):

1. **Resolve licensing** — verify upstream licenses and establish redistribution rights for any third-party material proposed for inclusion. No license for the original research code has been selected.
2. **Supply missing benchmark scripts** — add the ST/VR/KV/PF/CP/CT harness scripts so
   more of `results/` is reproducible (see `LIMITATIONS.md`).
3. **Close evidence gaps** — re-run or document CT08/CT09 and other missing ladder
   steps; grade or explicitly drop the ungraded "reasoning" cells.
4. **Investigate AG-ST03 failures** — determine why both tasks failed at 655360 context
   and whether correct tool calls can be sustained at that pressure.
5. **Cross-platform portability** — generalize the Windows-only memory query in the
   AG-ST scripts if Linux reproduction becomes a goal.
6. **Version pinning** — attach primary evidence for reported Basaltere/engine/model build identifiers (OpenMono source revision is now supplied), so results can be tied to reproducible builds.
7. **Human review pass** — expert profile and third-party-derived assets require human
   sign-off before publication (see `RELEASE-REVIEW.md`).
8. Controlled prefix-cache reuse comparisons (0–98%), measured PCIe traffic and wall power, followed by matched 32 GB runs.
