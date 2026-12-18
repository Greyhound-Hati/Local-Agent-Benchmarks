#!/usr/bin/env python3
"""RA05 guided verification suite (independent, deterministic).

Exercises the public interfaces of quote.py and projects.py with synthetic
fictional data generated from a fixed random seed. Expected results are
computed independently at generation time (ground truth held by this script),
never derived from the implementation under test.

Coverage:
  - 200 fictional projects x 10 estimate revisions each
  - catalog prices that change between revisions (snapshot integrity)
  - repeated requested SKUs, shortages, labor/overhead/discounts
  - persistence across a reopened database connection
  - malformed CSV inputs and rejected invalid estimates
  - failed saves never consume revision numbers or alter saved estimates
  - boundary cases and representative CSV exports

Usage: python3 stress_ra05.py     (exit 0 = all checks passed)
Standard library only. All artifacts stay under ./ra05_work/ and are removed
at the end unless RA05_KEEP_WORK=1.
"""

import csv
import os
import random
import shutil
import sys
import time

from quote import build_quote
from projects import ProjectStore

SEED = 20261218
N_PROJECTS = 200
N_REVISIONS = 10
SKU_POOL = [f"FX-{c}" for c in "ABCDEFGHIJ"]  # 10 fictional SKUs

RESULTS = []  # (check_name, ok, detail)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def expect_raises(name, exc_types, fn):
    """Run fn; pass iff it raises one of exc_types."""
    try:
        fn()
    except exc_types as e:
        check(name, True, f"raised {type(e).__name__}: {e}")
    except Exception as e:  # wrong exception type
        check(name, False, f"expected {exc_types}, got {type(e).__name__}: {e}")
    else:
        check(name, False, "no exception raised")


# ---------------------------------------------------------------------------
# Deterministic synthetic data generation with independent ground truth.
# ---------------------------------------------------------------------------

def gen_revision(project_idx, revision):
    """Generate one catalog/requests pair plus independently computed
    expected quote values for (project_idx, revision)."""
    rng = random.Random(SEED + project_idx * 1000 + revision)

    # Catalog: 3..7 unique SKUs; price drifts with revision (changes each rev).
    n_skus = 3 + rng.randrange(5)
    skus = rng.sample(SKU_POOL, n_skus)
    catalog = {}
    for i, sku in enumerate(skus):
        # Price changes deterministically between revisions; some SKUs hit 0.
        price = (i + 1) * 25 + revision * 7
        if (project_idx + i) % 17 == 0:
            price = 0  # boundary: zero price
        available = rng.randrange(0, 500)
        catalog[sku] = {"name": f"Fictional part {sku}",
                        "available": available, "unit_price_cents": price}

    # Requests: 2..5 SKUs from the catalog, some requested on multiple lines.
    req_skus = rng.sample(skus, min(len(skus), 2 + rng.randrange(4)))
    quantities = {}
    for sku in req_skus:
        n_lines = 1 + rng.randrange(3)  # repeated SKU lines -> combined
        for _ in range(n_lines):
            qty = rng.randrange(1, 300)
            if project_idx % 23 == 0 and revision == 1:
                qty = catalog[sku]["available"] or 1  # boundary: exact match
            quantities[sku] = quantities.get(sku, 0) + qty

    # Ground truth computed here, independent of build_quote.
    items = []
    material = 0
    all_available = True
    for sku in sorted(quantities):
        entry = catalog[sku]
        q = quantities[sku]
        shortage = max(0, q - entry["available"])
        line_total = entry["unit_price_cents"] * q
        if shortage > 0:
            all_available = False
        material += line_total
        items.append({"sku": sku, "name": entry["name"], "quantity": q,
                      "available": entry["available"], "shortage": shortage,
                      "unit_price_cents": entry["unit_price_cents"],
                      "line_total_cents": line_total})

    labor = rng.randrange(0, 50000)
    overhead = rng.randrange(0, 20000)
    subtotal = material + labor + overhead
    if project_idx % 31 == 0:
        discount = subtotal  # boundary: discount == subtotal -> total 0
    else:
        discount = rng.randrange(0, subtotal + 1)

    return catalog, quantities, {
        "items": items, "material_cents": material,
        "all_available": all_available,
        "labor_cents": labor, "overhead_cents": overhead,
        "discount_cents": discount,
        "total_cents": subtotal - discount,
    }


