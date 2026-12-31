# SafePaadhai AI — Project Audit & Improvement Plan (V2 → V3)
*Audit date: 31 December 2026 · Auditor: Jarvis, at Santhosh's request*

## What existed (V2, verified by inspection)
- 23 files, ~1,900 lines: Python risk engine, Dijkstra safe routing,
  Tamil/English alerts, zero-dependency HTTP server, dashboard,
  one-click standalone HTML, AWS Lambda/SAM sketch, 8 passing unit tests,
  10-slide PPT, explanation + pitch docs.
- Strengths worth preserving: explainable scoring, persona-personalised
  verdicts ("One flood, many journeys"), honest simulated-data labelling,
  Judge Demo mode, Tamil alerts, equity-aware action queue.

## Weaknesses found
| # | Weakness | Severity | V3 fix |
|---|---|---|---|
| 1 | No database — citizen reports vanish on restart | High | SQLite with schema, migrations-by-init, seeded zones/safe points |
| 2 | No authentication or roles — anyone can do anything | High | PBKDF2 password hashing, hashed session tokens, citizen/officer/admin roles |
| 3 | "AI" was a hand-weighted formula only | High | Trained ML models (risk classifier + hazard text classifier) with holdout evaluation, model card, honest synthetic-data disclosure |
| 4 | Weak input validation (types, ranges, lengths) | Medium | Central validators, structured 400 errors, payload size limit |
| 5 | No rate limiting / security headers | Medium | Per-IP rate limit, CSP/nosniff/frame headers, no secrets in code |
| 6 | Frontend had no loading/error/empty states | Medium | Toasts, skeletons, API health indicator, offline demo-mode fallback |
| 7 | No API documentation | Medium | `docs/API.md` + machine-readable `/api/openapi.json` |
| 8 | Tests covered only core logic (8 tests) | Medium | Integration tests: auth, DB persistence, API errors, ML inference |
| 9 | No audit trail for officer actions | Medium | `audit_log` table for report/SOS status changes |
| 10 | PPT was 10 slides, no implementation depth | Medium | 17-slide engineering deck with architecture, DB, testing evidence |
| 11 | Team contributions undocumented | Low | Role-based contribution doc with placeholders (no invented names) |
| 12 | Sensor data simulated but no ingestion contract | Low | `/api/sensors/ingest` with device-key auth + validation, ready for ESP32/IoT Core |

## Improvement plan (executed in this upgrade)
AUDIT → PLAN → DEVELOP (backend+DB+auth) → AI (train/evaluate/serve) →
FRONTEND (wire to APIs, states) → TEST (report actual results) →
DOCUMENT (report, diagrams, Q&A) → PRESENT (17-slide PPT, hosted app).

## Honesty rules kept throughout
- Simulated sensor data stays labelled simulated.
- ML models are trained on clearly-labelled synthetic data generated from
  documented physical assumptions — metrics describe that dataset, not
  real-world flood accuracy. Production path: retrain on GCC/IMD history.
- No invented research, user feedback, team names or test results.
