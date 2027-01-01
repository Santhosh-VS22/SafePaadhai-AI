"""Leave-Now countdown + What-if rain simulator for SafePaadhai AI.

Leave-Now answers the question a warning cannot: "How long do I have?"
For a zone + persona it estimates the minutes until the forecast water
depth crosses that persona's safe limit, using the explainable risk
engine's water-balance trend (net rise cm/hr = forecast60 - current).

What-if adds extra rainfall (mm over the next hour) on top of the
current scenario and recomputes every zone's depth / risk / verdict /
countdown WITHOUT mutating the base data — it is a simulation layer.

Honesty rules (same as the rest of the project):
- Sensor values are SIMULATED demo data; every payload says so.
- A countdown is an estimate from the current trend, never a guarantee.
  Rain can intensify or ease; always follow official IMD / municipal
  advisories.
- What-if output is labelled SIMULATION and is never presented as
  live information.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .risk_engine import assess_all

PERSONA_LIMITS = {"student": 30, "elderly": 10, "parent": 15,
                  "delivery": 20, "ambulance": 35, "officer": None}
PERSONA_LABELS = {"student": "Student", "elderly": "Elderly / Wheelchair",
                  "parent": "Parent & Child", "delivery": "Delivery Rider",
                  "ambulance": "Ambulance", "officer": "Ward Officer"}

# Depth at which a street is treated as impassable for vehicles
# (matches the 45 cm calibration in app/risk_engine.py).
IMPASSABLE_CM = 45.0
LEAVE_NOW_MIN = 30        # crossing within this -> LEAVE NOW
WINDOW_MIN = 180          # crossing beyond this -> safe window open

DISCLAIMER = (
    "Estimate from the current simulated/demo sensor trend — not a "
    "guarantee. Rain can change quickly; this supports, and never "
    "replaces, official IMD / municipal warnings."
)
SIMULATION_LABEL = "SIMULATION — what-if scenario, not live data"
DATA_SOURCE = "demo (simulated sensors, approximate zone centroids)"


def scenario_with_extra(scenario: dict, extra_rain_mm: float = 0.0,
                        extra_blockage: float = 0.0) -> dict:
    """Copy of the scenario with what-if rain/blockage added on top.

    The base scenario dict is never mutated, so resetting the slider
    restores the original assessment exactly.
    """
    sim = dict(scenario)
    sim["rainfall_mm_hr"] = float(scenario.get("rainfall_mm_hr", 38.0)) + extra_rain_mm
    sim["blockage_delta"] = min(
        1.0, float(scenario.get("blockage_delta", 0.0)) + extra_blockage)
    return sim


def _crossing_minutes(current_cm: float, limit_cm: float,
                      rise_cm_per_hr: float) -> float | None:
    """Minutes until depth reaches limit at the current rise rate.

    None means it does not cross at this trend (already handled by the
    caller for the already-above case, or not rising).
    """
    if current_cm >= limit_cm:
        return 0.0
    if rise_cm_per_hr <= 0:
        return None
    return (limit_cm - current_cm) / rise_cm_per_hr * 60.0


def _clock(now: datetime, minutes: float) -> str:
    return (now + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def leave_now(seg: dict, persona: str, extra_rain_mm: float = 0.0,
              now: datetime | None = None) -> dict:
    """Countdown payload for one assessed segment + persona.

    ``seg`` must already be assessed under the (possibly simulated)
    scenario; ``extra_rain_mm`` is carried only for labelling.
    """
    now = now or datetime.now(timezone.utc)
    current = float(seg["water_depth_cm"])
    forecast60 = float(seg["forecast"]["60_min_cm"])
    # Rise rate from the water-balance trend: forecast60 - current.
    rise = round(forecast60 - current, 2)
    limit = PERSONA_LIMITS[persona]
    base = {
        "zone_id": seg["id"], "zone_name": seg["name"],
        "persona": persona, "persona_label": PERSONA_LABELS[persona],
        "safe_limit_cm": limit,
        "current_depth_cm": current, "forecast_60_min_cm": forecast60,
        "rise_cm_per_hr": rise,
        "risk_score": seg["risk_score"], "risk_level": seg["risk_level"],
        "extra_rain_mm": extra_rain_mm,
        "is_simulation": extra_rain_mm > 0,
        "simulation_label": SIMULATION_LABEL if extra_rain_mm > 0 else None,
        "data_source": DATA_SOURCE,
        "disclaimer": DISCLAIMER,
        "computed_at": now.isoformat(timespec="seconds"),
    }

    if persona == "officer":
        # No personal threshold: officers act on the queue. Still give
        # the impassable-street estimate so pumps can be timed.
        mins = _crossing_minutes(current, IMPASSABLE_CM, rise)
        base.update(
            state="ACT_ON_QUEUE",
            headline=f"ACT ON THE QUEUE — priority {seg['priority_score']}",
            detail=(f"{seg['name']} is {seg['risk_level']} risk "
                    f"({seg['risk_score']}). {seg['recommended_action']}."),
            minutes_to_limit=None, leave_before=None,
            minutes_to_impassable=(round(mins) if mins is not None else None),
            impassable_at=(_clock(now, mins) if mins else None),
            priority_score=seg["priority_score"],
            recommended_action=seg["recommended_action"],
        )
        return base

    if current >= limit:
        base.update(
            state="DO_NOT_GO", minutes_to_limit=0, leave_before=None,
            headline="DO NOT GO — already above your limit",
            detail=(f"Water is already ~{current:g} cm in {seg['name']}; "
                    f"your safe limit is ~{limit} cm. Move to a safe "
                    f"point with help, or wait for official all-clear."),
        )
        return base

    mins = _crossing_minutes(current, limit, rise)
    if mins is None or mins > WINDOW_MIN:
        base.update(
            state="SAFE_WINDOW",
            minutes_to_limit=(round(mins) if mins is not None else None),
            leave_before=None,
            headline="Safe window open",
            detail=(f"At the current trend, {seg['name']} is not expected "
                    f"to cross your ~{limit} cm limit in the next "
                    f"3 hours. Re-check before travelling — rain can "
                    f"change conditions quickly."),
        )
        return base

    leave_before = _clock(now, mins)
    if mins <= LEAVE_NOW_MIN:
        state, headline = "LEAVE_NOW", "LEAVE NOW"
        detail = (f"Water in {seg['name']} is estimated to cross your "
                  f"~{limit} cm limit in ~{round(mins)} min. Leave now "
                  f"or move to the nearest safe point.")
    else:
        state = "LEAVE_BEFORE"
        headline = f"Leave within ~{round(mins)} min"
        detail = (f"Water in {seg['name']} is estimated to cross your "
                  f"~{limit} cm limit in ~{round(mins)} min. Plan to "
                  f"leave well before then.")
    base.update(state=state, headline=headline, detail=detail,
                minutes_to_limit=round(mins), leave_before=leave_before)
    return base


def verdict_for(seg: dict, persona: str) -> str:
    """Persona verdict from the 60-min forecast (mirrors the UI/API)."""
    if persona == "officer":
        return "ACT"
    limit = PERSONA_LIMITS[persona]
    depth = float(seg["forecast"]["60_min_cm"])
    if depth <= limit * 0.6:
        return "SAFE"
    if depth <= limit:
        return "CAUTION"
    return "DO_NOT_GO"


def what_if(scenario: dict, persona: str, extra_rain_mm: float = 0.0,
            extra_blockage: float = 0.0,
            extra_hazards: dict | None = None,
            now: datetime | None = None) -> dict:
    """Recompute every zone under base + extra rain (simulation layer).

    More rain can only raise (never lower) each zone's forecast depth
    and risk score, because the water-balance inflow and the rainfall
    risk factor are both monotonic in rainfall.
    """
    now = now or datetime.now(timezone.utc)
    sim_scenario = scenario_with_extra(scenario, extra_rain_mm, extra_blockage)
    assessed = assess_all(sim_scenario, extra_hazards)
    zones = []
    for seg in assessed:
        countdown = leave_now(seg, persona, extra_rain_mm, now=now)
        zones.append({
            "id": seg["id"], "name": seg["name"],
            "lat": seg["lat"], "lng": seg["lng"],
            "risk_score": seg["risk_score"], "risk_level": seg["risk_level"],
            "current_depth_cm": seg["water_depth_cm"],
            "forecast_60_min_cm": seg["forecast"]["60_min_cm"],
            "rise_cm_per_hr": countdown["rise_cm_per_hr"],
            "verdict": verdict_for(seg, persona),
            "leave_now_state": countdown["state"],
            "minutes_to_limit": countdown["minutes_to_limit"],
            "leave_before": countdown["leave_before"],
        })
    zones.sort(key=lambda z: -z["risk_score"])
    return {
        "ok": True,
        "persona": persona, "persona_label": PERSONA_LABELS[persona],
        "safe_limit_cm": PERSONA_LIMITS[persona],
        "extra_rain_mm": extra_rain_mm,
        "extra_blockage": extra_blockage,
        "effective_rainfall_mm_hr": sim_scenario["rainfall_mm_hr"],
        "is_simulation": extra_rain_mm > 0 or extra_blockage > 0,
        "simulation_label": (SIMULATION_LABEL
                             if extra_rain_mm > 0 or extra_blockage > 0
                             else None),
        "summary": {
            "critical_zones": sum(1 for z in zones
                                  if z["risk_level"] == "CRITICAL"),
            "high_or_above_zones": sum(1 for z in zones
                                       if z["risk_level"] in ("HIGH", "CRITICAL")),
            "do_not_go_zones": sum(1 for z in zones
                                   if z["verdict"] == "DO_NOT_GO"),
            "leave_now_zones": sum(1 for z in zones
                                   if z["leave_now_state"] in
                                   ("LEAVE_NOW", "DO_NOT_GO")),
        },
        "zones": zones,
        "data_source": DATA_SOURCE,
        "disclaimer": DISCLAIMER,
        "computed_at": now.isoformat(timespec="seconds"),
    }
