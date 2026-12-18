import json
import subprocess
import sys
import tempfile
from pathlib import Path

from quote import build_quote

CH = "sku,name,available,unit_price_cents\n"
RH = "sku,quantity\n"

passed = 0
failed = 0

def check(name, fn):
    global passed, failed
    try:
        fn()
        print(f"PASS: {name}")
        passed += 1
    except Exception as exc:
        print(f"FAIL: {name}: {type(exc).__name__}: {exc}")
        failed += 1

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    catalog = root / "catalog.csv"
    requests = root / "requests.csv"

    def prepare(c, r):
        catalog.write_text(c, encoding="utf-8")
        requests.write_text(r, encoding="utf-8")

    def valid(c, r, expected):
        prepare(c, r)
        assert build_quote(catalog, requests) == expected

    def invalid(c, r):
        prepare(c, r)
        try:
            build_quote(catalog, requests)
        except ValueError:
            return
        raise AssertionError("Expected ValueError")

    good_catalog = CH + "X,Panel,4,1250\n"
    good_requests = RH + "X,2\n"

    check("empty request", lambda: valid(
        good_catalog, RH,
        {"items": [], "total_cost_cents": 0,
         "all_available": True}
    ))

    expected = {
        "items": [{
            "sku": "X", "name": "Panel",
            "quantity": 5, "available": 4,
            "shortage": 1, "unit_price_cents": 1250,
            "line_total_cents": 6250
        }],
        "total_cost_cents": 6250,
        "all_available": False
    }

    check("combined requests and shortage", lambda: valid(
        good_catalog, RH + "X,2\nX,3\n", expected
    ))

    for name, c, r in [
        ("duplicate catalog SKU",
         good_catalog + "X,Other,2,500\n", good_requests),
        ("unknown SKU", good_catalog, RH + "Y,1\n"),
        ("negative inventory", CH + "X,Panel,-1,50\n", good_requests),
        ("negative price", CH + "X,Panel,4,-50\n", good_requests),
        ("noninteger price", CH + "X,Panel,4,1.5\n", good_requests),
        ("zero quantity", good_catalog, RH + "X,0\n"),
        ("negative quantity", good_catalog, RH + "X,-2\n"),
        ("missing header", "sku,name,available\nX,Panel,4\n", good_requests),
        ("empty SKU", CH + ",Panel,4,50\n", good_requests),
        ("empty name", CH + "X,,4,50\n", good_requests),
        ("short catalog row", CH + "X,Panel,4\n", good_requests),
        ("short request row", good_catalog, RH + "X\n")
    ]:
        check(name, lambda c=c, r=r: invalid(c, r))

    def cli_success():
        prepare(good_catalog, good_requests)
        p = subprocess.run(
            [sys.executable, "quote.py", str(catalog), str(requests)],
            capture_output=True, text=True, timeout=10
        )
        assert p.returncode == 0
        result = json.loads(p.stdout)
        assert result["total_cost_cents"] == 2500
        assert result["all_available"] is True

    def cli_invalid():
        prepare(good_catalog, RH + "Y,1\n")
        p = subprocess.run(
            [sys.executable, "quote.py", str(catalog), str(requests)],
            capture_output=True, text=True, timeout=10
        )
        assert p.returncode == 2
        assert p.stderr.strip()
        assert not p.stdout.strip()

    check("CLI success", cli_success)
    check("CLI invalid input", cli_invalid)

print(f"\nRA02 ACCEPTANCE: {passed}/{passed + failed} passed")
sys.exit(1 if failed else 0)
