"""Leave-Now countdown + What-if simulator tests.

Countdown math (already above / crossing soon / not rising / officer),
what-if monotonicity (more rain never lowers depth or risk), base-data
immutability, and API validation + honesty labelling.
Run: python3 -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db as db_module
from app.data import DEFAULT_SCENARIO, SEGMENTS
from app.db import init_db
from app.leave_now import leave_now, scenario_with_extra, what_if
from app.risk_engine import assess_all
from app.server import Handler

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)


def fake_seg(current, forecast60, **over):
    seg = {"id": "velachery", "name": "Velachery",
           "water_depth_cm": current,
           "forecast": {"30_min_cm": (current + forecast60) / 2,
                        "60_min_cm": forecast60,
                        "120_min_cm": forecast60},
           "risk_score": 73.4, "risk_level": "HIGH",
           "priority_score": 70.0,
           "recommended_action": "Pre-position pumps"}
    seg.update(over)
    return seg


class CountdownMathTest(unittest.TestCase):
    def test_already_above_limit_is_do_not_go(self):
        # Velachery-like: 24 cm now, elderly limit 10 cm.
        out = leave_now(fake_seg(24, 25.6), "elderly", now=NOW)
        self.assertEqual(out["state"], "DO_NOT_GO")
        self.assertEqual(out["minutes_to_limit"], 0)
        self.assertIn("already above your limit", out["headline"])

    def test_crossing_within_30_min_is_leave_now(self):
        # Student limit 30, now 28, rising 6 cm/hr -> 20 min.
        out = leave_now(fake_seg(28, 34), "student", now=NOW)
        self.assertEqual(out["state"], "LEAVE_NOW")
        self.assertEqual(out["minutes_to_limit"], 20)
        self.assertTrue(out["leave_before"].startswith("2027-01-01T12:20"))

    def test_crossing_within_3h_is_leave_before_with_clock(self):
        # Student limit 30, now 24, rising 6 cm/hr -> 60 min.
        out = leave_now(fake_seg(24, 30), "student", now=NOW)
        self.assertEqual(out["state"], "LEAVE_BEFORE")
        self.assertEqual(out["minutes_to_limit"], 60)
        self.assertTrue(out["leave_before"].startswith("2027-01-01T13:00"))

    def test_not_rising_is_safe_window(self):
        out = leave_now(fake_seg(8, 6), "student", now=NOW)
        self.assertEqual(out["state"], "SAFE_WINDOW")
        self.assertIsNone(out["minutes_to_limit"])
        self.assertIn("next 3 hours", out["detail"])

    def test_slow_rise_beyond_3h_is_safe_window(self):
        # Velachery base trend: 24 -> 25.6 (1.6 cm/hr), student limit 30
        # crosses in 225 min, beyond the 3-hour window.
        out = leave_now(fake_seg(24, 25.6), "student", now=NOW)
        self.assertEqual(out["state"], "SAFE_WINDOW")
        self.assertEqual(out["minutes_to_limit"], 225)

    def test_persona_difference_same_street(self):
        seg = fake_seg(24, 30)  # rising 6 cm/hr
        elderly = leave_now(seg, "elderly", now=NOW)
        student = leave_now(seg, "student", now=NOW)
        ambulance = leave_now(seg, "ambulance", now=NOW)
        self.assertEqual(elderly["state"], "DO_NOT_GO")
        self.assertEqual(student["minutes_to_limit"], 60)
        self.assertEqual(ambulance["minutes_to_limit"], 110)

    def test_officer_gets_queue_priority_not_personal_limit(self):
        out = leave_now(fake_seg(24, 30), "officer", now=NOW)
        self.assertEqual(out["state"], "ACT_ON_QUEUE")
        self.assertIsNone(out["safe_limit_cm"])
        self.assertEqual(out["priority_score"], 70.0)
        # Impassable (45 cm) at 6 cm/hr from 24 cm -> 210 min.
        self.assertEqual(out["minutes_to_impassable"], 210)

    def test_honesty_labels_present(self):
        out = leave_now(fake_seg(24, 30), "student",
                        extra_rain_mm=50, now=NOW)
        self.assertTrue(out["is_simulation"])
        self.assertIn("SIMULATION", out["simulation_label"])
        self.assertIn("not live data", out["simulation_label"])
        self.assertIn("not a guarantee", out["disclaimer"])
        self.assertIn("simulated", out["data_source"])


class WhatIfTest(unittest.TestCase):
    def test_more_rain_never_lowers_depth_or_risk(self):
        base = {z["id"]: z for z in
                what_if(DEFAULT_SCENARIO, "student", 0, now=NOW)["zones"]}
        for extra in (25, 50, 100):
            sim = {z["id"]: z for z in what_if(
                DEFAULT_SCENARIO, "student", extra, now=NOW)["zones"]}
            for zone_id, zone in sim.items():
                self.assertGreaterEqual(
                    zone["forecast_60_min_cm"],
                    base[zone_id]["forecast_60_min_cm"], zone_id)
                self.assertGreaterEqual(
                    zone["risk_score"], base[zone_id]["risk_score"], zone_id)
            base = sim

    def test_what_if_pulls_student_countdown_in(self):
        def vel(extra):
            zones = what_if(DEFAULT_SCENARIO, "student", extra,
                            now=NOW)["zones"]
            return next(z for z in zones if z["id"] == "velachery")
        self.assertEqual(vel(0)["leave_now_state"], "SAFE_WINDOW")
        self.assertEqual(vel(50)["leave_now_state"], "LEAVE_BEFORE")
        self.assertEqual(vel(50)["minutes_to_limit"], 60)
        self.assertLess(vel(100)["minutes_to_limit"], 60)

    def test_base_scenario_and_data_not_mutated(self):
        scenario = dict(DEFAULT_SCENARIO)
        before = [dict(s) for s in SEGMENTS]
        what_if(scenario, "elderly", 100, now=NOW)
        scenario_with_extra(scenario, 100)
        self.assertEqual(scenario, DEFAULT_SCENARIO)
        self.assertEqual([dict(s) for s in SEGMENTS], before)
        # Resetting (extra=0) reproduces the original assessment exactly.
        reset = {z["id"]: z["risk_score"] for z in
                 what_if(DEFAULT_SCENARIO, "student", 0, now=NOW)["zones"]}
        original = {s["id"]: s["risk_score"]
                    for s in assess_all(DEFAULT_SCENARIO)}
        self.assertEqual(reset, original)

    def test_what_if_summary_and_simulation_label(self):
        out = what_if(DEFAULT_SCENARIO, "elderly", 50, now=NOW)
        self.assertTrue(out["is_simulation"])
        self.assertIn("SIMULATION", out["simulation_label"])
        self.assertEqual(len(out["zones"]), 17)
        self.assertGreaterEqual(out["summary"]["do_not_go_zones"], 1)
        plain = what_if(DEFAULT_SCENARIO, "elderly", 0, now=NOW)
        self.assertFalse(plain["is_simulation"])
        self.assertIsNone(plain["simulation_label"])


class LeaveNowApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "leave-now-test.db"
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

    def call(self, path):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_leave_now_endpoint_persona_contrast(self):
        status, data = self.call(
            "/api/leave-now?zone=velachery&persona=elderly")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["leave_now"]["state"], "DO_NOT_GO")
        status, data = self.call(
            "/api/leave-now?zone=velachery&persona=student"
            "&extra_rain_mm=50")
        self.assertEqual(status, 200, data)
        ln = data["leave_now"]
        self.assertEqual(ln["state"], "LEAVE_BEFORE")
        self.assertEqual(ln["minutes_to_limit"], 60)
        self.assertTrue(ln["is_simulation"])
        self.assertTrue(ln["leave_before"])

    def test_what_if_endpoint(self):
        status, data = self.call(
            "/api/what-if?persona=student&extra_rain_mm=50")
        self.assertEqual(status, 200, data)
        self.assertEqual(len(data["zones"]), 17)
        self.assertIn("SIMULATION", data["simulation_label"])
        vel = next(z for z in data["zones"] if z["id"] == "velachery")
        self.assertGreater(vel["forecast_60_min_cm"], 25.6)

    def test_validation_errors_are_structured(self):
        for path, field in (
                ("/api/leave-now?zone=atlantis", "zone"),
                ("/api/leave-now?persona=wizard", "persona"),
                ("/api/leave-now?extra_rain_mm=500", "extra_rain_mm"),
                ("/api/leave-now?extra_rain_mm=lots", "extra_rain_mm"),
                ("/api/what-if?extra_blockage_pct=90",
                 "extra_blockage_pct")):
            status, data = self.call(path)
            self.assertEqual(status, 400, (path, data))
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"]["field"], field)

    def test_openapi_lists_new_endpoints(self):
        status, data = self.call("/api/openapi.json")
        self.assertEqual(status, 200)
        self.assertIn("/api/leave-now", data["paths"])
        self.assertIn("/api/what-if", data["paths"])


if __name__ == "__main__":
    unittest.main()
