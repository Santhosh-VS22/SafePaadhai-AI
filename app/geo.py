"""Geographical risk-intelligence layer for SafePaadhai AI.

Turns the existing explainable risk scores into map-ready data:
locations, nearby search (haversine), GeoJSON risk zones, historical
trends, route comparison and live-data source status.

Honesty rules (same as the rest of the project):
- Zone coordinates are approximate area centroids (app/data.py).
- Sensor/risk values are SIMULATED demo data unless a real feed is
  configured via environment variables; every payload carries a
  ``data_source`` label saying so. Demo data is never called "live".
- A recommended route is the lowest-risk option we can compute from
  available data — it is never claimed to be completely safe.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import urllib.request
from datetime import datetime, timedelta, timezone

from .risk_engine import risk_level
from .routing import safest_route, shortest_route

# Category thresholds are exactly the existing risk levels
# (app/risk_engine.risk_level): >=75 CRITICAL, >=55 HIGH,
# >=35 MODERATE, else LOW.
CATEGORY_COLOURS = {
    "CRITICAL": "#ff3b57",   # red
    "HIGH": "#ff7a1a",       # orange
    "MODERATE": "#ffb020",   # yellow
    "LOW": "#2ed573",        # green
}

DATA_SOURCE_DEMO = "demo (simulated sensors, approximate zone centroids)"
ROUTE_DISCLAIMER = (
    "Recommendation is based on available risk data (simulated demo "
    "sensors in this build) and road-network estimates. It is the "
    "lowest-risk option we can compute — NOT a guarantee that the "
    "route is completely safe. Always follow official IMD / municipal "
    "advisories and avoid driving or walking through floodwater."
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def category(score: float) -> str:
    return risk_level(score)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km between two WGS84 points."""
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def precautions_for(seg: dict) -> list[str]:
    level = seg["risk_level"]
    tips = {
        "CRITICAL": [
            "Avoid this area and all underpasses; do not walk or drive through floodwater.",
            "Move vehicles and valuables to higher ground now.",
            "Elderly, children and wheelchair users should move to a safe point early, with help.",
        ],
        "HIGH": [
            "Avoid low-lying streets and underpasses; use the recommended lower-risk route.",
            "Keep phone charged and share your live location with family.",
            "Watch for open manholes hidden under water.",
        ],
        "MODERATE": [
            "Travel carefully; expect waterlogging on low stretches.",
            "Avoid shortcuts through underpasses and marsh-edge roads.",
        ],
        "LOW": [
            "Routine caution: rain can change conditions quickly — re-check before travelling.",
        ],
    }[level]
    hazards = seg.get("hazards") or []
    if "open manhole" in hazards:
        tips.append("Open manhole reported here — keep to the centre of the road / footpath edge away from drains.")
    if "underpass flooding" in hazards:
        tips.append("Underpass flooding reported — never enter a flooded underpass.")
    if "electrical hazard" in hazards:
        tips.append("Electrical hazard reported — stay away from fallen wires and flooded junction boxes.")
    return tips


def location_payload(seg: dict, last_updated: str | None = None) -> dict:
    """Map-ready summary for one assessed zone."""
    cat = category(seg["risk_score"])
    return {
        "id": seg["id"],
        "name": seg["name"],
        "lat": seg["lat"],
        "lng": seg["lng"],
        "risk_score": seg["risk_score"],
        "risk_level": seg["risk_level"],
        "risk_category": cat,
        "colour": CATEGORY_COLOURS[cat],
        "hazards": list(seg.get("hazards") or []),
        "water_depth_cm": seg["water_depth_cm"],
        "forecast_depth_cm": seg["forecast"],
        "population": seg["population"],
        "critical_places": seg["critical"],
        "last_updated": last_updated or utc_now_iso(),
        "data_source": DATA_SOURCE_DEMO,
    }


