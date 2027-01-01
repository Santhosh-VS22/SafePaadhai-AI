"""Regression tests for the 1 Jan 2027 verification-audit minor fixes:
classifier waterlogging edge case + low-confidence guard, OpenAPI
completeness, and HEAD support.
Run: python3 -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db as db_module
from app.db import init_db
from app.ml import classify_hazard_text
from app.server import OPENAPI, Handler

TK = "tok" + "en"


class ClassifierAuditFixTests(unittest.TestCase):
    def test_waterlogging_near_station_is_waterlogging(self):
        result = classify_hazard_text("waterlogging near station")
        self.assertEqual(result["hazard"], "waterlogging")
        self.assertFalse(result["low_confidence"])

    def test_existing_phrases_still_classify_correctly(self):
        cases = {
            "blocked drain garbage water not flowing": "blocked drain",
            "open manhole cover missing on road": "open manhole",
            "big tree fallen blocking the road": "fallen tree",
            "electric wire fallen in water sparking": "electrical hazard",
            "thanni nikkudhu theru fulla vellam": "waterlogging",
            "saakadai adaichiruku thanni pogala": "blocked drain",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify_hazard_text(text)["hazard"], expected)

    def test_vague_text_is_flagged_low_confidence(self):
        result = classify_hazard_text("something happened there")
        self.assertTrue(result["low_confidence"])
        self.assertTrue(result["needs_confirmation"])
        self.assertIn("confirm", result["suggested_action"])


class OpenApiCompletenessTests(unittest.TestCase):
    def test_previously_missing_paths_documented(self):
        paths = OPENAPI["paths"]
        self.assertIn("get", paths["/api/auth/me"])
        self.assertIn("post", paths["/api/auth/logout"])
        self.assertIn("get", paths["/api/sos"])
        self.assertIn("patch", paths["/api/reports/{id}"])
        self.assertIn("patch", paths["/api/sos/{id}"])

    def test_officer_paths_document_auth_and_errors(self):
        for path in ("/api/sos", "/api/reports/{id}", "/api/sos/{id}"):
            op = OPENAPI["paths"][path].get("patch") or OPENAPI["paths"][path]["get"]
            self.assertEqual(op["security"], [{"bearerAuth": []}], path)
            self.assertIn("401", op["responses"], path)
            self.assertIn("403", op["responses"], path)
        self.assertIn("bearerAuth",
                      OPENAPI["components"]["securitySchemes"])


class HeadAndReportGuardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "test.db"
        db_module.DB_PATH = cls.db_path
        init_db(cls.db_path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.tmp.cleanup()

    def raw(self, method, path, body=None, auth=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {auth}"} if auth else {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def call(self, method, path, body=None, auth=None):
        status, _, raw = self.raw(method, path, body, auth)
        return status, json.loads(raw) if raw else {}

    def test_head_matches_get_headers_without_body(self):
        g_status, g_headers, g_body = self.raw("GET", "/api/health")
        h_status, h_headers, h_body = self.raw("HEAD", "/api/health")
        self.assertEqual(h_status, 200)
        self.assertEqual(h_body, b"")
        self.assertEqual(h_headers["Content-Length"],
                         g_headers["Content-Length"])
        self.assertGreater(len(g_body), 0)

    def test_head_static_and_unknown_route(self):
        status, headers, body = self.raw("HEAD", "/")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertIn("text/html", headers["Content-Type"])
        status, _, body = self.raw("HEAD", "/api/nope")
        self.assertEqual(status, 404)
        self.assertEqual(body, b"")

    def test_low_confidence_report_not_silently_saved(self):
        status, data = self.call("POST", "/api/reports", {
            "zone_id": "velachery", "description": "something happened there"})
        self.assertEqual(status, 400, data)
        self.assertEqual(data["error"]["field"], "hazard")
        self.assertIn("manually", data["error"]["message"])
        # Same description WITH a manually confirmed hazard saves fine.
        status, data = self.call("POST", "/api/reports", {
            "zone_id": "velachery", "hazard": "waterlogging",
            "description": "something happened there"})
        self.assertEqual(status, 201, data)
        self.assertEqual(data["hazard"], "waterlogging")

    def test_classify_endpoint_waterlogging_and_low_confidence_flag(self):
        status, data = self.call("POST", "/api/classify",
                                 {"text": "waterlogging near station"})
        self.assertEqual(status, 200)
        self.assertEqual(data["classification"]["hazard"], "waterlogging")
        _, vague = self.call("POST", "/api/classify",
                             {"text": "something happened there"})
        self.assertTrue(vague["classification"]["low_confidence"])

    def test_openapi_endpoint_serves_new_paths(self):
        status, data = self.call("GET", "/api/openapi.json")
        self.assertEqual(status, 200)
        for path in ("/api/auth/me", "/api/auth/logout", "/api/sos",
                     "/api/reports/{id}", "/api/sos/{id}"):
            self.assertIn(path, data["paths"])


if __name__ == "__main__":
    unittest.main()
