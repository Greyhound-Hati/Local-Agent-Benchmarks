import copy
import tempfile
from pathlib import Path
from projects import ProjectStore
from ra08_core import compute_financials, margin_bps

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


def must_reject(function):
    try:
        function()
    except ValueError:
        return
    raise AssertionError("Invalid operation was accepted")


with tempfile.TemporaryDirectory(prefix="ra11_") as directory:
    root = Path(directory)
    db = str(root / "test.db")
    catalog = root / "catalog.csv"
    requests = root / "requests.csv"

    catalog.write_text(
        "sku,name,available,unit_price_cents\n"
        "PANEL,Wall panel,10,5000\n",
        encoding="utf-8"
    )

    requests.write_text(
        "sku,quantity\nPANEL,2\n",
        encoding="utf-8"
    )

    store = ProjectStore(db)

    store.create_project("RA11", "Test Bathroom")

    revision = store.save_estimate(
        "RA11", str(catalog), str(requests),
        labor_cents=3000,
        overhead_cents=1000,
        discount_cents=500
    )

    lines = [
        {
            "room_id": "BATH",
            "room_name": "Bathroom",
            "kind": "material",
            "description": "Wall panels",
            "quantity": 2,
            "unit_cost_cents": 5000
        },
        {
            "room_id": "BATH",
            "room_name": "Bathroom",
            "kind": "labor",
            "description": "Installation",
            "quantity": 1,
            "unit_cost_cents": 3000
        }
    ]

    def material_mismatch():
        invalid = copy.deepcopy(lines)
        invalid[0]["unit_cost_cents"] = 4999

        must_reject(
            lambda: store.save_estimate_lines(
                "RA11", revision, invalid
            )
        )

        assert not store.get_estimate_lines("RA11", revision)

    def labor_mismatch():
        invalid = copy.deepcopy(lines)
        invalid[1]["unit_cost_cents"] = 3001

        must_reject(
            lambda: store.save_estimate_lines(
                "RA11", revision, invalid
            )
        )

        assert not store.get_estimate_lines("RA11", revision)

    def valid_reconciliation():
        store.save_estimate_lines("RA11", revision, lines)
        actual = store.get_estimate_lines("RA11", revision)

        assert len(actual) == 2

        material = sum(
            row["line_total_cents"]
            for row in actual if row["kind"] == "material"
        )

        labor = sum(
            row["line_total_cents"]
            for row in actual if row["kind"] == "labor"
        )

        assert material == 10000
        assert labor == 3000

    def duplicate_submission():
        before = store.get_estimate_lines("RA11", revision)

        store.save_estimate_lines("RA11", revision, lines)

        after = store.get_estimate_lines("RA11", revision)

        assert before == after
        assert len(after) == 2

    def conflicting_submission():
        before = store.get_estimate_lines("RA11", revision)
        updated = copy.deepcopy(lines)
        updated[0]["description"] = "Different wall panels"

        must_reject(
            lambda: store.save_estimate_lines(
                "RA11", revision, updated
            )
        )

        assert store.get_estimate_lines("RA11", revision) == before

    def financial_summary():
        result = store.get_financial_summary("RA11", revision)

        assert result["revenue_cents"] == 13500, result
        assert result["direct_cost_cents"] == 13000, result
        assert result["gross_profit_cents"] == 500, result
        assert result["margin_bps"] == 370, result

    def new_revision():
        original = store.get_estimate_lines("RA11", revision)

        second = store.save_estimate(
            "RA11", str(catalog), str(requests),
            labor_cents=3000,
            overhead_cents=1000,
            discount_cents=2000
        )

        assert second == revision + 1

        updated = copy.deepcopy(lines)
        updated[0]["description"] = "Updated wall panels"

        store.save_estimate_lines("RA11", second, updated)

        assert store.get_estimate_lines("RA11", revision) == original

        result = store.get_financial_summary("RA11", second)

        assert result["revenue_cents"] == 12000, result
        assert result["direct_cost_cents"] == 13000, result
        assert result["gross_profit_cents"] == -1000, result
        assert result["margin_bps"] == -833, result

    def signed_rounding():
        assert margin_bps(1, 32) == 313
        assert margin_bps(-1, 32) == -313

    def upper_bound():
        must_reject(lambda: margin_bps(10001, 10000))

    def zero_revenue_loss():
        result = compute_financials(0, 3000, 0, 0)

        assert result["gross_profit_cents"] == -3000
        assert result["margin_bps"] == 0

    def persistence():
        reopened = ProjectStore(db)
        try:
            assert len(
                reopened.get_estimate_lines("RA11", 1)
            ) == 2

            assert len(
                reopened.get_estimate_lines("RA11", 2)
            ) == 2

            assert reopened.get_financial_summary(
                "RA11", 1
            )["gross_profit_cents"] == 500

            assert reopened.get_financial_summary(
                "RA11", 2
            )["gross_profit_cents"] == -1000
        finally:
            reopened.close()

    tests = [
        ("Atomic material mismatch rejection", material_mismatch),
        ("Atomic labor mismatch rejection", labor_mismatch),
        ("Exact room-line reconciliation", valid_reconciliation),
        ("Identical submission is idempotent", duplicate_submission),
        ("Conflicting historical submission rejected", conflicting_submission),
        ("Materials plus labor direct-cost calculation", financial_summary),
        ("New revision and historical loss reporting", new_revision),
        ("Signed half-way rounding", signed_rounding),
        ("Impossible profit upper bound rejected", upper_bound),
        ("Zero-revenue loss reporting", zero_revenue_loss),
        ("Historical data persistence", persistence)
    ]

    try:
        for name, function in tests:
            check(name, function)
    finally:
        store.close()

print(f"\nRA11 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
