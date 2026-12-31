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
| POST | `/api/classify` | – | AI hazard classification of free text |
| POST/GET | `/api/sos` | optional / officer | Create SOS / list SOS |
| PATCH | `/api/sos/{id}` | officer/admin | Update SOS status |
| POST | `/api/predict` | – | Explainable + ML risk for one zone |
| POST | `/api/sensors/ingest` | `X-Device-Key` | IoT sensor reading (validated) |
| POST | `/api/feedback` | – | Rating 1–5 + message |
| GET | `/api/model` | – | ML model card + metrics |

Example — AI classification:
```bash
curl -X POST localhost:8000/api/classify -H 'Content-Type: application/json' \
  -d '{"text":"manhole cover missing open hole near bus stop"}'
# {"ok":true,"classification":{"hazard":"open manhole","confidence":0.99...}}
```
Rate limit: 180 requests/min/IP. Body cap: 64 KB. Secrets via environment:
`SAFEPAADHAI_DEVICE_KEY`, `SAFEPAADHAI_OFFICER_PASSWORD`,
`SAFEPAADHAI_LLM_API_KEY` + `SAFEPAADHAI_LLM_ENDPOINT` (optional alert polishing).
