import json
import shutil
import sqlite3
import tempfile
import threading
import urllib.request
import urllib.error
from contextlib import closing
from pathlib import Path

from projects import ProjectStore
from app import create_server

ROOT = Path(__file__).resolve().parent
LEGACY = ROOT / "ra13_legacy_fixture.db"

passed = 0
failed = 0

REPORT_FIELDS = {
    "project_id",
    "revision",
    "revenue_cents",
    "estimated_direct_cost_cents",
    "actual_cost_cents",
    "cost_variance_cents",
    "actual_gross_profit_cents",
    "actual_margin_bps",
    "total_with_tax_cents",
    "payments_received_cents",
    "balance_due_cents",
}


def dump(db):
    with closing(sqlite3.connect(str(db))) as conn:
        return "\n".join(conn.iterdump())


def legacy_rows(db):
    result = {}

    with closing(sqlite3.connect(str(db))) as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()

        for (name,) in tables:
            if name.startswith("sqlite_") or name == "schema_migrations":
                continue

            quoted = '"' + name.replace('"', '""') + '"'
            rows = conn.execute("SELECT * FROM " + quoted).fetchall()
            result[name] = sorted(rows, key=repr)

    return result


def rejects(function):
    try:
        function()
    except (ValueError, KeyError):
        return

    raise AssertionError("Invalid operation was accepted")


def expense(store, pid="A", ref="EXP-001", category="materials",
            description="Panels", date="2026-12-17", amount=4000):
    return store.record_expense(
        pid, ref, category, description, date, amount
    )


def payment(store, pid="A", ref="PAY-001",
            description="Deposit", date="2026-12-17", amount=10000):
    return store.record_payment(
        pid, ref, description, date, amount
    )


def check(name, function, open_store=True):
    global passed, failed

    try:
        with tempfile.TemporaryDirectory(prefix="ra13_") as directory:
            root = Path(directory)
            db = root / "test.db"
            shutil.copy2(LEGACY, db)

            if open_store:
                store = ProjectStore(str(db))

                try:
                    function(store, db, root)
                finally:
                    store.close()
            else:
                function(None, db, root)

        passed += 1
        print(f"PASS: {name}", flush=True)

    except Exception as exc:
        failed += 1
        print(
            f"FAIL: {name}: {type(exc).__name__}: {exc}",
            flush=True
        )


def migration(store, db, root):
    before = legacy_rows(db)

    with closing(sqlite3.connect(str(db))) as conn:
        old_count = conn.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]

    assert old_count == 1

    for _ in range(3):
        migrated = ProjectStore(str(db))
        migrated.close()

    after = legacy_rows(db)

    for name, rows in before.items():
        assert after[name] == rows, f"Legacy table changed: {name}"

    with closing(sqlite3.connect(str(db))) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]

        assert count == 2
        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"

    snapshot = dump(db)
    reopened = ProjectStore(str(db))
    reopened.close()
    assert dump(db) == snapshot


def empty_ledgers(store, db, root):
    report = store.get_job_cost_report("A")

    assert set(report) == REPORT_FIELDS
    assert report["revision"] == 2
    assert report["revenue_cents"] == 15500
    assert report["estimated_direct_cost_cents"] == 13000
    assert report["actual_cost_cents"] == 0
    assert report["cost_variance_cents"] == 13000
    assert report["actual_gross_profit_cents"] == 15500
    assert report["actual_margin_bps"] == 10000
    assert report["total_with_tax_cents"] == 16779
    assert report["payments_received_cents"] == 0
    assert report["balance_due_cents"] == 16779


def profit(store, db, root):
    expense(store)
    expense(store, ref="EXP-002", category="labor", amount=2000)
    expense(store, ref="EXP-003", category="subcontractors", amount=1000)
    expense(store, ref="EXP-004", category="other", amount=500)
    payment(store)

    expected = {
        "project_id": "A",
        "revision": 2,
        "revenue_cents": 15500,
        "estimated_direct_cost_cents": 13000,
        "actual_cost_cents": 7500,
        "cost_variance_cents": 5500,
        "actual_gross_profit_cents": 8000,
        "actual_margin_bps": 5161,
        "total_with_tax_cents": 16779,
        "payments_received_cents": 10000,
        "balance_due_cents": 6779,
    }

    actual = store.get_job_cost_report("A")
    assert actual == expected, actual


