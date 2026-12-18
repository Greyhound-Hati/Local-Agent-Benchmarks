import copy
import json
import sqlite3
import tempfile
import threading
import urllib.request
import urllib.error
from pathlib import Path

from app import create_server
from ra08_core import compute_financials, tax_cents
from ra09_legacy_projects import ProjectStore as LegacyStore

passed = 0
failed = 0


def check(name, function):
    global passed, failed
    try:
        function()
        passed += 1
        print(f"PASS: {name}", flush=True)
    except Exception as exc:
        failed += 1
        print(f"FAIL: {name}: {type(exc).__name__}: {exc}", flush=True)


with tempfile.TemporaryDirectory(prefix="ra09_") as temp:
    root = Path(temp)
    db = str(root / "legacy.db")
    catalog = root / "catalog.csv"
    requests = root / "requests.csv"

    catalog.write_text(
        "sku,name,available,unit_price_cents\n"
        "PANEL,Wall panel,10,12500\n",
        encoding="utf-8"
    )

    requests.write_text(
        "sku,quantity\nPANEL,2\n",
        encoding="utf-8"
    )

    # Create real RA06-format historical data using the preserved code.
    store = LegacyStore(db)
    try:
        store.create_project("LEGACY", "Historical Bathroom")
        store.save_estimate("LEGACY", str(catalog), str(requests),
                            labor_cents=10000)

        catalog.write_text(
            "sku,name,available,unit_price_cents\n"
            "PANEL,Wall panel,10,15000\n",
            encoding="utf-8"
        )

        store.save_estimate("LEGACY", str(catalog), str(requests),
                            labor_cents=10000)

        legacy_one = store.get_estimate("LEGACY", 1)
        legacy_two = store.get_estimate("LEGACY", 2)

    finally:
        store.close()

    with sqlite3.connect(db) as conn:
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "schema_migrations" not in tables

    print("Legacy RA06 fixture successfully created", flush=True)

    def start():
        server = create_server(
            host="127.0.0.1",
            port=0,
            db_path=db,
            catalog_path=str(catalog)
        )
        threading.Thread(
            target=server.serve_forever, daemon=True
        ).start()
        return server

    server = start()

    def request(path, payload=None, status=200, raw=False):
        url = f"http://127.0.0.1:{server.server_port}{path}"
        data = None if payload is None else json.dumps(payload).encode()

        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                actual = response.status
                body = response.read()
        except urllib.error.HTTPError as exc:
            actual = exc.code
            body = exc.read()

        accepted = status if isinstance(status, tuple) else (status,)
        assert actual in accepted, (
            f"Expected HTTP {status}, got {actual}: {body[:300]!r}"
        )

        return body.decode() if raw else json.loads(body)

    project = "/api/projects/RA09-A"
    customer = "/api/customers/RA09-C"
    orders = {}

    payload = {
        "catalog": [
            {
                "sku": "PANEL",
                "name": "Wall panel",
                "available": 10,
                "unit_price_cents": 12500
            },
            {
                "sku": "TRIM",
                "name": "Trim",
                "available": 10,
                "unit_price_cents": 2750
            }
        ],
        "items": [
            {"sku": "PANEL", "quantity": 3},
            {"sku": "TRIM", "quantity": 4}
        ],
        "labor_cents": 60000,
        "overhead_cents": 10000,
        "discount_cents": 3500
    }

    def migration():
        old = request("/api/projects/LEGACY")

        assert old["stage"] == "draft"

        assert request(
            "/api/projects/LEGACY/estimates?revision=1"
        ) == legacy_one

        assert request(
            "/api/projects/LEGACY/estimates?revision=2"
        ) == legacy_two

        with sqlite3.connect(db) as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM schema_migrations"
            ).fetchone()[0] == 1

    def migration_repeatability():
        for _ in range(3):
            request("/api/projects/LEGACY")

        with sqlite3.connect(db) as conn:
            assert conn.execute(
                "SELECT COUNT(*) FROM schema_migrations"
            ).fetchone()[0] == 1

            assert conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0] == "ok"

    def create_customer():
        request("/api/customers", {
            "customer_id": "RA09-C",
            "name": "Example Customer",
            "email": "example@example.invalid"
        }, status=201)

        assert request(customer)["name"] == "Example Customer"

    def blank_contact_note():
        request(customer + "/contacts", {
            "kind": "phone",
            "value": "555-0100",
            "note": ""
        }, status=201)

        detail = request(customer)
        assert any(
            c["value"] == "555-0100"
            for c in detail["contacts"]
        )

    def link_project():
        request("/api/projects", {
            "project_id": "RA09-A",
            "name": "Guest Bathroom"
        }, status=201)

        request(project + "/customer", {
            "customer_id": "RA09-C"
        })

        assert request(project)["customer_id"] == "RA09-C"

    def reject_invalid_stage():
        request(project + "/stage", {
            "stage": "completed"
        }, status=400)

        assert request(project + "/stage")["stage"] == "draft"

    def quote_project():
        request(project + "/stage", {"stage": "quoted"})
        assert request(project + "/stage")["stage"] == "quoted"

    def save_estimate():
        result = request(project + "/estimates", payload, status=201)
        assert result["revision"] == 1
        assert result["estimate"]["material_cents"] == 48500
        assert result["estimate"]["total_cents"] == 115000

    def approve_project():
        request(project + "/stage", {"stage": "approved"})
        assert request(project + "/stage")["stage"] == "approved"

    def configure_tax():
        request("/api/settings", {
            "key": "tax_bps", "value": "750"
        })

        assert request("/api/settings")["tax_bps"] == 750

        financials = request(project + "/financials")
        assert financials["revenue_cents"] == 115000
        assert financials["tax_cents"] == 8625
        assert financials["total_with_tax_cents"] == 123625

    def tax_rounding():
        assert tax_cents(10, 500) == 1
        assert tax_cents(9, 500) == 0
        assert tax_cents(10001, 750) == 750
        assert tax_cents(0, 750) == 0

    def pending_changes():
        baseline = request(project + "/financials")["revenue_cents"]

        result = request(project + "/change-orders", {
            "description": "Additional shelving",
            "amount_cents": 25000
        }, status=201)

        orders["approved"] = result["change_order_id"]
        assert result["state"] == "pending"

        assert request(project + "/financials")[
            "revenue_cents"
        ] == baseline

    def approve_change():
        request(
            f"/api/change-orders/{orders['approved']}/state",
            {"state": "approved"}
        )

        financials = request(project + "/financials")

        assert financials["revenue_cents"] == 140000
        assert financials["tax_cents"] == 10500
        assert financials["total_with_tax_cents"] == 150500

    def repeat_approval():
        request(
            f"/api/change-orders/{orders['approved']}/state",
            {"state": "approved"},
            status=(200, 400, 409)
        )

        assert request(project + "/financials")[
            "revenue_cents"
        ] == 140000

    def reject_change():
        result = request(project + "/change-orders", {
            "description": "Optional accessory",
            "amount_cents": 30000
        }, status=201)

        request(
            f"/api/change-orders/{result['change_order_id']}/state",
            {"state": "rejected"}
        )

        assert request(project + "/financials")[
            "revenue_cents"
        ] == 140000

    def preserve_original_estimate():
        original = request(project + "/estimates?revision=1")
        assert original["total_cents"] == 115000

    def package_round_trip():
        package = {
            "package_id": "RA09-PKG",
            "name": "Accessible Shower",
            "package_type": "tub_to_shower",
            "material_cents": 12500,
            "labor_cents": 20000,
            "items": [{
                "sku": "PANEL",
                "name": "Wall panel",
                "quantity": 1,
                "unit_price_cents": 12500
            }]
        }

        request("/api/packages", package, status=201)

        packages = request("/api/packages")["packages"]
        assert any(
            p["package_id"] == "RA09-PKG"
            and p["material_cents"] == 12500
            for p in packages
        )

    def invalid_package():
        invalid = {
            "package_id": "INVALID",
            "name": "Invalid Package",
            "package_type": "unsupported",
            "items": []
        }

        request("/api/packages", invalid, status=400)

        assert all(
            p["package_id"] != "INVALID"
            for p in request("/api/packages")["packages"]
        )

    def customer_proposal():
        html = request(project + "/proposal?revision=1", raw=True)
        assert "Example Customer" in html
        assert "Guest Bathroom" in html
        assert "$1150.00" in html
        assert "$1236.25" in html

        lower = html.lower()
        assert "gross profit" not in lower
        assert "margin_bps" not in lower
        assert "direct_cost_cents" not in lower

    def profit_arithmetic():
        result = compute_financials(100000, 40000, 5000, 750)

        assert result["revenue_cents"] == 95000
        assert result["gross_profit_cents"] == 55000
        assert result["tax_cents"] == 7125
        assert result["margin_bps"] == 5789

    def loss_reporting():
        result = compute_financials(100000, 120000, 0, 0)

        assert result["gross_profit_cents"] == -20000, (
            f"Expected a 20000-cent loss; got {result}"
        )

        assert result["margin_bps"] == -2000

    def zero_revenue():
        result = compute_financials(0, 0, 0, 750)
        assert result["margin_bps"] == 0
        assert result["tax_cents"] == 0

    def persistence():
        global server

        server.shutdown()
        server.server_close()
        server = start()

        assert request(project)["customer_id"] == "RA09-C"
        assert request(project)["stage"] == "approved"

        assert request(project + "/financials")[
            "revenue_cents"
        ] == 140000

        assert request(
            "/api/projects/LEGACY/estimates?revision=1"
        ) == legacy_one

    tests = [
        ("Genuine RA06 database migration", migration),
        ("Repeatable migration and database integrity", migration_repeatability),
        ("Customer creation", create_customer),
        ("Blank contact note", blank_contact_note),
        ("Customer-project association", link_project),
        ("Invalid lifecycle transition rejected", reject_invalid_stage),
        ("Quote lifecycle transition", quote_project),
        ("Exact estimate arithmetic", save_estimate),
        ("Project approval", approve_project),
        ("Tax configuration and financial summary", configure_tax),
        ("Half-cent tax rounding", tax_rounding),
        ("Pending change order excluded", pending_changes),
        ("Approved change order included", approve_change),
        ("Repeated approval cannot double-count", repeat_approval),
        ("Rejected change order excluded", reject_change),
        ("Original estimate preserved", preserve_original_estimate),
        ("Service package persistence", package_round_trip),
        ("Invalid package rejected atomically", invalid_package),
        ("Customer proposal totals and privacy", customer_proposal),
        ("Positive-profit arithmetic", profit_arithmetic),
        ("Negative-profit reporting", loss_reporting),
        ("Zero-revenue arithmetic", zero_revenue),
        ("Persistence after server restart", persistence)
    ]

    try:
        for name, function in tests:
            check(name, function)
    finally:
        server.shutdown()
        server.server_close()

print(f"\nRA09 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
