#!/usr/bin/env python3
"""Replay archived synthetic CT requests, or independently grade saved answers.

New publication companion, not the historical benchmark source. Standard library
only. Live mode posts only to a loopback OpenAI-compatible server; it never
starts an engine or changes its settings.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def expected_answers(document):
    keys = ("ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO")
    expected = {}
    for key in keys:
        values = re.findall(r"VERIFIED REGISTER: " + key + r" has reference (REF-\d+)\.", document)
        if len(values) != 1:
            raise ValueError(f"{key}: expected one authoritative reference")
        expected[key] = values[0]
    deliveries = [(int(q), int(p)) for q, p in re.findall(
        r"^ORDER OMEGA(?: additional delivery)?: (\d+) units at (\d+) dollars each\.",
        document, re.M)]
    if len(deliveries) != 2:
        raise ValueError("Expected exactly two OMEGA deliveries")
    expected["OMEGA_QUANTITY"] = sum(q for q, _ in deliveries)
    expected["OMEGA_TOTAL"] = sum(q * p for q, p in deliveries)
    revisions = [(int(r), int(b)) for r, b in re.findall(
        r"^CONTRACT SIGMA revision (\d+): approved budget (\d+) dollars\.",
        document, re.M)]
    if len(revisions) != 2 or len({r for r, _ in revisions}) != 2:
        raise ValueError("Expected two distinct SIGMA revisions")
    expected["SIGMA_REVISION"], expected["SIGMA_BUDGET"] = max(revisions)
    return expected


def grade(response, expected):
    try:
        actual = json.loads(response["choices"][0]["message"]["content"])
        if not isinstance(actual, dict):
            raise ValueError("Expected a JSON object")
        exact_keys = set(actual) == set(expected)
    except (KeyError, IndexError, ValueError, TypeError):
        actual = {}
        exact_keys = False
    checks = {k: type(actual.get(k)) is type(v) and actual[k] == v
              for k, v in expected.items()}
    return {"correct": sum(checks.values()), "total": len(checks),
            "exact_keys": exact_keys, "fields": checks,
            "passed": exact_keys and all(checks.values())}


def fixtures(root, ids):
    for test in ids:
        matches = sorted((root / "extended-context-16gb").glob(test + "-*"))
        if len(matches) != 1 or not matches[0].is_dir():
            raise ValueError(f"{test}: expected one fixture directory, got {len(matches)}")
        yield matches[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--research-root", type=Path,
                   default=Path(__file__).resolve().parent / "research")
    p.add_argument("--tests", nargs="+", choices=["CT03", "CT05", "CT07", "CT11"],
                   default=["CT03", "CT05", "CT07", "CT11"])
    p.add_argument("--live", action="store_true", help="POST archived requests to local inference server")
    p.add_argument("--endpoint", default="http://127.0.0.1:8080/v1/chat/completions")
    p.add_argument("--timeout", type=float, default=900)
    p.add_argument("--output", type=Path, help="Required for live mode; new output directory")
    args = p.parse_args()
    root = args.research_root.resolve()
    if args.live:
        endpoint = urllib.parse.urlsplit(args.endpoint)
        if (endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1"
                or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment
                or endpoint.path != "/v1/chat/completions"):
            p.error("Live endpoint must use http://127.0.0.1:<port>/v1/chat/completions")
        if not args.output:
            p.error("--live requires --output")
        out = args.output.resolve()
        if out == root or root in out.parents:
            p.error("Choose an output directory outside the frozen research tree")
        out.mkdir(parents=True, exist_ok=False)
        # Explicitly disable proxy and redirect handling for the local request.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    results = []
    for folder in fixtures(root, args.tests):
        document = (folder / "document.txt").read_text(encoding="utf-8-sig")
        expected = expected_answers(document)
        req_bytes = (folder / "request.json").read_bytes()
        start = time.monotonic()
        if args.live:
            headers = {"Content-Type": "application/json"}
            key = os.environ.get("BENCHMARK_API_KEY")
            if key:
                headers["Authorization"] = "Bearer " + key
            req = urllib.request.Request(args.endpoint, req_bytes, headers, method="POST")
            # Never print the Authorization header or persist it.
            with opener.open(req, timeout=args.timeout) as reply:
                raw = reply.read()
            response = json.loads(raw)
            (out / (folder.name + "-response.json")).write_bytes(raw)
        else:
            response = load(folder / "response.json")
        result = {"fixture": folder.name, "mode": "live" if args.live else "archived-response",
                  "request_sha256": hashlib.sha256(req_bytes).hexdigest(),
                  "grade": grade(response, expected), "usage": response.get("usage"),
                  "timings": response.get("timings")}
        if args.live:
            result["elapsed_seconds"] = round(time.monotonic() - start, 3)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    summary = {"recorded_utc": datetime.now(timezone.utc).isoformat(),
               "correct": sum(r["grade"]["correct"] for r in results),
               "total": sum(r["grade"]["total"] for r in results),
               "all_passed": all(r["grade"]["passed"] for r in results), "results": results}
    if args.live:
        (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['correct']}/{summary['total']} fields; all exact JSON checks: {summary['all_passed']}")
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