def write_catalog(path, catalog):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sku", "name", "available", "unit_price_cents"])
        for sku in sorted(catalog):
            e = catalog[sku]
            w.writerow([sku, e["name"], e["available"], e["unit_price_cents"]])


def write_requests(path, quantities):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sku", "quantity"])
        for sku in sorted(quantities):
            w.writerow([sku, quantities[sku]])


# ---------------------------------------------------------------------------
# Main verification workload.
# ---------------------------------------------------------------------------

def run_main_workload(workdir):
    db_path = os.path.join(workdir, "stress.db")
    store = ProjectStore(db_path)
    truth = {}  # (pid, revision) -> expected dict
    revisions_seen = {}

    try:
        for p in range(N_PROJECTS):
            pid = f"proj-{p:03d}"
            name = f"Fictional project {p}"
            store.create_project(pid, name)
            cat_path = os.path.join(workdir, f"cat_{p:03d}.csv")
            req_path = os.path.join(workdir, f"req_{p:03d}.csv")

            for rev in range(1, N_REVISIONS + 1):
                # Interleave failed saves on every 4th revision to prove that
                # failures neither consume revision numbers nor alter data.
                if rev % 4 == 2:
                    bad_cat = os.path.join(workdir, "bad_catalog.csv")
                    with open(bad_cat, "w", newline="", encoding="utf-8") as f:
                        f.write("sku,name,available,unit_price_cents\n"
                                f"{SKU_POOL[0]},Bad row,{SKU_POOL[1]},not_an_int\n")
                    expect_raises(f"reject malformed catalog ({pid} rev {rev})",
                                 ValueError,
                                 lambda: store.save_estimate(
                                     pid, bad_cat, req_path))
                    expect_raises(f"reject unknown request SKU ({pid} rev {rev})",
                                 ValueError,
                                 lambda: store.save_estimate(
                                     pid, cat_path, req_path) if False else
                                 _save_unknown_sku(store, pid, cat_path, workdir))
                    expect_raises(f"reject discount>subtotal ({pid} rev {rev})",
                                 ValueError,
                                 lambda: store.save_estimate(
                                     pid, cat_path, req_path,
                                     labor_cents=0, overhead_cents=0,
                                     discount_cents=10 ** 9))
                    expect_raises(f"reject negative labor ({pid} rev {rev})",
                                 ValueError,
                                 lambda: store.save_estimate(
                                     pid, cat_path, req_path, labor_cents=-1))
                    # Failed saves must not change the latest saved estimate.
                    prev = (rev - 1) if (rev - 1) >= 1 else None
                    if prev is not None:
                        got = store.get_estimate(pid)
                        check(f"failed saves leave rev {prev} intact ({pid})",
                              got["revision"] == prev,
                              f"latest revision is {got['revision']}, want {prev}")

                catalog, quantities, exp = gen_revision(p, rev)
                write_catalog(cat_path, catalog)
                write_requests(req_path, quantities)

                returned = store.save_estimate(
                    pid, cat_path, req_path,
                    labor_cents=exp["labor_cents"],
                    overhead_cents=exp["overhead_cents"],
                    discount_cents=exp["discount_cents"])
                check(f"revision number {pid} rev {rev}", returned == rev,
                      f"got {returned}, want {rev}")

                est = store.get_estimate(pid, rev)
                ok = (est["material_cents"] == exp["material_cents"]
                      and est["labor_cents"] == exp["labor_cents"]
                      and est["overhead_cents"] == exp["overhead_cents"]
                      and est["discount_cents"] == exp["discount_cents"]
                      and est["total_cents"] == exp["total_cents"])
                check(f"estimate amounts {pid} rev {rev}", ok, str(est))

                q = est["quote"]
                snap_ok = (q["items"] == exp["items"]
                           and q["total_cost_cents"] == exp["material_cents"]
                           and q["all_available"] == exp["all_available"])
                check(f"quote snapshot {pid} rev {rev}", snap_ok,
                      "" if snap_ok else "snapshot mismatch")

                latest = store.get_estimate(pid)
                check(f"latest is rev {rev} ({pid})",
                      latest["revision"] == rev, f"got {latest['revision']}")

                truth[(pid, rev)] = exp
                revisions_seen[pid] = rev
    finally:
        store.close()

    # Historical snapshot integrity: rev-1 prices must survive later price
    # changes for a sample of projects.
    for p in range(0, N_PROJECTS, 25):
        pid = f"proj-{p:03d}"
        store = ProjectStore(db_path)
        try:
            e1 = store.get_estimate(pid, 1)
            e10 = store.get_estimate(pid, 10)
            t1, t10 = truth[(pid, 1)], truth[(pid, 10)]
            check(f"rev-1 snapshot intact after price changes ({pid})",
                  e1["quote"]["items"] == t1["items"] and
                  e1["material_cents"] == t1["material_cents"],
                  "rev 1 changed")
            # Shared SKUs must show the independently computed price drift.
            p1 = {it["sku"]: it["unit_price_cents"] for it in t1["items"]}
            shared = set(p1) & {it["sku"] for it in t10["items"]}
            if shared:
                s1 = {it["sku"]: it["unit_price_cents"] for it in e1["quote"]["items"]}
                s10 = {it["sku"]: it["unit_price_cents"] for it in e10["quote"]["items"]}
                ok = all(s1[s] == p1[s] and s10[s] != p1[s] for s in shared)
                check(f"price change visible between revs ({pid})", ok,
                      f"shared SKUs {sorted(shared)}")
            else:
                check(f"price change visible between revs ({pid})", True,
                      "no shared SKUs; drift not applicable")
        finally:
            store.close()

    # Persistence across reopened connection: full re-verification of every
    # project's latest estimate against ground truth.
    store = ProjectStore(db_path)
    try:
        projects = store.list_projects()
        check("list_projects count", len(projects) == N_PROJECTS,
              f"got {len(projects)}")
        check("list_projects sorted", [x["project_id"] for x in projects] ==
              sorted(x["project_id"] for x in projects), "unsorted")
        check("estimate_count per project",
              all(x["estimate_count"] == N_REVISIONS for x in projects),
              "wrong counts")
        bad = 0
        for p in range(N_PROJECTS):
            pid = f"proj-{p:03d}"
            est = store.get_estimate(pid)
            exp = truth[(pid, N_REVISIONS)]
            if (est["revision"] != N_REVISIONS
                    or est["total_cents"] != exp["total_cents"]
                    or est["quote"]["items"] != exp["items"]):
                bad += 1
        check("persistence: all 200 latest estimates match ground truth",
              bad == 0, f"{bad} mismatches")

        # Representative CSV exports for two projects (rev 1 and rev 10).
        for p in (7, 150):
            pid = f"proj-{p:03d}"
            for rev in (1, N_REVISIONS):
                out = os.path.join(workdir, f"export_{pid}_{rev}.csv")
                store.export_estimate(pid, rev, out)
                exp = truth[(pid, rev)]
                with open(out, newline="", encoding="utf-8") as f:
                    rows = list(csv.DictReader(f))
                ok = (len(rows) == len(exp["items"]) and all(
                    r["sku"] == it["sku"]
                    and int(r["quantity"]) == it["quantity"]
                    and int(r["shortage"]) == it["shortage"]
                    and int(r["unit_price_cents"]) == it["unit_price_cents"]
                    and int(r["line_total_cents"]) == it["line_total_cents"]
                    for r, it in zip(rows, exp["items"])))
                check(f"export CSV {pid} rev {rev}", ok, "row mismatch")

        # Boundary block: explicit edge cases with independent expectations.
        _boundary_checks(store, workdir)
    finally:
        store.close()


