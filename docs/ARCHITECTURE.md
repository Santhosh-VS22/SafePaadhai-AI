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

## Geographical risk intelligence layer (graph → real map)

```mermaid
flowchart LR
  G[SVG network graph node click] --> SEL[selectLocation id]
  SEL --> MAP[MapLibre GL map flyTo real lat/lng]
  MAP --> LAY[Clustered markers + heatmap + risk-zone circles]
  SEL --> INFO[Info sidebar: factors, reports, precautions, history, nearby]
  INFO --> GEOAPI[Geo APIs: locations / nearby / risk-zones / history]
  ROUTE[Route compare] --> CMP[Safest vs shortest + OSRM alternatives]
  CMP --> MAP
  GEOAPI --> DB[(SQLite reports + sensor_readings)]
  GEOAPI --> ENG[Explainable risk engine]
```

- `app/geo.py` converts assessed zones into map-ready payloads
  (categories reuse `risk_engine.risk_level` thresholds), haversine
  nearby search, GeoJSON risk zones, DB-or-demo history, route
  comparison and live-data source status.
- Frontend (full-stack `static/` and standalone `index.html`) shares
  one MapLibre module: floating search, geolocation, basemap layers
  (OSM/CARTO/Esri), dark/light theme, risk filters, heatmap/circles/
  clustering toggles, pulsing selected marker, route lines.
- Honesty: demo data is labelled in payloads and UI; routes carry a
  "not guaranteed safe" disclaimer. Details:
  `docs/GEO_RISK_INTELLIGENCE.md`.
