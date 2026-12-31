"""Explainable flood-risk engine for SafePaadhai AI.

Why explainable scoring for the MVP?
Judges, residents and officials must know *why* a street is red.
Every score therefore ships with its top contributing factors.
In production, Amazon SageMaker trains a gradient-boosted model on
historical flood labels; this transparent model is the fallback and
the sanity-check layer, and its features become the ML feature set.
"""
from __future__ import annotations

import math
from copy import deepcopy

from .data import SEGMENTS


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def risk_level(score: float) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 55:
        return "HIGH"
    if score >= 35:
        return "MODERATE"
    return "LOW"


def assess_segment(segment: dict, scenario: dict) -> dict:
    """Return risk score, forecast depth, factors and recommended action."""
    rainfall = float(scenario.get("rainfall_mm_hr", 38.0))      # mm/hour
    tide = float(scenario.get("tide_m", 0.9))                    # metres
    blockage = _clamp(segment["blockage"] + float(scenario.get("blockage_delta", 0.0)))
    duration = float(scenario.get("duration_hr", 2.0))

    # Normalised drivers (each 0..1). Thresholds are demo calibration,
    # to be re-fit per ward with historical waterlogging labels.
    rain_factor = _clamp(rainfall / 90.0)                        # 90 mm/hr = extreme burst
    depth_factor = _clamp(segment["water_depth_cm"] / 45.0)      # 45 cm ≈ impassable for cars
    blockage_factor = blockage
    drainage_gap = _clamp(1.0 - segment["drain_capacity"])
    low_lying = _clamp(1.0 - segment["elevation_m"] / 10.0)
    tide_factor = _clamp(tide / 1.8)                             # high tide slows outfall discharge
    hazard_factor = _clamp(0.35 * len(segment.get("hazards", [])))

    weighted = {
        "rainfall intensity": 0.24 * rain_factor,
        "current water depth": 0.22 * depth_factor,
        "drain blockage": 0.18 * blockage_factor,
        "drainage capacity gap": 0.12 * drainage_gap,
        "low-lying terrain": 0.10 * low_lying,
        "high-tide backflow": 0.08 * tide_factor,
        "reported hazards": 0.06 * hazard_factor,
    }
    # Interaction term: heavy rain hurts far more when drains are blocked.
    interaction = 0.12 * rain_factor * blockage_factor
    weighted["rain × blocked-drain interaction"] = interaction

    raw = sum(weighted.values())
    # Logistic squash keeps the score in 0..100 and saturates gracefully.
    score = round(100.0 / (1.0 + math.exp(-6.0 * (raw - 0.42))), 1)

    # Simple water-balance forecast: inflow from rain minus drainage outflow.
    inflow_cm_hr = rainfall * 0.10 * (0.55 + 0.45 * low_lying)
    outflow_cm_hr = 9.0 * segment["drain_capacity"] * (1.0 - 0.75 * blockage) * (1.0 - 0.35 * tide_factor)
    net_cm_hr = max(-4.0, inflow_cm_hr - outflow_cm_hr)
    forecast = {
        "30_min_cm": round(max(0.0, segment["water_depth_cm"] + net_cm_hr * 0.5), 1),
        "60_min_cm": round(max(0.0, segment["water_depth_cm"] + net_cm_hr * 1.0), 1),
        "120_min_cm": round(max(0.0, segment["water_depth_cm"] + net_cm_hr * min(duration, 2.0)), 1),
    }

    top_factors = [
        {"factor": name, "contribution_pct": round(100 * value / max(raw, 1e-9), 1)}
        for name, value in sorted(weighted.items(), key=lambda kv: kv[1], reverse=True)[:3]
    ]

    level = risk_level(score)
    if level == "CRITICAL":
        action = "Close flooded stretches, deploy pumps + rescue team, send targeted evacuation alert"
    elif level == "HIGH":
        action = "Pre-position pumps, clear drain blockage, warn residents and divert traffic"
    elif level == "MODERATE":
        action = "Monitor every 15 min, inspect drains, issue watch advisory"
    else:
        action = "Routine monitoring"

    # Authority priority blends danger with who is exposed. A slightly
    # lower-risk street beside a hospital / vulnerable housing can and
    # should outrank a higher-risk empty arterial road.
    priority = round(score * (0.55 + 0.45 * segment["vulnerability"])
                     * (1.0 + min(segment["population"], 40000) / 200000.0), 1)

    result = deepcopy(segment)
    result.update(
        risk_score=score,
        risk_level=level,
        forecast=forecast,
        net_rise_cm_per_hr=round(net_cm_hr, 1),
        top_factors=top_factors,
        recommended_action=action,
        priority_score=priority,
        effective_blockage=round(blockage, 2),
    )
    return result


def assess_all(scenario: dict, extra_hazards: dict | None = None) -> list[dict]:
    """Assess every segment, optionally with citizen-reported hazards merged in."""
    extra_hazards = extra_hazards or {}
    assessed = []
    for segment in SEGMENTS:
        merged = deepcopy(segment)
        for hazard in extra_hazards.get(segment["id"], []):
            if hazard not in merged["hazards"]:
                merged["hazards"].append(hazard)
        assessed.append(assess_segment(merged, scenario))
    return assessed


def action_queue(scenario: dict, extra_hazards: dict | None = None) -> list[dict]:
    """Ranked list telling authorities where to act first, and why."""
    ranked = sorted(assess_all(scenario, extra_hazards),
                    key=lambda s: s["priority_score"], reverse=True)
    queue = []
    for rank, seg in enumerate(ranked, start=1):
        queue.append({
            "rank": rank,
            "segment_id": seg["id"],
            "name": seg["name"],
            "risk_score": seg["risk_score"],
            "risk_level": seg["risk_level"],
            "priority_score": seg["priority_score"],
            "forecast_60_min_cm": seg["forecast"]["60_min_cm"],
            "critical_places": seg["critical"],
            "action": seg["recommended_action"],
            "why": ", ".join(f["factor"] for f in seg["top_factors"]),
        })
    return queue