def loss_and_overpayment(store, db, root):
    expense(store, pid="B", amount=10000)
    payment(store, pid="B", amount=8000)

    expected = {
        "project_id": "B",
        "revision": 1,
        "revenue_cents": 7000,
        "estimated_direct_cost_cents": 9000,
        "actual_cost_cents": 10000,
        "cost_variance_cents": -1000,
        "actual_gross_profit_cents": -3000,
        "actual_margin_bps": -4286,
        "total_with_tax_cents": 7578,
        "payments_received_cents": 8000,
        "balance_due_cents": -422,
    }

    actual = store.get_job_cost_report("B")
    assert actual == expected, actual


def zero_revenue(store, db, root):
    catalog = ROOT / "ra13_catalog.csv"
    requests = ROOT / "ra13_requests.csv"

    store.create_project("ZERO", "Zero revenue")
    store.save_estimate(
        "ZERO", str(catalog), str(requests),
        discount_cents=5000
    )

    expense(store, pid="ZERO", amount=100)

    report = store.get_job_cost_report("ZERO")

    assert report["revenue_cents"] == 0
    assert report["actual_gross_profit_cents"] == -100
    assert report["actual_margin_bps"] == 0


def expense_repeat(store, db, root):
    expense(store)
    before = dump(db)

    expense(store)

    assert dump(db) == before
    assert len(store.list_expenses("A")) == 1


def payment_repeat(store, db, root):
    payment(store)
    before = dump(db)

    payment(store)

    assert dump(db) == before
    assert len(store.list_payments("A")) == 1


def expense_conflict(store, db, root):
    expense(store)
    before = dump(db)

    for fields in (
        {"date": "2026-12-18"},
        {"amount": 4001},
        {"description": "Changed description"},
        {"category": "labor"},
    ):
        rejects(lambda: expense(store, **fields))
        assert dump(db) == before


def payment_conflict(store, db, root):
    payment(store)
    before = dump(db)

    for fields in (
        {"date": "2026-12-18"},
        {"amount": 10001},
        {"description": "Changed description"},
    ):
        rejects(lambda: payment(store, **fields))
        assert dump(db) == before


def invalid_amounts(store, db, root):
    before = dump(db)

    for value in (0, -1, 1.5, "100", True, None):
        rejects(lambda: expense(store, amount=value))
        rejects(lambda: payment(store, amount=value))
        assert dump(db) == before


def invalid_dates(store, db, root):
    before = dump(db)

    for value in (
        "2026-02-30",
        "2026-13-01",
        "2026-00-10",
        "not-a-date",
        "",
        None,
    ):
        rejects(lambda: expense(store, date=value))
        rejects(lambda: payment(store, date=value))
        assert dump(db) == before


def invalid_category(store, db, root):
    before = dump(db)

    for value in ("equipment", "material", "unknown", ""):
        rejects(lambda: expense(store, category=value))
        assert dump(db) == before


def invalid_text(store, db, root):
    before = dump(db)

    rejects(lambda: expense(store, ref=""))
    rejects(lambda: expense(store, description=""))
    rejects(lambda: payment(store, ref=""))
    rejects(lambda: payment(store, description=""))

    assert dump(db) == before


def unknown_project(store, db, root):
    before = dump(db)

    rejects(lambda: expense(store, pid="MISSING"))
    rejects(lambda: payment(store, pid="MISSING"))
    rejects(lambda: store.get_job_cost_report("MISSING"))

    assert dump(db) == before


def no_estimate(store, db, root):
    before = dump(db)
    rejects(lambda: store.get_job_cost_report("C"))
    assert dump(db) == before


def isolation(store, db, root):
    expense(store, pid="A", amount=1000)
    expense(store, pid="B", amount=2000)

    payment(store, pid="A", amount=300)
    payment(store, pid="B", amount=400)

    a = store.get_job_cost_report("A")
    b = store.get_job_cost_report("B")

    assert a["actual_cost_cents"] == 1000
    assert b["actual_cost_cents"] == 2000
    assert a["payments_received_cents"] == 300
    assert b["payments_received_cents"] == 400