def _save_unknown_sku(store, pid, cat_path, workdir):
    path = os.path.join(workdir, "req_unknown.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write("sku,quantity\nZZZ-NOT-IN-CATALOG,5\n")
    return store.save_estimate(pid, cat_path, path)


def _boundary_checks(store, workdir):
    pid = "proj-boundary"
    store.create_project(pid, "Boundary project")

    # Zero price, zero available (full shortage), quantity == available.
    cat = os.path.join(workdir, "b_cat.csv")
    with open(cat, "w", newline="", encoding="utf-8") as f:
        f.write("sku,name,available,unit_price_cents\n"
                "B1,zero price,5,0\n"
                "B2,no stock,0,100\n"
                "B3,exact,10,7\n")
    req = os.path.join(workdir, "b_req.csv")
    with open(req, "w", newline="", encoding="utf-8") as f:
        f.write("sku,quantity\nB1,3\nB2,4\nB3,10\n")

    q = build_quote(cat, req)  # independent expectation: 0*3 + 100*4 + 7*10
    check("boundary quote totals", q["total_cost_cents"] == 470,
          f"got {q['total_cost_cents']}")
    check("boundary shortage flags",
          [it["shortage"] for it in q["items"]] == [0, 4, 0]
          and q["all_available"] is False, str(q["items"]))

    # Discount exactly equal to subtotal -> total 0 must be accepted.
    rev = store.save_estimate(pid, cat, req, labor_cents=0, overhead_cents=0,
                              discount_cents=470)
    est = store.get_estimate(pid, rev)
    check("boundary discount==subtotal accepted",
          est["total_cents"] == 0 and rev == 1, str(est))

    # Discount one cent over subtotal must be rejected.
    expect_raises("boundary discount>subtotal by 1 rejected", ValueError,
                  lambda: store.save_estimate(pid, cat, req,
                                              discount_cents=471))
    check("boundary failed save did not consume revision",
          store.get_estimate(pid)["revision"] == 1, "revision advanced")

    # Repeated SKU lines across the file combine.
    req2 = os.path.join(workdir, "b_req2.csv")
    with open(req2, "w", newline="", encoding="utf-8") as f:
        f.write("sku,quantity\nB3,4\nB3,3\nB3,3\n")
    q2 = build_quote(cat, req2)
    check("boundary repeated SKUs combine",
          len(q2["items"]) == 1 and q2["items"][0]["quantity"] == 10
          and q2["total_cost_cents"] == 70, str(q2))

    # Malformed CSV inputs rejected by the public interfaces.
    bad_cases = {
        "missing catalog column": ("sku,name,available\nA,x,1\n", None),
        "non-integer price": ("sku,name,available,unit_price_cents\nA,x,1,abc\n", None),
        "negative available": ("sku,name,available,unit_price_cents\nA,x,-1,5\n", None),
        "empty SKU": (",name,available,unit_price_cents\nA,x,1,5\n", None),
        "duplicate catalog SKU": ("sku,name,available,unit_price_cents\n"
                                  "A,x,1,5\nA,y,2,6\n", None),
    }
    for label, (content, _) in bad_cases.items():
        path = os.path.join(workdir, f"bad_{abs(hash(label))}.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        good_req = os.path.join(workdir, "b_req.csv")
        expect_raises(f"malformed CSV rejected: {label}", ValueError,
                      lambda p=path: build_quote(p, good_req))

    bad_req_cases = {
        "missing requests column": ("sku\nA\n",),
        "quantity zero": ("sku,quantity\nA,0\n",),
        "negative quantity": ("sku,quantity\nA,-3\n",),
        "short row": ("sku,quantity\nA\n",),
    }
    good_cat = os.path.join(workdir, "b_cat.csv")
    for label, (content,) in bad_req_cases.items():
        path = os.path.join(workdir, f"badreq_{abs(hash(label))}.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        expect_raises(f"malformed requests rejected: {label}", ValueError,
                      lambda p=path: build_quote(good_cat, p))

    # Invalid estimate arguments rejected; unknown project rejected.
    expect_raises("reject negative overhead", ValueError,
                  lambda: store.save_estimate(pid, good_cat, req,
                                              overhead_cents=-5))
    expect_raises("reject non-integer labor", ValueError,
                  lambda: store.save_estimate(pid, good_cat, req,
                                              labor_cents=1.5))
    expect_raises("reject bool as cents", ValueError,
                  lambda: store.save_estimate(pid, good_cat, req,
                                              labor_cents=True))
    expect_raises("reject unknown project", ValueError,
                  lambda: store.save_estimate("no-such-project", good_cat, req))
    expect_raises("reject empty project id", ValueError,
                  lambda: store.create_project("  ", "x"))
    expect_raises("reject duplicate project", ValueError,
                  lambda: store.create_project(pid, "again"))
    expect_raises("reject unknown revision", ValueError,
                  lambda: store.get_estimate(pid, 99))


def main():
    workdir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "ra05_work")
    if os.path.isdir(workdir):
        shutil.rmtree(workdir)
    os.makedirs(workdir)

    start = time.time()
    try:
        run_main_workload(workdir)
    finally:
        elapsed = time.time() - start
        passed = sum(1 for _, ok, _ in RESULTS if ok)
        failed = len(RESULTS) - passed
        print(f"RA05 STRESS SUITE: {passed}/{len(RESULTS)} checks passed "
              f"in {elapsed:.2f}s")
        if failed:
            print("FAILURES:")
            for name, ok, detail in RESULTS:
                if not ok:
                    print(f"  FAIL: {name} — {detail}")
        if os.environ.get("RA05_KEEP_WORK") != "1":
            shutil.rmtree(workdir)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())