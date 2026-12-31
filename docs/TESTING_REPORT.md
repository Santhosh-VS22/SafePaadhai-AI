# SafePaadhai AI — Testing Report
*Actual run: 31 December 2026 · Command: `python3 -m unittest discover -s tests -v`*

## Result: 42 tests, all passing (8 core-logic + 20 V3 integration/ML + 14 geo API)

### Core logic (tests/test_safepaadhai.py)
Risk scores in range + explained; extreme rain riskier than calm; blocked
drain raises risk; action queue ranked; routing finds named path; unknown
place rejected; Tamil + English alerts; alert level filtering.

### Backend / DB / auth / ML (tests/test_v3_backend.py)
- Health reports DB + ML status; segments include ML probability + top factors
- Persona verdict differs (student CAUTION vs elderly DO_NOT_GO, same street)
- Unknown zone → 404; bad persona/lang → 400 (structured errors)
- Register → login → me → logout; session revoked after logout
- Weak password / bad email → 400; duplicate email → 409; wrong password → 401
- Report AI-classified from free text and persisted across DB connections
- Invalid zone/hazard/missing hazard → 400
- Citizen cannot acknowledge reports (403); officer can (200) + audit log written
- SOS saved; SOS list officer-only (401 anonymous); invalid need → 400
- Hazard classifier: English + transliterated Tamil examples correct
- Sensor ingest: no device key → 401; valid → 201; out-of-range → 400
- Feedback rating out of range → 400; valid → 201
- ML probability rises with water depth; empty text handled; model card
  discloses synthetic training data

### Geographical risk intelligence (tests/test_geo_api.py)
- Locations: 17 zones with real lat/lng, category/colour, demo source label
- Location detail: factors, precautions, DB recent reports; unknown → 404
- Nearby: haversine sorting/radius (Velachery centre → itself at 0 km);
  missing/non-numeric/out-of-range lat/lng/radius → structured 400
- Risk zones: GeoJSON FeatureCollection, 17 features, counts sum to 17
- History: demo-labelled + deterministic with no readings; DB readings
  used when present (simulated source still labelled demo); validation
- Route comparison: safest peak risk ≤ shortest, warnings, Google Maps
  URL, "NOT a guarantee" disclaimer; missing/unknown params → 400
- Live data: all sources demo/non-live by default; configured weather
  feed failure falls back to `demo_fallback`, never fake-live
- OpenAPI lists all 7 geo endpoints

### ML evaluation (holdout, SYNTHETIC data — not real-world accuracy)
- Holdout size: 1200 · Accuracy: 0.9325 ·
  Precision: 0.7963 · Recall: 0.5931 · F1: 0.6798
- Confusion matrix: {'tp': 86, 'fp': 22, 'tn': 1033, 'fn': 59} · Threshold 0.6
  chosen on training data only (no test-set tuning)
- Hazard classifier: 1.0 on authored
  training examples (sanity check, not a generalisation claim)

### Manual verification performed
Backend started locally; health, classify, officer login, AI-classified
report creation and persona verdict endpoints exercised with curl;
frontend JS syntax-checked with Node (`node --check` static/app.js +
extracted standalone scripts); standalone app logic tested in Node
(persona verdicts, safe point, route proof, impact strip, and geo
workflow: select Velachery → info panel with coordinates/nearby,
route comparison safest max-risk 60.9 vs shortest 73.4 with disclaimer
and Google Maps link, demo-labelled history). Geo endpoints
curl-verified against a locally running server (locations, detail,
nearby + 400 case, risk-zones, history, routes/compare, live-data,
OpenAPI, CSP header allowing MapLibre/tiles/OSRM). MapLibre CDN and
OSM/CARTO/Esri tile URLs verified reachable (HTTP 200).

### Known limitations (not hidden)
No real sensor hardware connected yet; ML trained on synthetic/authored
data; voice alert depends on device speech synthesis; SQLite is the
hackathon database (schema maps to PostgreSQL/DynamoDB for production).
