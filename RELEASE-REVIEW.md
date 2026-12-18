# Publication review — historical review record

**Publication update (December 18, 2026):** the researcher approved public publication of original research materials and selected MIT licensing. The workstation-reported engine/model/profile SHA-256 fingerprints are in [ARTIFACT-PROVENANCE.json](ARTIFACT-PROVENANCE.json). The new [CT replay companion](CT-REPLAY.md) independently grades the available archived requests and supports local replay; no new GPU inference was run. The review below is preserved for its evidence and reflects the status at the original review stage. See [publication notes](PUBLICATION-NOTES.md) for current scope and unresolved upstream provenance.

## PUB02 independent validation

Application tests were rerun on the publication review system using Python
3.12.16 and Node.js 24.24.0, against temporary synthetic databases.

| Check | Observed |
|---|---:|
| Full unit/integration suite, including RA14 | 163/163 |
| RA14 frontend regression suite, original RA13 JavaScript | 3/5 (2 failures) |
| RA14 frontend regression suite, repaired JavaScript | 5/5 |
| JavaScript syntax | Pass |
| AE01 acceptance | 11/11 |
| RA02 acceptance | 16/16 |
| RA03 acceptance | 11/11 |
| RA07 acceptance | 16/16 |
| RA09 acceptance | 21/23 (known legacy migration-count assertions) |
| RA11 acceptance | 11/11 |
| RA13 acceptance | 20/20 |
| RA05 stress suite | 11046/11046 |

Stress runtime in the review environment: 10.18 seconds, not comparable to
the workstation's historical development/inference measurements.
No actual browser interaction was automated in this review. The RA14
tests exercise real JavaScript with a Node DOM stub and live HTTP API.

## Historical PUB01 review

The original candidate ZIP contained 157 files. All 158 RA13 application
unit tests passed in a separate extracted copy. The RA13 grader initially
scored 0/20 because its synthetic legacy DB was not colocated with the
grader. Copying the identical supplied fixture into application/ recovered
20/20, without modifying grader logic. This was a packaging correction,
not a model implementation repair. The fixture passed SQLite integrity_check.
Historical RA09 migration-count failures were retained, not changed.

## PUB02 additions

- Four original CT fixture sets (CT03, CT05, CT07, CT11), including raw
  synthetic documents, requests, responses and source summaries. Summaries
  are byte-identical to the existing archived summaries. All four record
  counts and prompt-token usage counts match. All nine reported answer
  fields in each response were independently checked against the document
  (36/36 total), without rerunning inference.
- Exact supplied RA14 requirements, final report, frontend test and repaired
  JavaScript; original pre-repair JavaScript preserved in case-studies/RA14/.
  The original script reproduces two regression test failures; the repaired
  script passes all five. No acceptance grader, existing test, database
  migration, backend, or operating-instruction file was changed.
- Supplied OpenMono source revision and engine executable metadata, which
  does not establish exact Basaltere engine version (the version fields are
  null). Model and engine hashes are still missing.
- Updated reproduction and limitations documentation; regenerated hashes.

The configuration templates use portable model/profile placeholders. The
trained expert profile, third-party engine binaries and model weights are
not included. A text scan found no private IPs, workstation paths, personal
names or credential-like values; email-shaped values were synthetic
example.invalid test addresses. Both copies of the DB are synthetic test
fixtures. Pattern scanning is not a comprehensive privacy guarantee.

## Outstanding before public release

1. Select an explicit license for the original research material and verify
   the rights to include any third-party material. Do not redistribute model
   weights, engine binaries or the trained profile without appropriate rights.
2. Confirm engine/model identifiers and hashes. The OpenMono source revision
   is now documented. The original ST/VR/KV/PF/CP/CT runners are still absent;
   the package supports partial inference reproduction only.
3. Obtain approval for public release. Use a new repository, separate from
   the existing website repository. Nothing has been published or uploaded to GitHub.

No world record, power-efficiency, or production-readiness claims are made.
