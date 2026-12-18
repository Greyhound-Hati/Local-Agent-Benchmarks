#!/usr/bin/env python3
"""RA14 regression tests: frontend response-contract mismatch repair.

Root cause under test: static/app.js consumed GET /api/projects/<id>/estimates
as if it returned a revision list (`revs.revisions`), but that endpoint returns
a single estimate object (the latest, or the one named by ?revision=). The
revision list lives on the project detail endpoint GET /api/projects/<id>.
The defect threw "revs.revisions is not iterable" inside loadRa08Panel, which
aborted opening a project before expenses, payments and the job-cost report
were loaded.

Coverage:
  1. Backend contract assertions — the estimates list endpoint never carries
     a "revisions" key; the project detail endpoint always does (with and
     without saved estimates). This is what makes the old frontend code fail
     and the corrected code succeed.
  2. Node.js DOM-harness execution of the real static/app.js against a live
     server: reopening a project populates expenses, payments, change orders
     and the job-cost report; room-line revision options only offer revisions
     without saved lines; projects without estimates load cleanly.

Standard library + node only (node is already installed); no new dependencies.
Run: python3 -m unittest test_frontend_ra14 -v
"""

import csv
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest

from app import create_server

CATALOG = [
    {"sku": "BOLT-M8", "name": "M8 hex bolt", "available": 500,
     "unit_price_cents": 15},
    {"sku": "PLY-9MM", "name": "9mm plywood sheet", "available": 40,
     "unit_price_cents": 3250},
]

# material_cents = 100 * 15 = 1500; labor lines must reconcile to 60000.
ESTIMATE_BODY = {
    "catalog": CATALOG,
    "items": [{"sku": "BOLT-M8", "quantity": 100}],
    "labor_cents": 60000,
    "overhead_cents": 10000,
    "discount_cents": 3500,
}
RECONCILING_LINES = [
    {"room_id": "bath", "kind": "material", "description": "bolts",
     "quantity": 100, "unit_cost_cents": 15},          # totals 1500
    {"room_id": "bath", "kind": "labor", "description": "install",
     "quantity": 60, "unit_cost_cents": 1000},         # totals 60000
]

