"""AWS Lambda: sensor-ingestion + risk scoring (production sketch).

Trigger options:
  1. AWS IoT Core rule  → this Lambda (MQTT telemetry from field sensors)
  2. API Gateway        → this Lambda (citizen reports / dashboard reads)

Environment variables:
  TABLE_NAME   DynamoDB table for latest segment state
  ALERT_TOPIC  SNS topic ARN for HIGH/CRITICAL alerts (optional)

The scoring below intentionally mirrors app/risk_engine.py so the demo
and the cloud version tell the same story. In production, SageMaker
inference replaces/augments `score()` behind the same interface.
"""
import json
import math
import os

try:
    import boto3
except ImportError:  # local unit tests
    boto3 = None


def score(reading: dict) -> float:
    rainfall = min(reading.get("rainfall_mm_hr", 0) / 90.0, 1.0)
    depth = min(reading.get("water_depth_cm", 0) / 45.0, 1.0)
    blockage = max(0.0, min(1.0, reading.get("blockage", 0.0)))
    raw = 0.30 * rainfall + 0.30 * depth + 0.22 * blockage + 0.18 * rainfall * blockage
    return round(100.0 / (1.0 + math.exp(-6.0 * (raw - 0.42))), 1)


def level(value: float) -> str:
    return ("CRITICAL" if value >= 75 else "HIGH" if value >= 55
            else "MODERATE" if value >= 35 else "LOW")


def handler(event, context=None):
    # IoT Core events arrive as the telemetry dict; API Gateway wraps in body.
    reading = event
    if isinstance(event, dict) and "body" in event:
        reading = json.loads(event["body"] or "{}")

    segment_id = reading.get("segment_id", "unknown")
    value = score(reading)
    result = {"segment_id": segment_id, "risk_score": value, "risk_level": level(value),
              "reading": reading}

    if boto3 and os.environ.get("TABLE_NAME"):
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        table.put_item(Item={"segment_id": segment_id,
                             "risk_score": str(value), "risk_level": result["risk_level"]})
    if boto3 and os.environ.get("ALERT_TOPIC") and result["risk_level"] in ("HIGH", "CRITICAL"):
        boto3.client("sns").publish(
            TopicArn=os.environ["ALERT_TOPIC"],
            Subject=f"SafePaadhai {result['risk_level']}: {segment_id}",
            Message=json.dumps(result))

    return {"statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(result)}
