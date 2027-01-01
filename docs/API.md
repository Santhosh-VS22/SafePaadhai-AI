# SafePaadhai AI — API Documentation (V3)

Base URL (local): `http://localhost:8000` · Machine-readable: `GET /api/openapi.json`
Auth: `Authorization: Bearer <token>` from register/login. Errors are structured:
`{"ok": false, "error": {"code": "...", "message": "...", "field": "..."}}`

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | – | Service, DB and ML status |
| GET | `/api/segments?rainfall_mm_hr=&tide_m=&blockage_delta=` | – | 17 zones: explainable score + ML probability |
| GET | `/api/segments/{id}?persona=elderly` | – | One zone + persona verdict |
| GET | `/api/route?from=&to=` | – | Safest route (risk-weighted Dijkstra) |
| GET | `/api/action-queue` | – | Authority priority queue (SOS-boosted) |
| GET | `/api/alerts?lang=en\|ta` | – | Approved-template alerts |
| GET | `/api/safe-points` | – | Shelters / hospitals |
| POST | `/api/auth/register` | – | Create citizen account (201 + token) |
| POST | `/api/auth/login` | – | Login (token) |
| GET | `/api/auth/me` | Bearer | Current user |
| POST | `/api/auth/logout` | Bearer | Revoke session |
| GET/POST | `/api/reports` | optional | List / create report; AI classifies `description` |
| PATCH | `/api/reports/{id}` | officer/admin | Acknowledge / resolve (audit-logged) |
| POST | `/api/voice/query` | – | Tamil/English voice-assistant query `{text, lang: en|ta, persona?, zone_id?}` → `{intent, zone, persona, verdict, countdown_minutes, reply_text, reply_lang, actions}`. Rule-based intent parser (not an LLM): safety, countdown, route, safe point, what-if, SOS guidance (directs to 112, never claims sent), help/unknown fallback with examples. Invalid lang/persona/zone or empty text → structured 400 | Response includes `spoken_text`/`spoken_lang`: English replies speak as-is (en-IN); Tamil replies include a Tanglish fallback spoken with an en-IN voice when the device has no Tamil TTS voice (displayed `reply_text` stays Tamil script).
| POST | `/api/classify` | – | AI hazard classification of free text; `low_confidence`/`needs_confirmation` flag below 35% — a report relying on a low-confidence guess is rejected until the hazard is chosen manually |
| POST/GET | `/api/sos` | optional / officer | Create SOS / list SOS |
| PATCH | `/api/sos/{id}` | officer/admin | Update SOS status |
| POST | `/api/predict` | – | Explainable + ML risk for one zone |
| POST | `/api/sensors/ingest` | `X-Device-Key` | IoT sensor reading (validated) |
| POST | `/api/feedback` | – | Rating 1–5 + message |
| GET | `/api/model` | – | ML model card + metrics |
| GET | `/api/locations` | – | 17 zones: lat/lng, risk score/category/colour, hazards, forecast, `data_source` label |
| GET | `/api/locations/{id}` | – | Location detail: risk factors, recent DB reports, precautions, last updated |
| GET | `/api/nearby?lat=&lng=&radius_km=` | – | Zones within radius (haversine), nearest first; validated inputs |
| GET | `/api/risk-zones` | – | GeoJSON FeatureCollection for heatmap/clustering + category counts |
| GET | `/api/history?zone=&hours=` | – | Risk trend: DB sensor readings if present, else clearly-labelled demo series |
| GET | `/api/routes/compare?from=&to=` | – | Safest vs shortest route: distance, ETA estimate, max/avg risk, high-risk zones, warnings, Google Maps URL, disclaimer |
| GET | `/api/live-data` | – | Live-data source status (rainfall/weather/sensors/citizen/authority); demo vs configured, never fake-live |
| GET | `/api/leave-now?zone=&persona=&extra_rain_mm=&extra_blockage_pct=` | – | Leave-Now countdown: minutes until forecast depth crosses the persona's safe limit (DO_NOT_GO / LEAVE_NOW ≤30 min / LEAVE_BEFORE ≤3 h with clock time / SAFE_WINDOW; officer gets queue priority + impassable estimate). Estimate from simulated trend — not a guarantee |
| GET | `/api/what-if?persona=&extra_rain_mm=&extra_blockage_pct=` | – | What-if simulator: all 17 zones recomputed with extra rain (0–100 mm) on top of the scenario — depth/risk/verdict/countdown + summary. Labelled SIMULATION, not live data; base data never mutated |

Example — Leave-Now countdown (Velachery, student, +50 mm what-if rain):
```bash
curl "localhost:8000/api/leave-now?zone=velachery&persona=student&extra_rain_mm=50"
# {"ok":true,"leave_now":{"state":"LEAVE_BEFORE","minutes_to_limit":60,
#  "headline":"Leave within ~60 min","is_simulation":true, ...}}
curl "localhost:8000/api/what-if?persona=elderly&extra_rain_mm=50"
# all zones recomputed; "simulation_label":"SIMULATION — what-if scenario, not live data"
```
Countdown formula: `minutes = (persona_limit_cm − current_depth_cm) /
(forecast_60_min_cm − current_depth_cm) × 60`, from the water-balance
trend. Already above the limit → `DO_NOT_GO`; not rising or crossing
beyond 3 hours → `SAFE_WINDOW`. Invalid zone/persona/extra rain →
structured 400.

Example — AI classification:
```bash
curl -X POST localhost:8000/api/classify -H 'Content-Type: application/json' \
  -d '{"text":"manhole cover missing open hole near bus stop"}'
# {"ok":true,"classification":{"hazard":"open manhole","confidence":0.99...}}
```
Rate limit: 180 requests/min/IP. Body cap: 64 KB. Secrets via environment:
`SAFEPAADHAI_DEVICE_KEY`, `SAFEPAADHAI_OFFICER_PASSWORD`,
`SAFEPAADHAI_LLM_API_KEY` + `SAFEPAADHAI_LLM_ENDPOINT` (optional alert polishing),
`SAFEPAADHAI_WEATHER_ENDPOINT` + `SAFEPAADHAI_WEATHER_API_KEY` and
`SAFEPAADHAI_RAINFALL_API_KEY` (optional live-data feeds; demo-labelled until set,
failures fall back gracefully). Geo endpoints accept the same scenario params as
`/api/segments`. See `docs/GEO_RISK_INTELLIGENCE.md`.

Example — Voice assistant (Tamil safety + English route):
```bash
curl -X POST localhost:8000/api/voice/query -H 'Content-Type: application/json' \
  -d '{"text":"வேளச்சேரி பாதுகாப்பா?","lang":"ta","persona":"student"}'
# {"ok":true,"intent":"safety","verdict":"CAUTION","countdown_minutes":225,
#  "reply_text":"வேளச்சேரி: மாணவருக்கு எச்சரிக்கை ...","reply_lang":"ta", ...}
curl -X POST localhost:8000/api/voice/query -H 'Content-Type: application/json' \
  -d '{"text":"Safe route to Anna Nagar","lang":"en","zone_id":"semmancheri"}'
# {"ok":true,"intent":"route","route":{... "max_risk_on_route":60.9 ...}}
```
