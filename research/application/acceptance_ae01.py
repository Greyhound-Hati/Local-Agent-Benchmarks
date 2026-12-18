import tempfile
import sqlite3
from pathlib import Path
from projects import ProjectStore
from portfolio import build_portfolio_report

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


with tempfile.TemporaryDirectory(prefix="ae01_") as directory:
    root = Path(directory)
    db = str(root / "test.db")
    catalog = root / "catalog.csv"
    requests = root / "requests.csv"

    catalog.write_text(
        "sku,name,available,unit_price_cents\n"
        "PANEL,Wall panel,10,5000\n",
        encoding="utf-8"
    )

    store = ProjectStore(db)

    # Create out of order to independently test sorting.
    for project_id in ("B", "C", "A"):
        store.create_project(project_id, f"Project {project_id}")

    requests.write_text(
        "sku,quantity\nPANEL,2\n", encoding="utf-8"
    )

    # Historical revision must not enter portfolio totals.
    store.save_estimate("A", str(catalog), str(requests))

    store.save_estimate(
        "A", str(catalog), str(requests),
        labor_cents=3000,
        overhead_cents=1000,
        discount_cents=500
    )

    store.set_stage("A", "quoted")
    store.set_stage("A", "approved")

    approved = store.create_change_order(
        "A", "Approved additional work", 2000
    )
    store.set_change_order_state(approved, "approved")

    store.create_change_order(
        "A", "Pending additional work", 99999
    )

    rejected = store.create_change_order(
        "A", "Rejected work", 88888
    )
    store.set_change_order_state(rejected, "rejected")

    requests.write_text(
        "sku,quantity\nPANEL,1\n", encoding="utf-8"
    )

    store.save_estimate(
        "B", str(catalog), str(requests),
        labor_cents=4000,
        discount_cents=2000
    )

    store.set_setting("tax_bps", "825")

    report = build_portfolio_report(store)

    def ordering():
        assert [p["project_id"] for p in report["projects"]] == ["A", "B"]

    def latest_revision():
        assert report["projects"][0]["revision"] == 2

    def profitable_project():
        row = report["projects"][0]
        assert row["revenue_cents"] == 15500, row
        assert row["direct_cost_cents"] == 13000, row
        assert row["gross_profit_cents"] == 2500, row
        assert row["margin_bps"] == 1613, row

    def loss_project():
        row = report["projects"][1]
        assert row["revenue_cents"] == 7000, row
        assert row["direct_cost_cents"] == 9000, row
        assert row["gross_profit_cents"] == -2000, row
        assert row["margin_bps"] == -2857, row

    def aggregate():
        totals = report["totals"]
        expected = {
            "revenue_cents": 22500,
            "direct_cost_cents": 22000,
            "gross_profit_cents": 500,
            "tax_cents": 1857,
            "total_with_tax_cents": 24357,
            "margin_bps": 222,
            "projects_reported": 2,
            "projects_skipped": 1
        }
        for key, value in expected.items():
            assert totals[key] == value, (
                f"{key}: expected {value}, got {totals[key]}"
            )

    def skipped():
        assert len(report["skipped"]) == 1

    def approved_filter():
        filtered = build_portfolio_report(store, stage="approved")
        assert [p["project_id"] for p in filtered["projects"]] == ["A"]
        assert filtered["totals"]["revenue_cents"] == 15500
        assert filtered["totals"]["projects_skipped"] == 0

    def draft_filter():
        filtered = build_portfolio_report(store, stage="draft")
        assert [p["project_id"] for p in filtered["projects"]] == ["B"]
        assert filtered["totals"]["projects_skipped"] == 1

    def invalid_stage():
        try:
            build_portfolio_report(store, stage="unknown")
        except ValueError:
            return
        raise AssertionError("Unknown lifecycle stage accepted")

    def readonly():
        with sqlite3.connect(db) as conn:
            before = list(conn.iterdump())

        for _ in range(3):
            build_portfolio_report(store)

        with sqlite3.connect(db) as conn:
            after = list(conn.iterdump())

        assert before == after

    def empty_database():
        empty = ProjectStore(str(root / "empty.db"))
        try:
            result = build_portfolio_report(empty)
            assert result["projects"] == []
            assert result["skipped"] == []
            assert result["totals"]["revenue_cents"] == 0
            assert result["totals"]["margin_bps"] == 0
        finally:
            empty.close()

    tests = [
        ("Deterministic project ordering", ordering),
        ("Latest revision only", latest_revision),
        ("Profit and approved change-order arithmetic", profitable_project),
        ("Signed loss arithmetic", loss_project),
        ("Weighted portfolio margin and tax totals", aggregate),
        ("Projects without estimates skipped", skipped),
        ("Approved project filtering", approved_filter),
        ("Draft project filtering", draft_filter),
        ("Unknown stage rejected", invalid_stage),
        ("Report does not mutate database", readonly),
        ("Empty database reporting", empty_database)
    ]

    try:
        for name, function in tests:
            check(name, function)
    finally:
        store.close()

print(f"\nAE01 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
