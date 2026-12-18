# CT replay and independent grading

**New publication companion, added after the frozen 16 GB prerelease.** This is not the original CT benchmark generator or historical runner. It derives the expected nine answers directly from the four original archived synthetic documents and grades the saved responses or new responses to the same request bodies.

## Verify the archived answers without an inference server

From the repository root, with Python 3.12:

```sh
python replay_ct.py
```

Expected result on the supplied fixtures: **36/36 fields, all exact JSON checks true**. The script checks the five authoritative references, combined OMEGA deliveries and their total cost, and the largest SIGMA revision. Exact JSON key sets and value types are checked. This offline mode does not rerun inference or change the frozen tree.

## Replay on your own workstation

Start a compatible model with the corresponding context configuration locally, observing memory guardrails and recording the complete settings and available RAM. Then request one fixture at a time, using an unused result directory outside `research/`:

```sh
python replay_ct.py --tests CT05 --live --output ct05-new-run
```

The default endpoint is `http://127.0.0.1:8080/v1/chat/completions`. The script accepts only an explicitly local HTTP endpoint. If your server requires a key, provide it in the process environment as `BENCHMARK_API_KEY`; never commit or paste an actual key. It submits the archived request body unchanged, records raw responses, usage, timings and measured elapsed time, and refuses to overwrite the output directory. Restart or independently clear the inference cache between cold runs and record the actual cached-token counter: the runner does not manage cache state, model allocation, engine startup or hardware telemetry.

## Verification of this companion

- Offline grading: all four fixtures, 36/36, exact JSON keys/types accepted.
- Python syntax compilation: passed.
- Mock loopback HTTP test: exact request bytes and synthetic test key received; returned archived CT03 response graded 9/9, result persisted without the key; repeat attempt refused to overwrite the existing output directory.
- **Live GPU inference was not rerun in publication review.** The mock server only verifies the request/response path. This adds a reproducer for the available CT requests, not the absent ST/VR/KV/PF/CP historical runners, missing CT ladder entries or original document generator.

The original 182-file archive, baseline release, and [historical reproduction guide](research/REPRODUCE.md) are unchanged.
