# SafePaadhai AI — Architecture

![System architecture](diagrams/architecture.png)
![Database ER diagram](diagrams/database-er.png)
![Prototype risk map](diagrams/prototype-risk-map.png)

```mermaid
flowchart LR
  Sensors[ESP32 sensors] -->|MQTT| IoT[AWS IoT Core]
  Citizens[Citizens - 6 personas] --> FE[Responsive dashboard]
  FE -->|REST + Bearer auth| API[Backend API]
  IoT --> API
  API --> DB[(SQLite / DynamoDB)]
  API --> ML[ML: risk + hazard NLP]
  API --> DEC[Decision engine: routing, queue, SOS]
  API --> SNS[SNS SMS / IVR alerts]
  Officers[Ward officers] --> FE
```

## Frontend → backend workflow (example: citizen report)
1. Resident types "manhole cover missing…" and taps *AI classify*.
2. `POST /api/classify` → Naive Bayes returns hazard + confidence.
3. Resident submits → `POST /api/reports` validates, stores in SQLite
   with AI fields, writes audit log, returns 201.
4. Next `GET /api/segments` merges open reports into zone hazards →
   explainable score + ML probability update for every user.
5. Officer logs in, acknowledges/resolves via `PATCH` (role-checked,
   audit-logged); resolved reports stop affecting risk.

## Technology selection (why)
- **Python stdlib backend + SQLite:** zero-install reliability at a
  hackathon venue; API contract is framework-independent.
- **Vanilla JS frontend:** no build step, works offline as one file,
  accessible (keyboard, large text, voice).
- **Hand-built ML (logistic regression + Naive Bayes):** fully
  explainable to judges, no black-box dependency, trains in seconds.
- **AWS production path:** IoT Core, Lambda, DynamoDB, SageMaker,
  Bedrock (guardrailed alert drafting), SNS/Pinpoint, Amplify.