def persistence(store, db, root):
    expense(store)
    payment(store)

    expected = store.get_job_cost_report("A")

    reopened = ProjectStore(str(db))

    try:
        assert reopened.get_job_cost_report("A") == expected
        assert len(reopened.list_expenses("A")) == 1
        assert len(reopened.list_payments("A")) == 1
    finally:
        reopened.close()


def read_only(store, db, root):
    expense(store)
    payment(store)

    before = dump(db)

    for _ in range(3):
        store.get_job_cost_report("A")
        store.list_expenses("A")
        store.list_payments("A")

    assert dump(db) == before


def history(store, db, root):
    before = legacy_rows(db)

    expense(store)
    payment(store)
    store.get_job_cost_report("A")

    after = legacy_rows(db)

    for name, rows in before.items():
        if name not in ("expenses", "payments"):
            assert after[name] == rows, f"Historical data changed: {name}"


def http_integration(store, db, root):
    server = create_server(
        host="127.0.0.1",
        port=0,
        db_path=str(db),
        catalog_path=str(ROOT / "ra13_catalog.csv")
    )

    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True
    )
    thread.start()

    base = f"http://127.0.0.1:{server.server_address[1]}"

    def request(method, path, body=None):
        data = None if body is None else json.dumps(body).encode()

        req = urllib.request.Request(
            base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, json.load(response)

        except urllib.error.HTTPError as exc:
            return exc.code, json.load(exc)

    try:
        path = "/api/projects/Bath%20101"

        entry = {
            "txn_ref": "HTTP-EXP",
            "category": "subcontractors",
            "description": "Installation",
            "txn_date": "2026-12-17",
            "amount_cents": 1000,
        }

        assert request("POST", path + "/expenses", entry)[0] == 201
        assert request("POST", path + "/expenses", entry)[0] == 200

        changed = dict(entry, txn_date="2026-12-18")

        assert request("POST", path + "/expenses", changed)[0] == 400

        pay = {
            "txn_ref": "HTTP-PAY",
            "description": "Deposit",
            "txn_date": "2026-12-17",
            "amount_cents": 2000,
        }

        assert request("POST", path + "/payments", pay)[0] == 201
        assert request("POST", path + "/payments", pay)[0] == 200

        changed_pay = dict(pay, txn_date="2026-12-18")

        assert request("POST", path + "/payments", changed_pay)[0] == 400

        status, report = request("GET", path + "/job-cost-report")

        assert status == 200
        assert set(report) == REPORT_FIELDS
        assert report["project_id"] == "Bath 101"
        assert report["actual_cost_cents"] == 1000
        assert report["estimated_direct_cost_cents"] == 5000
        assert report["actual_gross_profit_cents"] == 4000
        assert report["actual_margin_bps"] == 8000
        assert report["payments_received_cents"] == 2000
        assert report["total_with_tax_cents"] == 5413
        assert report["balance_due_cents"] == 3413

        status, listing = request("GET", path + "/expenses")
        assert status == 200
        assert len(listing["expenses"]) == 1

        status, listing = request("GET", path + "/payments")
        assert status == 200
        assert len(listing["payments"]) == 1

        assert request(
            "GET", "/api/projects/C/job-cost-report"
        )[0] == 400

        assert request(
            "GET", "/api/projects/MISSING/job-cost-report"
        )[0] == 404

    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


check("Genuine AE01 migration and historical preservation", migration, False)
check("Exact report schema and empty ledgers", empty_ledgers)
check("Profit, approved change orders and partial payment", profit)
check("Loss, signed margin, negative variance and overpayment", loss_and_overpayment)
check("Zero-revenue margin", zero_revenue)
check("Expense idempotency", expense_repeat)
check("Payment idempotency", payment_repeat)
check("Expense reference conflicts including changed date", expense_conflict)
check("Payment reference conflicts including changed date", payment_conflict)
check("Invalid monetary amounts rejected atomically", invalid_amounts)
check("Invalid calendar dates rejected atomically", invalid_dates)
check("Exact expense category contract", invalid_category)
check("Required transaction text fields", invalid_text)
check("Unknown project rejection", unknown_project)
check("Missing estimate rejection", no_estimate)
check("Project isolation and scoped references", isolation)
check("Database persistence", persistence)
check("Read-only reporting and listing", read_only)
check("Historical data immutability", history)
check("Live HTTP integration and encoded project ID", http_integration)

print(f"\nRA13 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
