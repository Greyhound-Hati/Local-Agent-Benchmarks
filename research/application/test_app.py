#!/usr/bin/env python3
"""RA06 integration tests for app.py: HTTP API + frontend serving.

Uses temporary SQLite databases and ephemeral loopback ports (port 0), so no
fixed port conflicts and no persistent state. Standard library only.

Run: python3 -m unittest test_app -v
"""

import csv
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server

CATALOG = [
    {"sku": "BOLT-M8", "name": "M8 hex bolt", "available": 500,
     "unit_price_cents": 15},
    {"sku": "PLY-9MM", "name": "9mm plywood sheet", "available": 40,
     "unit_price_cents": 3250},
    {"sku": "PAINT-WHT", "name": "White paint 1L", "available": 8,
     "unit_price_cents": 1899},
]


class ServerTestCase(unittest.TestCase):
    """Boots one server on an ephemeral loopback port per test class."""

    catalog_path = None

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmpdir.name, "test.db")
        catalog_file = os.path.join(cls.tmpdir.name, "catalog.csv")
        with open(catalog_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["sku", "name", "available", "unit_price_cents"])
            for row in CATALOG:
                writer.writerow([row["sku"], row["name"], row["available"],
                                 row["unit_price_cents"]])
        cls.catalog_path = catalog_file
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

    def request(self, method, path, body=None, raw=False):
        data = None
        headers = {}
        if body is not None:
            if isinstance(body, (dict, list)):
                data = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
            else:
                data = body.encode("utf-8")
        req = urllib.request.Request(self.url(path), data=data, method=method,
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = resp.read()
                status = resp.status
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            status = exc.code
            ctype = exc.headers.get("Content-Type", "")
        if raw:
            return status, ctype, payload.decode("utf-8")
        try:
            parsed = json.loads(payload.decode("utf-8"))
        except ValueError:
            parsed = None
        return status, ctype, parsed

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, body):
        return self.request("POST", path, body=body)


