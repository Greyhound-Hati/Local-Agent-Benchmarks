import csv
import tempfile
from pathlib import Path
from projects import ProjectStore

passed = failed = 0

def check(name, fn):
    global passed, failed
    try:
        fn()
        passed += 1
        print("PASS:", name)
    except Exception as exc:
        failed += 1
        print(f"FAIL: {name}: {type(exc).__name__}: {exc}")

def equal(actual, expected):
    assert actual == expected, f"Expected {expected!r}, got {actual!r}"

def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected ValueError")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    db = root / "acceptance.db"
    catalog = root / "catalog.csv"
    requests = root / "requests.csv"

    def price(cents):
        catalog.write_text(
            "sku,name,available,unit_price_cents\n"
            f"X,Panel,10,{cents}\n",
            encoding="utf-8"
        )

    price(1250)
    requests.write_text("sku,quantity\nX,3\n", encoding="utf-8")

    store = ProjectStore(str(db))
    store.create_project("B", "Bathroom B")
    store.create_project("A", "Bathroom A")

    check("sorted projects", lambda: equal(
        [p["project_id"] for p in store.list_projects()], ["A", "B"]
    ))

    store.save_estimate(
        "A", str(catalog), str(requests),
        labor_cents=1000, overhead_cents=250, discount_cents=100
    )
    original = store.get_estimate("A", 1)

    check("exact estimate arithmetic",
          lambda: equal(original["total_cents"], 4900))

    price(1600)
    store.save_estimate("A", str(catalog), str(requests))

    def history():
        equal(store.get_estimate("A", 1), original)
        equal(store.get_estimate("A")["revision"], 2)
        equal(store.get_estimate("A")["total_cents"], 4800)

    check("immutable historical revision", history)

    store.save_estimate("B", str(catalog), str(requests))

    def numbering():
        equal(store.get_estimate("B")["revision"], 1)
        equal(store.get_estimate("A")["revision"], 2)

    check("independent revision numbering", numbering)
    check("duplicate project rejection",
          lambda: reject(lambda: store.create_project("A", "Duplicate")))
    check("unknown revision rejection",
          lambda: reject(lambda: store.get_estimate("A", 999)))
    check("negative labor rejection",
          lambda: reject(lambda: store.save_estimate(
              "A", str(catalog), str(requests), labor_cents=-1)))
    check("excessive discount rejection",
          lambda: reject(lambda: store.save_estimate(
              "A", str(catalog), str(requests), discount_cents=4801)))

    def atomic_failure():
        before = store.get_estimate("A")
        requests.write_text("sku,quantity\nX\n", encoding="utf-8")
        reject(lambda: store.save_estimate(
            "A", str(catalog), str(requests)))
        equal(store.get_estimate("A"), before)
        reject(lambda: store.get_estimate("A", 3))

    check("atomic failure and malformed input", atomic_failure)

    def export_history():
        output = root / "old.csv"
        store.export_estimate("A", 1, str(output))
        with output.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        equal(len(rows), 1)
        equal(rows[0]["sku"], "X")
        equal(int(rows[0]["unit_price_cents"]), 1250)
        equal(int(rows[0]["line_total_cents"]), 3750)

    check("historical CSV export", export_history)

    store.close()

    def persistence():
        reopened = ProjectStore(str(db))
        try:
            equal(reopened.get_estimate("A", 1), original)
            equal(reopened.get_estimate("A")["revision"], 2)
            equal(reopened.get_estimate("B")["revision"], 1)
        finally:
            reopened.close()

    check("database persistence after reopening", persistence)

print(f"\nRA03 ACCEPTANCE: {passed}/{passed + failed} passed")
raise SystemExit(1 if failed else 0)