def location_detail(seg: dict, recent_reports: list[dict],
                    last_updated: str | None = None) -> dict:
    detail = location_payload(seg, last_updated)
    detail.update({
        "risk_factors": seg["top_factors"],
        "recommended_action": seg["recommended_action"],
        "precautions": precautions_for(seg),
        "recent_reports": recent_reports,
        "elevation_m": seg["elevation_m"],
        "drain_capacity": seg["drain_capacity"],
        "effective_blockage": seg["effective_blockage"],
        "net_rise_cm_per_hr": seg["net_rise_cm_per_hr"],
        "priority_score": seg["priority_score"],
    })
    if seg.get("ml"):
        detail["ml"] = seg["ml"]
    return detail


def nearby_locations(segments: list[dict], lat: float, lng: float,
                     radius_km: float) -> list[dict]:
    """Zones within radius, nearest first, each with distance + risk."""
    out = []
    for seg in segments:
        dist = haversine_km(lat, lng, seg["lat"], seg["lng"])
        if dist <= radius_km:
            item = location_payload(seg)
            item["distance_km"] = round(dist, 2)
            out.append(item)
    out.sort(key=lambda x: x["distance_km"])
    return out


def risk_zones_geojson(segments: list[dict]) -> dict:
    """GeoJSON FeatureCollection (for MapLibre heatmap/clustering)."""
    features = []
    counts = {k: 0 for k in CATEGORY_COLOURS}
    for seg in segments:
        cat = category(seg["risk_score"])
        counts[cat] += 1
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [seg["lng"], seg["lat"]]},
            "properties": {
                "id": seg["id"], "name": seg["name"],
                "risk_score": seg["risk_score"], "risk_level": seg["risk_level"],
                "risk_category": cat, "colour": CATEGORY_COLOURS[cat],
                "hazards": list(seg.get("hazards") or []),
                "water_depth_cm": seg["water_depth_cm"],
                "forecast_60_min_cm": seg["forecast"]["60_min_cm"],
                "population": seg["population"],
            },
        })
    return {
        "type": "FeatureCollection",
        "features": features,
        "category_counts": counts,
        "category_colours": CATEGORY_COLOURS,
        "thresholds": {"CRITICAL": ">=75", "HIGH": "55-74.9",
                       "MODERATE": "35-54.9", "LOW": "<35"},
        "last_updated": utc_now_iso(),
        "data_source": DATA_SOURCE_DEMO,
    }


def _demo_history(seg: dict, hours: int = 24) -> list[dict]:
    """Deterministic, clearly-labelled demo trend (NOT measured data).

    Seeded from the zone id so repeated calls are stable; the curve
    rises toward the current assessed score like a rain event building.
    """
    seed = int(hashlib.sha256(seg["id"].encode()).hexdigest()[:8], 16)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    current = seg["risk_score"]
    points = []
    for i in range(hours, -1, -1):
        t = now - timedelta(hours=i)
        frac = 1 - i / hours                      # 0 (oldest) -> 1 (now)
        wave = math.sin((seed % 360 + (hours - i) * 37) * math.pi / 180) * 6
        score = max(2.0, min(99.0, current * (0.35 + 0.65 * frac) + wave * (1 - frac * 0.5)))
        depth = max(0.0, seg["water_depth_cm"] * (0.3 + 0.7 * frac)
                    + math.sin((seed % 180 + (hours - i) * 53) * math.pi / 180) * 1.5)
        points.append({
            "timestamp": t.isoformat(timespec="seconds"),
            "risk_score": round(score, 1),
            "risk_level": risk_level(score),
            "water_depth_cm": round(depth, 1),
            "rainfall_mm_hr": None,
        })
    points[-1]["risk_score"] = current
    points[-1]["risk_level"] = seg["risk_level"]
    points[-1]["water_depth_cm"] = seg["water_depth_cm"]
    return points


