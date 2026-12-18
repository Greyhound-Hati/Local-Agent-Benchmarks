import copy
import csv
import io
import json
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path

from app import create_server

passed = 0
failed = 0

with tempfile.TemporaryDirectory(prefix="ra07_") as temp:
    db = str(Path(temp) / "acceptance.db")
    catalog = str(Path(__file__).parent / "sample_catalog.csv")

    def start():
        server = create_server(
            host="127.0.0.1",
            port=0,
            db_path=db,
            catalog_path=catalog
        )
        threading.Thread(
            target=server.serve_forever,
            daemon=True
        ).start()
        return server

    server = start()

    def request(path, payload=None, status=200, raw=False):
        url = f"http://127.0.0.1:{server.server_port}{path}"

        data = None if payload is None else json.dumps(payload).encode()

        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                actual = response.status
                body = response.read()
        except urllib.error.HTTPError as exc:
            actual = exc.code
            body = exc.read()

        assert actual == status, (
            f"Expected HTTP {status}, got {actual}: "
            f"{body[:300]!r}"
        )

        return body.decode() if raw else json.loads(body)

    def check(name, function):
        global passed, failed
        try:
            function()
            passed += 1
            print(f"PASS: {name}", flush=True)
        except Exception as exc:
            failed += 1
            print(f"FAIL: {name}: {type(exc).__name__}: {exc}", flush=True)

    project = "/api/projects/RA07-A"
    estimates = project + "/estimates"

    payload = {
        "catalog": [
            {
                "sku": "PANEL",
                "name": "Shower wall panel",
                "available": 2,
                "unit_price_cents": 12500
            },
            {
                "sku": "TRIM",
                "name": "Trim kit",
                "available": 10,
                "unit_price_cents": 2750
            }
        ],
        "items": [
            {"sku": "PANEL", "quantity": 2},
            {"sku": "PANEL", "quantity": 1},
            {"sku": "TRIM", "quantity": 4}
        ],
        "labor_cents": 60000,
        "overhead_cents": 10000,
        "discount_cents": 3500
    }

    # Materials: 3*12500 + 4*2750 = 48500
    # Total: 48500 + 60000 + 10000 - 3500 = 115000

    def health():
        assert request("/api/health")["status"] == "ok"

    def catalog_read():
        assert len(request("/api/catalog")["items"]) > 0

    def create_project():
        result = request(
            "/api/projects",
            {"project_id": "RA07-A", "name": "Bathroom Remodel"},
            status=201
        )
        assert result["project_id"] == "RA07-A"

    def duplicate_project():
        request(
            "/api/projects",
            {"project_id": "RA07-A", "name": "Duplicate"},
            status=400
        )

    def project_listing():
        projects = request("/api/projects")["projects"]
        assert any(p["project_id"] == "RA07-A" for p in projects)

    def first_estimate():
        result = request(estimates, payload, status=201)
        assert result["revision"] == 1
        assert result["estimate"]["material_cents"] == 48500
        assert result["estimate"]["total_cents"] == 115000

    def invalid_quantities():
        before = request(project)["revisions"]

        for quantity in (0, -1, 1.5, True):
            invalid = copy.deepcopy(payload)
            invalid["items"][0]["quantity"] = quantity
            request(estimates, invalid, status=400)

        after = request(project)["revisions"]
        assert before == after

    def invalid_discount():
        invalid = copy.deepcopy(payload)
        invalid["discount_cents"] = 999999999
        before = request(project)["revisions"]
        request(estimates, invalid, status=400)
        assert request(project)["revisions"] == before

    def historical_revision():
        updated = copy.deepcopy(payload)
        updated["catalog"][0]["unit_price_cents"] = 15000

        result = request(estimates, updated, status=201)

        assert result["revision"] == 2
        assert result["estimate"]["total_cents"] == 122500

        old = request(estimates + "?revision=1")
        latest = request(estimates)

        assert old["total_cents"] == 115000
        assert latest["total_cents"] == 122500

    def revision_listing():
        revisions = request(project)["revisions"]
        assert [r["revision"] for r in revisions] == [2, 1]

    def export_csv():
        result = request(
            estimates + "/1/export.csv",
            raw=True
        )
        rows = list(csv.DictReader(io.StringIO(result)))
        assert len(rows) == 2

        items = {row["sku"]: row for row in rows}
        assert int(items["PANEL"]["quantity"]) == 3
        assert int(items["TRIM"]["quantity"]) == 4

    def report():
        result = request("/api/report")
        assert isinstance(result, dict)
        assert result
        print("Report:", json.dumps(result), flush=True)

    def independent_project():
        request(
            "/api/projects",
            {"project_id": "RA07-B", "name": "Second Remodel"},
            status=201
        )
        result = request(
            "/api/projects/RA07-B/estimates",
            payload,
            status=201
        )
        assert result["revision"] == 1
        assert len(request(project)["revisions"]) == 2

    def frontend():
        html = request("/", raw=True)
        assert "<html" in html.lower()
        assert len(request("/app.js", raw=True)) > 100
        assert len(request("/style.css", raw=True)) > 100

    def persistence():
        global server
        server.shutdown()
        server.server_close()
        server = start()

        assert request(estimates + "?revision=1")["total_cents"] == 115000
        assert request(estimates)["total_cents"] == 122500

    def project_with_spaces():
        request(
            "/api/projects",
            {"project_id": "Bath 101", "name": "Guest Bathroom"},
            status=201
        )
        request("/api/projects/Bath%20101")

    tests = [
        ("Health endpoint", health),
        ("Catalog availability", catalog_read),
        ("Project creation", create_project),
        ("Duplicate project rejection", duplicate_project),
        ("Project listing", project_listing),
        ("Exact arithmetic and duplicate SKU combining", first_estimate),
        ("Invalid quantities and atomic rejection", invalid_quantities),
        ("Excessive discount and atomic rejection", invalid_discount),
        ("Historical revision immutability", historical_revision),
        ("Revision history ordering", revision_listing),
        ("Historical CSV export", export_csv),
        ("Report endpoint", report),
        ("Independent project revision numbering", independent_project),
        ("Frontend asset delivery", frontend),
        ("Persistence after server restart", persistence),
        ("Project identifier containing spaces", project_with_spaces)
    ]

    try:
        for name, function in tests:
            check(name, function)
    finally:
        server.shutdown()
        server.server_close()

print(f"\nRA07 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
