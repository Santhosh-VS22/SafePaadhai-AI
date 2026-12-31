"""Geographical risk-intelligence tests: locations, nearby, GeoJSON
risk zones, history labelling, route comparison, live-data honesty.
Run: python3 -m unittest discover -s tests -v
"""
import json
import os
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
from app.geo import CATEGORY_COLOURS, haversine_km
from app.server import Handler


class GeoApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "geo-test.db"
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

    def call(self, method, path, body=None, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    # ---------------------------------------------------------- locations
    def test_locations_all_zones_with_coords_category_and_source(self):
        status, data = self.call("GET", "/api/locations")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["count"], 17)
        vel = next(x for x in data["locations"] if x["id"] == "velachery")
        self.assertAlmostEqual(vel["lat"], 12.981, places=3)
        self.assertAlmostEqual(vel["lng"], 80.218, places=3)
        self.assertIn(vel["risk_category"], CATEGORY_COLOURS)
        self.assertEqual(vel["colour"], CATEGORY_COLOURS[vel["risk_category"]])
        self.assertIn("demo", vel["data_source"].lower())
        self.assertTrue(vel["last_updated"])
        self.assertIn("60_min_cm", vel["forecast_depth_cm"])

    def test_location_detail_factors_reports_precautions(self):
        # Seed a real DB report so detail must surface it.
        status, created = self.call("POST", "/api/reports", {
            "zone_id": "velachery", "hazard": "open manhole",
            "description": "open manhole near station"})
        self.assertEqual(status, 201, created)
        status, data = self.call("GET", "/api/locations/velachery")
        self.assertEqual(status, 200, data)
        loc = data["location"]
        self.assertEqual(loc["name"], "Velachery")
        self.assertTrue(loc["risk_factors"])
        self.assertTrue(loc["precautions"])
        self.assertTrue(any(r["hazard"] == "open manhole"
                            for r in loc["recent_reports"]))
        self.assertEqual(self.call("GET", "/api/locations/atlantis")[0], 404)

    # ---------------------------------------------------------- nearby
    def test_nearby_sorted_by_distance_and_within_radius(self):
        # Centre exactly on Velachery.
        status, data = self.call(
            "GET", "/api/nearby?lat=12.981&lng=80.218&radius_km=8")
        self.assertEqual(status, 200, data)
        self.assertGreaterEqual(data["count"], 3)
        distances = [n["distance_km"] for n in data["nearby"]]
        self.assertEqual(distances, sorted(distances))
        self.assertTrue(all(d <= 8 for d in distances))
        self.assertEqual(data["nearby"][0]["id"], "velachery")
        self.assertAlmostEqual(data["nearby"][0]["distance_km"], 0.0, places=2)

    def test_nearby_validation_structured_errors(self):
        for path in ("/api/nearby",                       # missing lat/lng
                     "/api/nearby?lat=abc&lng=80.2",     # not a number
                     "/api/nearby?lat=999&lng=80.2",     # out of range
                     "/api/nearby?lat=13&lng=80.2&radius_km=0",
                     "/api/nearby?lat=13&lng=80.2&radius_km=5000"):
            status, data = self.call("GET", path)
            self.assertEqual(status, 400, (path, data))
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"]["code"], "validation_error")

    def test_haversine_known_distance(self):
        # Velachery -> Guindy is roughly 3 km great-circle.
        d = haversine_km(12.981, 80.218, 13.006, 80.220)
        self.assertTrue(2.5 < d < 3.5, d)
        self.assertEqual(haversine_km(13, 80, 13, 80), 0)

    # ---------------------------------------------------------- risk zones
    def test_risk_zones_geojson_shape_and_counts(self):
        status, data = self.call("GET", "/api/risk-zones")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertEqual(len(data["features"]), 17)
        self.assertEqual(sum(data["category_counts"].values()), 17)
        feat = next(f for f in data["features"]
                    if f["properties"]["id"] == "velachery")
        self.assertEqual(feat["geometry"]["type"], "Point")
        self.assertEqual(feat["geometry"]["coordinates"], [80.218, 12.981])
        self.assertIn("demo", data["data_source"].lower())

    # ---------------------------------------------------------- history
    def test_history_demo_labelled_when_no_readings(self):
        status, data = self.call("GET", "/api/history?zone=adyar")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["source"], "demo")
        self.assertTrue(data["is_demo"])
        self.assertIn("demo", data["note"].lower())
        self.assertGreaterEqual(len(data["points"]), 20)
        self.assertTrue(all("timestamp" in p and "risk_score" in p
                            for p in data["points"]))
        # Deterministic: same zone, same demo scores on repeat call.
        _, again = self.call("GET", "/api/history?zone=adyar")
        self.assertEqual([p["risk_score"] for p in data["points"]],
                         [p["risk_score"] for p in again["points"]])

    def test_history_uses_db_readings_when_present(self):
        status, _ = self.call("POST", "/api/sensors/ingest", {
            "zone_id": "chromepet", "rainfall_mm_hr": 50,
            "water_depth_cm": 18, "blockage": 0.4, "source": "simulated-sensor"},
            headers={"X-Device-Key": "demo-device-key-change-me"})
        self.assertEqual(status, 201)
        status, data = self.call("GET", "/api/history?zone=chromepet")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["source"], "database sensor_readings")
        self.assertTrue(data["is_demo"])  # simulated source stays labelled
        self.assertTrue(any(p["water_depth_cm"] == 18 for p in data["points"]))

    def test_history_validation(self):
        self.assertEqual(self.call("GET", "/api/history")[0], 400)
        self.assertEqual(self.call("GET", "/api/history?zone=atlantis")[0], 404)
        self.assertEqual(
            self.call("GET", "/api/history?zone=adyar&hours=9999")[0], 400)

    # ---------------------------------------------------------- routes
    def test_routes_compare_safest_vs_shortest_with_disclaimer(self):
        status, data = self.call(
            "GET", "/api/routes/compare?from=semmancheri&to=anna-nagar")
        self.assertEqual(status, 200, data)
        rec, alt = data["recommended"], data["alternative"]
        self.assertEqual(rec["path"][0], "semmancheri")
        self.assertEqual(rec["path"][-1], "anna-nagar")
        self.assertLessEqual(rec["max_risk"], alt["max_risk"])
        self.assertIn("avg_risk", rec)
        self.assertIn("high_risk_zones", rec)
        self.assertIn("warnings", alt)
        self.assertTrue(rec["google_maps_url"].startswith(
            "https://www.google.com/maps/dir/"))
        self.assertIn("NOT a guarantee", data["disclaimer"])
        self.assertIn("demo", data["data_source"].lower())

    def test_routes_compare_validation(self):
        self.assertEqual(self.call("GET", "/api/routes/compare")[0], 400)
        self.assertEqual(
            self.call("GET", "/api/routes/compare?from=semmancheri")[0], 400)
        self.assertEqual(
            self.call("GET",
                      "/api/routes/compare?from=atlantis&to=anna-nagar")[0], 400)

    # ---------------------------------------------------------- live data
    def test_live_data_demo_labelling_no_fake_live(self):
        for var in ("SAFEPAADHAI_WEATHER_ENDPOINT", "SAFEPAADHAI_WEATHER_API_KEY",
                    "SAFEPAADHAI_RAINFALL_API_KEY"):
            os.environ.pop(var, None)
        status, data = self.call("GET", "/api/live-data")
        self.assertEqual(status, 200, data)
        self.assertFalse(data["any_live"])
        for name in ("rainfall", "weather", "waterlogging_sensors",
                     "citizen_reports", "authority_reports"):
            self.assertIn(name, data["sources"])
            self.assertFalse(data["sources"][name]["is_live"], name)
            self.assertTrue(data["sources"][name]["last_updated"], name)
        self.assertEqual(data["sources"]["weather"]["status"], "demo")
        self.assertIn("never", data["note"].lower())

    def test_live_data_weather_feed_failure_falls_back_to_demo(self):
        os.environ["SAFEPAADHAI_WEATHER_ENDPOINT"] = "http://127.0.0.1:9/weather"
        os.environ["SAFEPAADHAI_WEATHER_API_KEY"] = "test-key-not-real"
        try:
            status, data = self.call("GET", "/api/live-data")
        finally:
            os.environ.pop("SAFEPAADHAI_WEATHER_ENDPOINT", None)
            os.environ.pop("SAFEPAADHAI_WEATHER_API_KEY", None)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["sources"]["weather"]["status"], "demo_fallback")
        self.assertFalse(data["sources"]["weather"]["is_live"])

    # ---------------------------------------------------------- openapi
    def test_openapi_lists_geo_endpoints(self):
        status, data = self.call("GET", "/api/openapi.json")
        self.assertEqual(status, 200)
        for path in ("/api/locations", "/api/locations/{id}", "/api/nearby",
                     "/api/risk-zones", "/api/history",
                     "/api/routes/compare", "/api/live-data"):
            self.assertIn(path, data["paths"])


if __name__ == "__main__":
    unittest.main()