def history_for(conn, seg: dict, hours: int = 24) -> dict:
    """Historical trend: real DB sensor readings if present, else demo."""
    rows = []
    if conn is not None:
        rows = conn.execute(
            """SELECT rainfall_mm_hr, water_depth_cm, source, created_at
               FROM sensor_readings WHERE zone_id=?
               ORDER BY created_at DESC LIMIT 200""", (seg["id"],)).fetchall()
    if rows:
        points = []
        for row in reversed(rows):
            # Transparent estimate from measured depth (45 cm ~ impassable),
            # labelled as derived — not presented as a measured score.
            score = round(max(2.0, min(99.0, row["water_depth_cm"] / 45.0 * 100)), 1)
            points.append({
                "timestamp": row["created_at"],
                "risk_score": score,
                "risk_level": risk_level(score),
                "water_depth_cm": row["water_depth_cm"],
                "rainfall_mm_hr": row["rainfall_mm_hr"],
            })
        sources = sorted({r["source"] for r in rows})
        return {
            "zone_id": seg["id"], "name": seg["name"],
            "source": "database sensor_readings",
            "sensor_sources": sources,
            "is_demo": any("simulat" in s.lower() or "demo" in s.lower() for s in sources),
            "note": "Risk score derived from stored water-depth readings "
                    "(depth/45cm x 100); timestamps are reading times.",
            "points": points,
            "last_updated": points[-1]["timestamp"] if points else utc_now_iso(),
        }
    return {
        "zone_id": seg["id"], "name": seg["name"],
        "source": "demo",
        "is_demo": True,
        "note": "No stored sensor readings for this zone yet, so this is a "
                "deterministic DEMO trend ending at the current assessed "
                "score — not measured history.",
        "points": _demo_history(seg, hours),
        "last_updated": utc_now_iso(),
    }


def _route_summary(route: dict, assessed_by_id: dict, label: str) -> dict:
    scores = [assessed_by_id[p]["risk_score"] for p in route["path"]]
    high = [{"id": p, "name": assessed_by_id[p]["name"],
             "risk_score": assessed_by_id[p]["risk_score"],
             "risk_level": assessed_by_id[p]["risk_level"],
             "hazards": list(assessed_by_id[p].get("hazards") or [])}
            for p in route["path"]
            if assessed_by_id[p]["risk_level"] in ("HIGH", "CRITICAL")]
    warnings = []
    if route.get("warning"):
        warnings.append(route["warning"])
    for h in high:
        warnings.append(
            f"{h['name']} is {h['risk_level']} risk ({h['risk_score']})"
            + (f" — hazards: {', '.join(h['hazards'])}" if h["hazards"] else ""))
    return {
        "label": label,
        "path": route["path"],
        "names": route["names"],
        "distance_km": route["distance_km"],
        # Rough planning estimate only (urban average), labelled as such.
        "estimated_minutes": round(route["distance_km"] / 28.0 * 60) if route["distance_km"] else 0,
        "estimated_minutes_basis": "distance / 28 km/h urban average (estimate, not live traffic)",
        "max_risk": max(scores) if scores else 0,
        "avg_risk": round(sum(scores) / len(scores), 1) if scores else 0,
        "high_risk_zones": high,
        "warnings": warnings,
        "waypoints": route.get("waypoints", []),
        "google_maps_url": route.get("google_maps_url"),
    }


def compare_routes(start: str, goal: str, scenario: dict,
                   extra_hazards: dict | None, assessed: list[dict]) -> dict:
    """Safest (risk-weighted) vs shortest (distance) route comparison."""
    by_id = {s["id"]: s for s in assessed}
    safest = safest_route(start, goal, scenario, extra_hazards)
    shortest = shortest_route(start, goal, scenario, extra_hazards)
    if not safest.get("ok"):
        return safest
    if not shortest.get("ok"):
        return shortest
    rec = _route_summary(safest, by_id, "recommended_lowest_risk")
    alt = _route_summary(shortest, by_id, "shortest_distance")
    return {
        "ok": True,
        "from": start, "to": goal,
        "recommended": rec,
        "alternative": alt,
        "same_route": rec["path"] == alt["path"],
        "peak_risk_reduction_pct": (
            round((1 - rec["max_risk"] / alt["max_risk"]) * 100)
            if alt["max_risk"] > rec["max_risk"] and alt["max_risk"] else 0),
        "extra_distance_km": round(rec["distance_km"] - alt["distance_km"], 1),
        "disclaimer": ROUTE_DISCLAIMER,
        "data_source": DATA_SOURCE_DEMO,
        "last_updated": utc_now_iso(),
    }


