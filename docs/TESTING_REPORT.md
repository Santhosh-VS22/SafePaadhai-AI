# SafePaadhai AI — Testing Report
*Actual run: 1 January 2027 · Command: `python3 -m unittest discover -s tests -v`*

## Result: 103 tests, all passing (8 core-logic + 20 V3 integration/ML + 14 geo API + 16 Leave-Now/What-if + 11 offline/PWA + 10 audit fixes + 15 voice assistant + 9 voice-audio fix)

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

### Leave-Now countdown + What-if simulator (tests/test_leave_now.py)
- Countdown math: already above limit → DO_NOT_GO (0 min); crossing
  ≤30 min → LEAVE_NOW with clock time; ≤3 h → LEAVE_BEFORE; not rising
  or crossing beyond 3 h → SAFE_WINDOW; same street gives different
  countdowns per persona (elderly DO_NOT_GO vs student 60 min vs
  ambulance 110 min at +50 mm what-if trend)
- Officer: queue priority + impassable (~45 cm) estimate, no personal limit
- What-if monotonicity: +25/+50/+100 mm never lowers any zone's
  forecast depth or risk score; Velachery student countdown pulls in
  SAFE_WINDOW (225 min) → LEAVE_BEFORE 60 min (+50 mm) → ~35 min (+100 mm)
- Base scenario/data never mutated; reset (extra=0) reproduces the
  original assessment exactly
- API: /api/leave-now + /api/what-if 200s with SIMULATION labelling;
  unknown zone/persona, out-of-range/non-numeric extra rain → structured
  400 with field name; OpenAPI lists both endpoints

### Offline mode / PWA (tests/test_offline.py)
- Service worker: versioned caches, install/activate cleanup, fetch
  handler that never caches non-GET (SOS/reports/auth always network),
  app-shell precache with per-file failure tolerance, navigation +
  API network-first with last-saved fallback, auth never cached
- Manifest: valid JSON, standalone display, 192/512 icons exist
- Both builds reference manifest + theme-color + offline module
  (inlined verbatim in standalone; index ≡ OPEN-THIS-APP byte-identical)
- Queue: SOS/report enqueue offline with honest "not sent yet" label,
  sync-on-reconnect wiring, geo-map offline fallback in both builds
- Backend serves /sw.js (no-cache), /manifest.webmanifest
  (application/manifest+json), icons; CSP allows worker/manifest
- Queue logic also simulated in Node: dedupe, offline pill, failed
  sync stays queued with attempt count, retry syncs, state restore

### Tamil + English voice assistant (tests/test_voice_assistant.py)
- Intents: safety (English / Tamil script / transliterated), countdown,
  route (destination-only + two-zone Tamil), safe point, what-if
  (EN + Tamil, SIMULATION-labelled, countdown 225 → 60 min at +50 mm),
  SOS guidance (112, never claims sent), help + unknown fallback examples
- Persona detection overrides UI persona (elderly DO_NOT_GO vs student
  CAUTION, same street); replies contain actual verdict/depth/countdown
- API: EN + TA 200s; empty text / bad lang / bad persona / bad zone →
  structured 400 with field name; OpenAPI lists /api/voice/query
- Frontend: both builds carry the voice card + chips; static loads
  voice.js, standalone inlines it verbatim; mic-denied + unsupported
  states present; typed Judge-Demo step (no live mic)
- On-device parser also simulated in Node (Tamil safety, elderly
  contrast, route, safe point) with DOM stubs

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

### Verification-audit fixes (tests/test_audit_fixes.py)
- "waterlogging near station" now classifies as waterlogging (was
  electrical hazard at 20.7% — the category word itself was unseen in
  training); existing English + transliterated-Tamil phrases unchanged
- Vague descriptions are flagged `low_confidence`/`needs_confirmation`;
  a report relying on a low-confidence AI guess is rejected (400,
  field=hazard) until the user confirms the hazard manually — the same
  report with a manually chosen hazard saves (201)
- OpenAPI documents /api/auth/me, /api/auth/logout, GET /api/sos and
  PATCH /api/reports/{id} + /api/sos/{id} with bearer auth + 401/403
- HEAD returns GET headers with no body (health, static, 404 route)