# Harness executed by node. Stubs the DOM just enough for app.js to run,
# routes every fetch through a synchronous XHR-like call into the live server
# (via child_process.execFileSync of curl is overkill; instead we let node use
# its built-in fetch against the ephemeral port passed in argv).
NODE_HARNESS = r"""
const { execFileSync } = require("child_process");

// With `node -e`, user args start at argv[1] (argv[0] is the node path).
const BASE = process.argv[1];           // e.g. http://127.0.0.1:PORT
const SCENARIO = process.argv[2];       // "with-estimate" | "no-estimate"

// --- minimal DOM stubs ------------------------------------------------------
class FakeElement {
  constructor(id) {
    this.id = id;
    this.children = [];
    this.listeners = {};
    this._classes = new Set();
    this.textContent = "";
    this.innerHTML = "";
    this.value = "";
    this.href = "";
    this.style = {};
    this.className = "";
    this.dataset = {};
  }
  get classList() {
    const self = this;
    return {
      add: (c) => self._classes.add(c),
      remove: (c) => self._classes.delete(c),
      contains: (c) => self._classes.has(c),
    };
  }
  appendChild(child) { this.children.push(child); return child; }
  addEventListener(kind, fn) {
    (this.listeners[kind] = this.listeners[kind] || []).push(fn);
  }
  reset() {}
  fire(kind) {
    for (const fn of this.listeners[kind] || []) fn({ preventDefault() {} });
  }
  set innerHTML(v) { this._html = v; if (v === "") this.children = []; }
  get innerHTML() { return this._html || ""; }
}

const elements = new Map();
function el(id) {
  if (!elements.has(id)) elements.set(id, new FakeElement(id));
  return elements.get(id);
}

// querySelector("#id") and "#id tbody" style selectors used by app.js.
global.document = {
  querySelector(sel) {
    const m = sel.match(/^#([\w-]+)(?: (tbody|thead))?$/);
    if (!m) return el("unknown:" + sel);
    const base = el(m[1]);
    if (m[2]) return el(m[1] + " " + m[2]);
    return base;
  },
  querySelectorAll(sel) {
    if (sel === ".tab") return [];
    return [];
  },
  createElement(tag) { return new FakeElement("created:" + tag); },
};

// --- fetch over node's built-in http ----------------------------------------
// Resolve relative paths against BASE (node's URL parser needs absolute URLs).
const nativeFetch = globalThis.fetch;
global.fetch = async (path, opts) => {
  const url = path.startsWith("http") ? path : BASE + path;
  const res = await nativeFetch(url, opts);
  return {
    ok: res.ok,
    status: res.status,
    json: () => res.json(),
  };
};

// Load the real frontend script. It is strict-mode with top-level function
// declarations; indirect eval runs it in global scope so the harness can call
// its functions (openProject, loadRa08Panel, ...). The "use strict" pragma is
// stripped so the declarations land on globalThis.
const fs = require("fs");
let code = fs.readFileSync(
    require("path").join(__dirname, "static", "app.js"), "utf8");
code = code.replace(/^\s*"use strict";?/, "");
(0, eval)(code);

// --- drive openProject and report what rendered ------------------------------
async function main() {
  try {
    await openProject(SCENARIO === "no-estimate" ? "RA14-B" : "RA14-A");

    const out = {
      errors: [],
      expenses_rows: el("expenses-table tbody").children.length,
      payments_rows: el("payments-table tbody").children.length,
      change_orders_rows: el("change-orders-table tbody").children.length,
      jobcost_line: el("jobcost-line").textContent,
      line_revision_options: el("line-revision").children.map(
          (o) => o.textContent),
      revisions_rows: el("revisions-table tbody").children.length,
      banner: el("banner").textContent,
    };

    // Exercise the room-line save fallback path with no explicit revision:
    // it must pick the latest revision without saved lines (RA10 rules).
    if (SCENARIO === "with-estimate") {
      // Queue a fully reconciling draft (material 1500 + labor 60000) so the
      // save lands on revision 2 without tripping RA10 reconciliation.
      const drafts = [
          {room: "bath", kind: "material", desc: "bolts",
           qty: "100", cost: "15"},           // totals 1500 = material_cents
          {room: "bath", kind: "labor", desc: "install",
           qty: "60", cost: "1000"},          // totals 60000 = labor_cents
      ];
      for (const d of drafts) {
        el("line-room").value = d.room;
        el("line-kind").value = d.kind;
        el("line-desc").value = d.desc;
        el("line-qty").value = d.qty;
        el("line-cost").value = d.cost;
        el("line-add").fire("click");
      }
      await saveLineDraftFallback();          // helper defined below
      out.line_save_banner = el("banner").textContent;
    }

    console.log(JSON.stringify(out));
  } catch (err) {
    console.log(JSON.stringify({ errors: [String(err && err.message || err)] }));
    process.exitCode = 1;
  }
}

// Mirrors the #line-save handler's fallback branch against a blank revision.
async function saveLineDraftFallback() {
  el("line-revision").value = "";             // blank -> fallback path
  el("line-save").fire("click");
  await new Promise((r) => setTimeout(r, 300));
}

main().catch((err) => {
  console.log(JSON.stringify({ errors: [String(err && err.message || err)] }));
  process.exitCode = 1;
});
"""


class FrontendContractTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if shutil.which("node") is None:
            raise unittest.SkipTest("node not available for frontend harness")
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="ra14_")
        cls.db_path = os.path.join(cls.tmpdir.name, "test.db")
        catalog_file = os.path.join(cls.tmpdir.name, "catalog.csv")
        with open(catalog_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["sku", "name", "available", "unit_price_cents"])
            for row in CATALOG:
                writer.writerow([row["sku"], row["name"],
                                 row["available"], row["unit_price_cents"]])
        cls.server = create_server("127.0.0.1", 0, cls.db_path, catalog_file)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.tmpdir.cleanup()

    # -- HTTP helpers ---------------------------------------------------------

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, method, path, body=None):
        import urllib.request
        import urllib.error
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"} if data else {}
        req = urllib.request.Request(self.url(path), data=data,
                                     method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body=body)

    # -- fixtures -------------------------------------------------------------

    @classmethod
    def setUpClass_fixtures(cls):
        pass  # fixtures are set up per test below (idempotent guard)

    _fixtures_done = False

    def ensure_fixtures(self):
        if FrontendContractTests._fixtures_done:
            return
        # Project A: estimate + lines on revision 1, expenses and payments.
        self.assertEqual(self.post("/api/projects",
                                   {"project_id": "RA14-A",
                                    "name": "Refreshed Project"})[0], 201)
        status, data = self.post("/api/projects/RA14-A/estimates",
                                 ESTIMATE_BODY)
        self.assertEqual(status, 201)
        self.assertEqual(data["revision"], 1)
        # Save lines to revision 1 so it must NOT be offered as a target.
        status, _ = self.post("/api/projects/RA14-A/lines", {
            "revision": 1, "lines": RECONCILING_LINES})
        self.assertEqual(status, 201)
        # A second revision with no saved lines -> the fallback target.
        status, data = self.post("/api/projects/RA14-A/estimates",
                                 ESTIMATE_BODY)
        self.assertEqual(status, 201)
        self.assertEqual(data["revision"], 2)
        self.post(f"/api/projects/RA14-A/change-orders",
                  {"description": "extra trim", "amount_cents": 8000})
        self.assertEqual(self.post("/api/projects/RA14-A/expenses",
                  {"txn_ref": "E1", "category": "materials",
                   "description": "plywood", "txn_date": "2026-01-05",
                   "amount_cents": 3250})[0], 201)
        self.post("/api/projects/RA14-A/payments",
                  {"txn_ref": "P1", "description": "deposit",
                   "txn_date": "2026-01-06", "amount_cents": 10000})
        # Project B: no estimates at all.
        self.assertEqual(self.post("/api/projects",
                                   {"project_id": "RA14-B",
                                    "name": "No Estimate"})[0], 201)
        FrontendContractTests._fixtures_done = True

    # -- backend contract -----------------------------------------------------

    def test_estimates_list_endpoint_has_no_revisions_key(self):
        """The endpoint the frontend misused never returns a revision list."""
        self.ensure_fixtures()
        status, latest = self.get("/api/projects/RA14-A/estimates")
        self.assertEqual(status, 200)
        self.assertNotIn("revisions", latest)          # old code's assumption
        self.assertEqual(latest["revision"], 2)        # it is the latest estimate
        status, one = self.get("/api/projects/RA14-A/estimates?revision=1")
        self.assertEqual(status, 200)
        self.assertNotIn("revisions", one)
        self.assertEqual(one["revision"], 1)           # immutability preserved

    def test_project_detail_endpoint_carries_revisions(self):
        """The revision list lives on the project detail endpoint."""
        self.ensure_fixtures()
        status, detail = self.get("/api/projects/RA14-A")
        self.assertEqual(status, 200)
        self.assertIn("revisions", detail)
        self.assertEqual([r["revision"] for r in detail["revisions"]], [2, 1])
        # Project without estimates: key present but empty (frontend must cope).
        status, other = self.get("/api/projects/RA14-B")
        self.assertEqual(status, 200)
        self.assertEqual(other["revisions"], [])

    # -- frontend harness -----------------------------------------------------

    def run_harness(self, scenario):
        base = f"http://127.0.0.1:{self.port}"
        proc = subprocess.run(
            ["node", "-e", NODE_HARNESS, base, scenario],
            capture_output=True, text=True, timeout=60,
            cwd=os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(proc.returncode, 0,
                         f"harness failed: {proc.stderr}")
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_reopening_project_populates_all_detail_sections(self):
        """RA14 regression: openProject must not throw and must fill every
        section (expenses, payments, change orders, job-cost report)."""
        self.ensure_fixtures()
        out = self.run_harness("with-estimate")
        self.assertEqual(out["errors"], [], f"frontend errors: {out['errors']}")
        self.assertEqual(out["expenses_rows"], 1)
        self.assertEqual(out["payments_rows"], 1)
        self.assertEqual(out["change_orders_rows"], 1)
        self.assertIn("Balance due", out["jobcost_line"])

    def test_line_revision_options_exclude_revisions_with_saved_lines(self):
        """RA10 rules preserved: revision 1 has saved lines and must not be
        offered; the fallback save picks the latest open revision (2)."""
        self.ensure_fixtures()
        out = self.run_harness("with-estimate")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["line_revision_options"], ["Revision 2"])
        # The fallback save must have landed on revision 2, not 1.
        self.assertIn("Saved 2 estimate line(s) to revision 2",
                      out["line_save_banner"])
        status, data = self.get("/api/projects/RA14-A/lines?revision=2")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["lines"]), 2)
        status, data = self.get("/api/projects/RA14-A/lines?revision=1")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["lines"]), 2)   # untouched (immutability)

    def test_project_without_estimates_loads_cleanly(self):
        """No estimate: detail sections still load; job-cost line reports the
        API error instead of crashing the panel."""
        self.ensure_fixtures()
        out = self.run_harness("no-estimate")
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["line_revision_options"], [])
        # loadFinancials fails for a project without estimates; the panel
        # surfaces the API error via the banner instead of crashing.
        self.assertIn("no estimates", out["banner"])


if __name__ == "__main__":
    unittest.main()