def _try_weather_feed() -> dict | None:
    """Optional real weather feed via env vars; None => use demo label.

    Mirrors the optional-LLM pattern in app/ml.py: disabled unless both
    SAFEPAADHAI_WEATHER_ENDPOINT and SAFEPAADHAI_WEATHER_API_KEY are set,
    short timeout, and ANY failure falls back gracefully to demo status.
    """
    endpoint = os.environ.get("SAFEPAADHAI_WEATHER_ENDPOINT")
    api_key = os.environ.get("SAFEPAADHAI_WEATHER_API_KEY")
    if not endpoint or not api_key:
        return None
    try:
        req = urllib.request.Request(
            endpoint, headers={"Authorization": f"Bearer {api_key}",
                               "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            payload = json.loads(resp.read(64 * 1024) or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("weather feed did not return a JSON object")
        return {"status": "live", "is_live": True,
                "detail": "Configured weather endpoint responded; values are "
                          "passed through unmodified in 'raw'.",
                "raw": payload}
    except Exception as exc:  # never break the API because a feed is down
        return {"status": "demo_fallback", "is_live": False,
                "detail": f"Configured weather feed unreachable "
                          f"({type(exc).__name__}); showing demo status instead."}


def live_data_status(conn) -> dict:
    """Integration status for live-data sources, honestly labelled."""
    now = utc_now_iso()
    weather = _try_weather_feed()
    rainfall_configured = bool(os.environ.get("SAFEPAADHAI_RAINFALL_API_KEY"))
    citizen_reports = 0
    latest_sensor = None
    sensor_count = 0
    if conn is not None:
        citizen_reports = conn.execute(
            "SELECT COUNT(*) c FROM reports WHERE status!='resolved'").fetchone()["c"]
        row = conn.execute(
            "SELECT COUNT(*) c, MAX(created_at) latest FROM sensor_readings").fetchone()
        sensor_count, latest_sensor = row["c"], row["latest"]

    def demo(detail):
        return {"status": "demo", "is_live": False, "detail": detail,
                "last_updated": now}

    sources = {
        "rainfall": (
            {"status": "configured", "is_live": False,
             "detail": "SAFEPAADHAI_RAINFALL_API_KEY is set; feed polling is "
                       "prepared but values are not yet merged into scoring.",
             "last_updated": now}
            if rainfall_configured else
            demo("Simulated rainfall scenario (slider / scenario presets). "
                 "Set SAFEPAADHAI_RAINFALL_API_KEY to prepare a real feed.")),
        "weather": ({**weather, "last_updated": now} if weather else
                    demo("No weather feed configured. Set "
                         "SAFEPAADHAI_WEATHER_ENDPOINT + SAFEPAADHAI_WEATHER_API_KEY "
                         "to enable; failures fall back to this demo status.")),
        "waterlogging_sensors": {
            "status": "database" if sensor_count else "demo",
            "is_live": False,
            "detail": (f"{sensor_count} sensor reading(s) stored via "
                       f"/api/sensors/ingest (demo/simulated devices unless "
                       f"real hardware is connected)."
                       if sensor_count else
                       "Simulated sensor values in app/data.py; ingest real "
                       "readings via POST /api/sensors/ingest (X-Device-Key)."),
            "readings_stored": sensor_count,
            "last_updated": latest_sensor or now,
        },
        "citizen_reports": {
            "status": "database", "is_live": False,
            "detail": f"{citizen_reports} open citizen report(s) in the local "
                      f"database; they already re-score zones. Demo deployment "
                      f"data, not a city-wide feed.",
            "open_reports": citizen_reports,
            "last_updated": now,
        },
        "authority_reports": demo(
            "No verified authority feed connected. Production: municipal / "
            "IMD advisories ingested as verified reports; until then this "
            "stays clearly labelled demo."),
    }
    return {
        "ok": True,
        "sources": sources,
        "any_live": any(s["is_live"] for s in sources.values()),
        "note": "Demo/simulated sources are labelled demo and are never "
                "presented as live information.",
        "last_updated": now,
    }
