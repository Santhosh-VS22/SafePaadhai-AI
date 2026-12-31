"""V3 integration tests: backend + DB + auth + ML + error handling.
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
from app.db import connect, init_db
from app.ml import classify_hazard_text, model_card, predict_impassable
from app.server import Handler


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "test.db"
        db_module.DB_PATH = cls.db_path
        init_db(cls.db_path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, token=None, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {token}"} if token else {}),
                     **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def login(self, email="officer@safepaadhai.demo", password="Officer@123"):
        status, data = self.call("POST", "/api/auth/login",
                                 {"email": email, "password": password})
        self.assertEqual(status, 200, data)
        return data["token"]

    # ---------------------------------------------------------- health/core
    def test_health_reports_db_and_ml(self):
        status, data = self.call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["database"], "sqlite-ok")
        self.assertTrue(data["ml_model"])

    def test_segments_include_ml_and_explainable_score(self):
        status, data = self.call("GET", "/api/segments")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["segments"]), 17)
        vel = next(s for s in data["segments"] if s["id"] == "velachery")
        self.assertTrue(vel["ml"]["available"])
        self.assertTrue(0 <= vel["ml"]["probability_impassable_60min"] <= 1)
        self.assertEqual(len(vel["top_factors"]), 3)

    def test_persona_verdict_differs_by_persona(self):
        _, student = self.call("GET", "/api/segments/velachery?persona=student")
        _, elderly = self.call("GET", "/api/segments/velachery?persona=elderly")
        self.assertEqual(student["segment"]["persona_verdict"]["verdict"], "CAUTION")
        self.assertEqual(elderly["segment"]["persona_verdict"]["verdict"], "DO_NOT_GO")

    def test_unknown_zone_404_and_bad_persona_400(self):
        self.assertEqual(self.call("GET", "/api/segments/atlantis")[0], 404)
        self.assertEqual(self.call("GET", "/api/segments/velachery?persona=alien")[0], 400)

    def test_route_and_alerts_tamil(self):
        status, data = self.call("GET", "/api/route?from=semmancheri&to=anna-nagar")
        self.assertEqual(status, 200)
        self.assertEqual(data["route"]["path"][0], "semmancheri")
        status, data = self.call("GET", "/api/alerts?lang=ta")
        self.assertEqual(status, 200)
        self.assertTrue(any("\u0b80" <= ch <= "\u0bff"
                            for a in data["alerts"] for ch in a["message"]))
        self.assertEqual(self.call("GET", "/api/alerts?lang=xx")[0], 400)

    # ---------------------------------------------------------- auth
    def test_register_login_me_logout(self):
        status, data = self.call("POST", "/api/auth/register", {
            "name": "Test User", "email": "test@example.com",
            "password": "Password123", "persona": "parent"})
        self.assertEqual(status, 201, data)
        token = data["token"]
        status, me = self.call("GET", "/api/auth/me", token=token)
        self.assertEqual(me["user"]["email"], "test@example.com")
        self.assertEqual(self.call("POST", "/api/auth/logout", {}, token=token)[0], 200)
        self.assertEqual(self.call("GET", "/api/auth/me", token=token)[0], 401)

    def test_register_validation_and_duplicate(self):
        self.assertEqual(self.call("POST", "/api/auth/register", {
            "name": "X", "email": "not-an-email", "password": "Password123"})[0], 400)
        self.assertEqual(self.call("POST", "/api/auth/register", {
            "name": "Weak", "email": "weak@example.com", "password": "short"})[0], 400)
        self.assertEqual(self.call("POST", "/api/auth/register", {
            "name": "Dup", "email": "officer@safepaadhai.demo",
            "password": "Password123"})[0], 409)

    def test_login_wrong_password_401(self):
        status, data = self.call("POST", "/api/auth/login", {
            "email": "officer@safepaadhai.demo", "password": "WrongPass123"})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"]["code"], "invalid_credentials")

    # ---------------------------------------------------------- reports/SOS
    def test_report_ai_classification_and_persistence(self):
        status, data = self.call("POST", "/api/reports", {
            "zone_id": "velachery",
            "description": "manhole cover missing open hole near bus stop"})
        self.assertEqual(status, 201, data)
        self.assertEqual(data["hazard"], "open manhole")
        self.assertGreater(data["ai_classification"]["confidence"], 0.5)
        # Persisted in DB, survives a fresh connection
        with connect(self.db_path) as conn:
            row = conn.execute("SELECT * FROM reports WHERE id=?",
                               (data["report_id"],)).fetchone()
        self.assertEqual(row["hazard"], "open manhole")

    def test_report_invalid_inputs(self):
        self.assertEqual(self.call("POST", "/api/reports",
                                   {"zone_id": "atlantis", "hazard": "waterlogging"})[0], 400)
        self.assertEqual(self.call("POST", "/api/reports",
                                   {"zone_id": "velachery", "hazard": "aliens"})[0], 400)
        self.assertEqual(self.call("POST", "/api/reports",
                                   {"zone_id": "velachery"})[0], 400)

    def test_officer_can_acknowledge_citizen_cannot(self):
        _, report = self.call("POST", "/api/reports",
                              {"zone_id": "madipakkam", "hazard": "blocked drain"})
        rid = report["report_id"]
        citizen = self.login("citizen@safepaadhai.demo", "Citizen@123")
        self.assertEqual(self.call("PATCH", f"/api/reports/{rid}",
                                   {"status": "acknowledged"}, token=citizen)[0], 403)
        officer = self.login()
        status, data = self.call("PATCH", f"/api/reports/{rid}",
                                 {"status": "acknowledged"}, token=officer)
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "acknowledged")
        with connect(self.db_path) as conn:
            audit_rows = conn.execute(
                "SELECT COUNT(*) c FROM audit_log WHERE entity='reports'").fetchone()["c"]
        self.assertGreaterEqual(audit_rows, 1)

    def test_sos_saved_and_officer_only_listing(self):
        status, data = self.call("POST", "/api/sos", {
            "zone_id": "perumbakkam", "need": "Medical help", "persona": "elderly"})
        self.assertEqual(status, 201, data)
        self.assertIn("Perumbakkam", data["message"])
        self.assertEqual(self.call("GET", "/api/sos")[0], 401)
        status, listing = self.call("GET", "/api/sos", token=self.login())
        self.assertEqual(status, 200)
        self.assertTrue(any(s["id"] == data["sos_id"] for s in listing["sos"]))
        self.assertEqual(self.call("POST", "/api/sos",
                                   {"zone_id": "perumbakkam", "need": "Pizza"})[0], 400)

    # ---------------------------------------------------------- ML / sensors
    def test_classify_endpoint_english_and_tamil_transliteration(self):
        _, en = self.call("POST", "/api/classify",
                          {"text": "electric wire fallen in water sparking"})
        self.assertEqual(en["classification"]["hazard"], "electrical hazard")
        _, ta = self.call("POST", "/api/classify",
                          {"text": "saakadai adaichiruku thanni pogala"})
        self.assertEqual(ta["classification"]["hazard"], "blocked drain")

    def test_predict_endpoint_and_model_card(self):
        status, data = self.call("POST", "/api/predict", {"zone_id": "velachery"})
        self.assertEqual(status, 200)
        self.assertIn("probability_impassable_60min", data["ml"])
        _, card = self.call("GET", "/api/model")
        self.assertIn("synthetic", card["model_card"]["warning"].lower())

    def test_sensor_ingest_requires_device_key_and_validates(self):
        payload = {"zone_id": "semmancheri", "rainfall_mm_hr": 55,
                   "water_depth_cm": 14, "blockage": 0.4, "battery_pct": 90}
        self.assertEqual(self.call("POST", "/api/sensors/ingest", payload)[0], 401)
        status, _ = self.call("POST", "/api/sensors/ingest", payload,
                              headers={"X-Device-Key": "demo-device-key-change-me"})
        self.assertEqual(status, 201)
        bad = {**payload, "blockage": 7}
        self.assertEqual(self.call("POST", "/api/sensors/ingest", bad,
                                   headers={"X-Device-Key": "demo-device-key-change-me"})[0], 400)

    def test_feedback_validation(self):
        self.assertEqual(self.call("POST", "/api/feedback",
                                   {"rating": 9, "message": "great"})[0], 400)
        self.assertEqual(self.call("POST", "/api/feedback",
                                   {"rating": 5, "message": "Judge demo is excellent"})[0], 201)

    def test_unknown_route_404_structured(self):
        status, data = self.call("GET", "/api/nope")
        self.assertEqual(status, 404)
        self.assertFalse(data["ok"])


class MlUnitTests(unittest.TestCase):
    def test_ml_probability_rises_with_depth(self):
        base = {"water_depth_cm": 5, "blockage": 0.3, "effective_blockage": 0.3,
                "drain_capacity": 0.6, "elevation_m": 4, "hazards": []}
        scenario = {"rainfall_mm_hr": 40, "tide_m": 0.9}
        low = predict_impassable(base, scenario)["probability_impassable_60min"]
        high = predict_impassable({**base, "water_depth_cm": 40},
                                  scenario)["probability_impassable_60min"]
        self.assertGreater(high, low)

    def test_hazard_classifier_empty_text(self):
        result = classify_hazard_text("12345 !!!")
        self.assertIsNone(result["hazard"])

    def test_model_card_discloses_synthetic(self):
        self.assertIn("SYNTHETIC", model_card()["trained_on"].upper())


if __name__ == "__main__":
    unittest.main()
