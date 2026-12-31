# SafePaadhai AI — AWS architecture

```
FIELD LAYER
  Water-level + rain sensors (ESP32/ultrasonic, solar) ──MQTT──► AWS IoT Core
  Citizen app / WhatsApp reports ──────────────────────────────► API Gateway
  IMD rainfall nowcast + tide feed (scheduled pull) ───────────► EventBridge → Lambda

PROCESSING LAYER
  IoT Rules / API Gateway → Lambda (validate, score) → Kinesis (stream, at scale)
  Lambda → DynamoDB (latest street state) + S3 data lake (raw history)
  SageMaker: trains risk model on historical waterlogging labels,
             serves inference; explainable scorer remains as fallback/audit
  Bedrock: drafts plain-language Tamil/English alerts from approved
           templates (human/official-warning guardrails, never free-form facts)

DELIVERY LAYER
  SNS / Pinpoint → SMS + IVR voice + app push (works on basic phones)
  Amplify + CloudFront → resident & authority dashboards
  Cognito → authority logins (ward officers see only their ward)
  CloudWatch → sensor health, alert latency, model drift alarms
```

## Why serverless fits a flood system
- **Bursty load:** quiet for months, then a city checks at once during a storm.
  Lambda + DynamoDB on-demand scale with the emergency, cost ~zero when idle.
- **Event-driven:** a sensor reading *is* the trigger — no polling servers.
- **Resilience:** multi-AZ managed services keep working when one area loses power.

## MVP vs production (say this honestly to judges)
| | Hackathon MVP (this repo) | Production |
|---|---|---|
| Sensors | Simulated Chennai zones | ESP32 nodes at drains/underpasses via IoT Core |
| Weather | Scenario sliders | IMD nowcast + tide APIs |
| Model | Explainable scoring engine | SageMaker model + explainable fallback |
| Alerts | EN/Tamil preview | SNS/Pinpoint SMS, IVR, WhatsApp, push |
| Users | Demo dashboard | GCC ward officers, residents, schools, hospitals |
