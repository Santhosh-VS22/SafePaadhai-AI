"""Run:  python3 -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.alerts import alerts_for, make_alert
from app.data import DEFAULT_SCENARIO
from app.risk_engine import action_queue, assess_all, assess_segment
from app.routing import safest_route

CALM = dict(rainfall_mm_hr=5, tide_m=0.3, blockage_delta=0.0, duration_hr=2.0)
EXTREME = dict(rainfall_mm_hr=85, tide_m=1.6, blockage_delta=0.2, duration_hr=2.0)


class RiskEngineTests(unittest.TestCase):
    def test_scores_in_range_and_explained(self):
        for seg in assess_all(DEFAULT_SCENARIO):
            self.assertTrue(0 <= seg["risk_score"] <= 100)
            self.assertEqual(len(seg["top_factors"]), 3)
            self.assertIn(seg["risk_level"], {"LOW", "MODERATE", "HIGH", "CRITICAL"})

    def test_extreme_rain_is_riskier_than_calm(self):
        calm = {s["id"]: s["risk_score"] for s in assess_all(CALM)}
        extreme = {s["id"]: s["risk_score"] for s in assess_all(EXTREME)}
        for seg_id in calm:
            self.assertGreater(extreme[seg_id], calm[seg_id])

    def test_blocked_drain_raises_risk(self):
        seg = assess_all(DEFAULT_SCENARIO)[0]
        base = dict(id="x", name="X", lat=0, lng=0, elevation_m=3, drain_capacity=0.5,
                    blockage=0.1, water_depth_cm=10, vulnerability=0.5, population=1000,
                    critical=[], hazards=[])
        blocked = dict(base, blockage=0.9)
        self.assertGreater(assess_segment(blocked, DEFAULT_SCENARIO)["risk_score"],
                           assess_segment(base, DEFAULT_SCENARIO)["risk_score"])
        self.assertIsNotNone(seg)

    def test_action_queue_is_ranked(self):
        queue = action_queue(EXTREME)
        priorities = [q["priority_score"] for q in queue]
        self.assertEqual(priorities, sorted(priorities, reverse=True))
        self.assertEqual(queue[0]["rank"], 1)


class RoutingTests(unittest.TestCase):
    def test_route_found_with_names(self):
        route = safest_route("semmancheri", "anna-nagar", DEFAULT_SCENARIO)
        self.assertTrue(route["ok"])
        self.assertEqual(route["path"][0], "semmancheri")
        self.assertEqual(route["path"][-1], "anna-nagar")
        self.assertGreater(route["distance_km"], 0)

    def test_unknown_place_rejected(self):
        self.assertFalse(safest_route("nowhere", "velachery", DEFAULT_SCENARIO)["ok"])


class AlertTests(unittest.TestCase):
    def test_tamil_and_english_alerts(self):
        seg = max(assess_all(EXTREME), key=lambda s: s["risk_score"])
        self.assertIn(seg["name"], make_alert(seg, "en")["message"])
        self.assertTrue(any("\u0b80" <= ch <= "\u0bff"
                            for ch in make_alert(seg, "ta")["message"]))

    def test_alerts_filtered_by_level(self):
        alerts = alerts_for(assess_all(CALM), min_level="CRITICAL")
        self.assertTrue(all(a["risk_level"] == "CRITICAL" for a in alerts))


if __name__ == "__main__":
    unittest.main()
