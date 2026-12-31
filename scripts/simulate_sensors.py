#!/usr/bin/env python3
"""Print simulated sensor telemetry as JSON lines.

Use this to demo the IoT pipeline, or pipe it into the Lambda handler:
    python3 scripts/simulate_sensors.py --burst
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.data import SEGMENTS  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--burst", action="store_true", help="extreme-rain scenario")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    random.seed(args.seed)
    base_rain = 82 if args.burst else 34
    for seg in SEGMENTS:
        print(json.dumps({
            "segment_id": seg["id"],
            "rainfall_mm_hr": round(base_rain * random.uniform(0.7, 1.25), 1),
            "water_depth_cm": round(seg["water_depth_cm"] * random.uniform(0.8, 1.6), 1),
            "blockage": round(min(1.0, seg["blockage"] * random.uniform(0.9, 1.3)), 2),
            "battery_pct": random.randint(55, 100),
            "source": "simulated-sensor",
        }))


if __name__ == "__main__":
    main()
