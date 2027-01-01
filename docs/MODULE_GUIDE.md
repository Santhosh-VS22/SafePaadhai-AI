# Code Module Guide — explain every part to judges

| Module | Responsibility | Key idea |
|---|---|---|
| `app/data.py` | 17 Chennai zones + road graph (simulated sensors) | Single source of demo geography |
| `app/risk_engine.py` | Explainable 0–100 score, depth forecast, action queue | Weighted drivers + rain×blockage interaction, logistic squash, top-3 reasons |
| `app/routing.py` | Safest route | Dijkstra, cost = distance × risk penalty + hazards, honest no-safe-route warning |
| `app/alerts.py` | Tamil/English alert templates | Approved wording, action-first, channel by severity |
| `app/db.py` | SQLite schema, seeding, audit | Parameterised SQL, FKs, indexes, hashed sessions |
| `app/auth.py` | Passwords + sessions | PBKDF2 260k iterations, constant-time verify, hashed tokens |
| `app/validation.py` | Central input validation | Types/ranges/allowlists, structured errors |
| `app/ml.py` | ML inference + optional LLM | Risk probability, hazard NLP, env-key LLM with template fallback |
| `app/server.py` | REST API + static hosting | Rate limit, security headers, role guards, OpenAPI |
| `ml/train_models.py` | Training pipeline | Synthetic generation, logistic regression, Naive Bayes, holdout metrics |
| `static/` | Responsive dashboard | Personas, Judge Demo, auth UI, toasts, loading/error states |
| `aws/` | Production deployment sketch | Lambda handler, SAM template, architecture |
| `tests/` | 103 automated tests | Core, API, DB, auth, ML, geo, Leave-Now/What-if, offline, audit fixes |

## Frontend → backend workflow
Browser → REST (Bearer token if logged in) → validation → role check →
DB/ML/decision engine → structured JSON → UI updates with loading,
success (toast) and error states. No page reloads; no fake live data —
backend failure shows an explicit banner.