class ApiTests(ServerTestCase):

    def test_health(self):
        status, _, data = self.get("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"status": "ok"})

    def test_catalog_lists_sample_items(self):
        status, _, data = self.get("/api/catalog")
        self.assertEqual(status, 200)
        skus = [i["sku"] for i in data["items"]]
        self.assertEqual(skus, sorted(skus))
        self.assertIn("BOLT-M8", skus)

    def test_create_and_list_project(self):
        status, _, _ = self.post("/api/projects",
                                 {"project_id": "kitchen-1", "name": "Kitchen"})
        self.assertEqual(status, 201)
        status, _, data = self.get("/api/projects")
        self.assertEqual(status, 200)
        ids = [p["project_id"] for p in data["projects"]]
        self.assertIn("kitchen-1", ids)

    def test_create_project_rejects_bad_input(self):
        status, _, data = self.post("/api/projects", {"project_id": "", "name": "x"})
        self.assertEqual(status, 400)
        self.assertIn("error", data)
        status, _, data = self.post("/api/projects", {"project_id": "k1"})
        self.assertEqual(status, 400)

    def test_create_project_rejects_duplicate(self):
        self.post("/api/projects", {"project_id": "dup-1", "name": "First"})
        status, _, data = self.post("/api/projects",
                                    {"project_id": "dup-1", "name": "Second"})
        self.assertEqual(status, 400)
        self.assertIn("already exists", data["error"])

    def test_save_estimate_totals_and_shortage(self):
        self.post("/api/projects", {"project_id": "est-1", "name": "Bath"})
        body = {
            "catalog": CATALOG,
            "items": [{"sku": "PLY-9MM", "quantity": 2},
                      {"sku": "PAINT-WHT", "quantity": 10}],
            "labor_cents": 25000, "overhead_cents": 4000, "discount_cents": 500,
        }
        status, _, data = self.post("/api/projects/est-1/estimates", body)
        self.assertEqual(status, 201)
        self.assertEqual(data["revision"], 1)
        est = data["estimate"]
        # materials: 2*3250 + 10*1899 = 6500 + 18990 = 25490
        self.assertEqual(est["material_cents"], 25490)
        self.assertEqual(est["total_cents"], 25490 + 25000 + 4000 - 500)
        paint = [i for i in est["quote"]["items"] if i["sku"] == "PAINT-WHT"][0]
        self.assertEqual(paint["shortage"], 2)
        self.assertFalse(est["quote"]["all_available"])

    def test_repeated_skus_combined(self):
        self.post("/api/projects", {"project_id": "est-2", "name": "Deck"})
        body = {
            "catalog": CATALOG,
            "items": [{"sku": "BOLT-M8", "quantity": 100},
                      {"sku": "BOLT-M8", "quantity": 50}],
        }
        status, _, data = self.post("/api/projects/est-2/estimates", body)
        self.assertEqual(status, 201)
        items = data["estimate"]["quote"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["quantity"], 150)
        self.assertEqual(data["estimate"]["material_cents"], 2250)

    def test_malformed_estimate_payloads_rejected_atomically(self):
        self.post("/api/projects", {"project_id": "est-3", "name": "Attic"})
        good = {"catalog": CATALOG, "items": [{"sku": "PLY-9MM", "quantity": 1}]}
        bad_bodies = [
            {**good, "labor_cents": -5},
            {**good, "labor_cents": 1.5},
            {**good, "labor_cents": True},
            {**good, "items": []},
            {**good, "items": [{"sku": "PLY-9MM", "quantity": 0}]},
            {**good, "items": [{"sku": "NOPE", "quantity": 1}]},
            {**good, "catalog": []},
            {**good, "catalog": [dict(CATALOG[0], unit_price_cents=-1)]},
            {**good, "discount_cents": 999999},
        ]
        for body in bad_bodies:
            status, _, data = self.post("/api/projects/est-3/estimates", body)
            self.assertEqual(status, 400, f"expected 400 for {body}")
            self.assertIn("error", data)
        # no partial revisions were created
        status, _, data = self.get("/api/projects/est-3")
        self.assertEqual(status, 200)
        self.assertEqual(data["revisions"], [])

    def test_malformed_json_body(self):
        status, _, _ = self.request("POST", "/api/projects", body="{not json")
        self.assertEqual(status, 400)

    def test_unknown_project_404(self):
        status, _, data = self.get("/api/projects/ghost")
        self.assertEqual(status, 404)
        status, _, _ = self.post("/api/projects/ghost/estimates",
                                 {"catalog": CATALOG,
                                  "items": [{"sku": "PLY-9MM", "quantity": 1}]})
        self.assertEqual(status, 400)

    def test_revision_history_is_immutable(self):
        self.post("/api/projects", {"project_id": "hist-1", "name": "Loft"})
        v1_catalog = [dict(r) for r in CATALOG]
        self.post("/api/projects/hist-1/estimates",
                  {"catalog": v1_catalog,
                   "items": [{"sku": "BOLT-M8", "quantity": 100}]})
        first = self.get("/api/projects/hist-1/estimates?revision=1")[2]
        changed = [dict(r) for r in CATALOG]
        changed[0]["unit_price_cents"] = 99
        self.post("/api/projects/hist-1/estimates",
                  {"catalog": changed,
                   "items": [{"sku": "BOLT-M8", "quantity": 100}]})
        latest_status, _, latest = self.get("/api/projects/hist-1/estimates")
        again_status, _, again = self.get("/api/projects/hist-1/estimates?revision=1")
        self.assertEqual(latest["revision"], 2)
        self.assertEqual(again_status, 200)
        self.assertEqual(first, again)
        self.assertEqual(first["material_cents"], 1500)
        self.assertEqual(latest["material_cents"], 9900)

    def test_report_endpoint(self):
        self.post("/api/projects", {"project_id": "rep-1", "name": "Reported"})
        self.post("/api/projects/rep-1/estimates",
                  {"catalog": CATALOG,
                   "items": [{"sku": "PLY-9MM", "quantity": 2}],
                   "labor_cents": 100})
        status, _, data = self.get("/api/report")
        self.assertEqual(status, 200)
        reported = [p for p in data["projects"] if p["project_id"] == "rep-1"]
        self.assertEqual(len(reported), 1)
        self.assertEqual(reported[0]["total_cents"], 6500 + 100)
        self.assertIn(data["totals"]["projects_reported"] >= 1, (True,))

    def test_csv_export(self):
        self.post("/api/projects", {"project_id": "csv-1", "name": "Export"})
        self.post("/api/projects/csv-1/estimates",
                  {"catalog": CATALOG,
                   "items": [{"sku": "PLY-9MM", "quantity": 3}]})
        status, ctype, text = self.request(
            "GET", "/api/projects/csv-1/estimates/1/export.csv", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("text/csv", ctype)
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sku"], "PLY-9MM")
        self.assertEqual(int(rows[0]["line_total_cents"]), 9750)

    def test_export_unknown_revision_400(self):
        self.post("/api/projects", {"project_id": "csv-2", "name": "NoRev"})
        status, _, _ = self.get("/api/projects/csv-2/estimates/1/export.csv")
        self.assertEqual(status, 400)

    def test_project_id_with_spaces_round_trip(self):
        pid = "Bath 101"
        status, _, _ = self.post("/api/projects", {"project_id": pid, "name": "Spaced"})
        self.assertEqual(status, 201)
        # retrieval with percent-encoded id (spaces -> %20)
        status, _, data = self.get("/api/projects/Bath%20101")
        self.assertEqual(status, 200)
        self.assertEqual(data["project_id"], pid)
        # estimate save via encoded id
        body = {"catalog": CATALOG, "items": [{"sku": "PLY-9MM", "quantity": 1}]}
        status, _, data = self.post("/api/projects/Bath%20101/estimates", body)
        self.assertEqual(status, 201)
        self.assertEqual(data["revision"], 1)
        # revision history and CSV export via encoded id
        status, _, data = self.get("/api/projects/Bath%20101/estimates?revision=1")
        self.assertEqual(status, 200)
        self.assertEqual(data["project_id"], pid)
        status, ctype, text = self.request(
            "GET", "/api/projects/Bath%20101/estimates/1/export.csv", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("text/csv", ctype)
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 1)
        # listing reports the decoded id
        status, _, data = self.get("/api/projects")
        self.assertIn(pid, [p["project_id"] for p in data["projects"]])

    def test_project_id_with_unicode_round_trip(self):
        pid = "Küche-Ünicode-Ω"
        status, _, _ = self.post("/api/projects", {"project_id": pid, "name": "Unicode"})
        self.assertEqual(status, 201)
        import urllib.parse
        encoded = urllib.parse.quote(pid)
        status, _, data = self.get(f"/api/projects/{encoded}")
        self.assertEqual(status, 200)
        self.assertEqual(data["project_id"], pid)
        body = {"catalog": CATALOG, "items": [{"sku": "BOLT-M8", "quantity": 5}]}
        status, _, data = self.post(f"/api/projects/{encoded}/estimates", body)
        self.assertEqual(status, 201)
        self.assertEqual(data["estimate"]["material_cents"], 75)
        status, _, text = self.request(
            "GET", f"/api/projects/{encoded}/estimates/1/export.csv", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("BOLT-M8", text)

    def test_unknown_api_endpoint_404(self):
        status, _, data = self.get("/api/nope")
        self.assertEqual(status, 404)


class FrontendTests(ServerTestCase):

    def test_index_and_assets_served(self):
        for path, ctype in [("/", "text/html"), ("/app.js", "javascript"),
                            ("/style.css", "text/css")]:
            status, got_type, body = self.request("GET", path, raw=True)
            self.assertEqual(status, 200, path)
            self.assertIn(ctype, got_type)
            self.assertTrue(body.strip())

    def test_frontend_escapes_user_text(self):
        # The frontend must render user-entered strings via textContent /
        # escaping helpers; verify the escape helper exists in served JS and
        # that HTML source does not inline dynamic data.
        status, _, body = self.request("GET", "/app.js", raw=True)
        self.assertEqual(status, 200)
        self.assertIn("textContent", body)
        self.assertNotIn("innerHTML = \"<", body)

    def test_path_traversal_blocked(self):
        status, _, _ = self.request("GET", "/../projects.py", raw=True)
        self.assertIn(status, (403, 404))


if __name__ == "__main__":
    unittest.main()