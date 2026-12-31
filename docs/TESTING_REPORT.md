# SafePaadhai AI — Testing Report
*Actual run: 31 December 2026 · Command: `python3 -m unittest discover -s tests -v`*

## Result: 28 tests, all passing (8 core-logic + 20 V3 integration/ML)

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
frontend JS syntax-checked with Node; standalone app logic tested in Node
(persona verdicts, safe point, route proof, impact strip).

### Known limitations (not hidden)
No real sensor hardware connected yet; ML trained on synthetic/authored
data; voice alert depends on device speech synthesis; SQLite is the
hackathon database (schema maps to PostgreSQL/DynamoDB for production).
