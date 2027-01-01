# SafePaadhai AI — Complete Project Report
### Monsoon Safety OS for Everyone · KAIROS 2027
*Team: [team name] · Members: [names] · College: [college] — fill before submission*

## 1. Problem research
Chennai receives city/ward-level heavy-rain warnings, yet residents and
authorities do not know which streets, underpasses and drains will become
dangerous, when, or which route remains safe. Evidence: during Cyclone
Michaung (Dec 2023) official data reported 399 stormwater-stagnation
locations in Chennai and roughly 430–440 mm rain in 36 hours in parts of
the city (ThePrint, reporting official data). Urban flooding is decided
locally by drainage capacity, blockage, tide, slope and rain intensity
(Business Standard explainer on urban flood warning systems). No user
surveys were conducted by this team; none are claimed.

## 2. Requirements analysis
Functional: street-level risk + reasons; persona-personalised verdicts
(6 personas); safe routing; nearest safe point; SOS; citizen hazard
reports with AI classification; Tamil/English alerts + voice; authority
action queue with officer workflow; authentication and roles; sensor
ingestion API; feedback. Non-functional: works on basic phones and poor
connectivity (SMS/IVR design, offline one-click demo); explainability;
honest labelling of simulated/synthetic data; security (hashed passwords
and sessions, validation, rate limiting); accessibility (large text,
keyboard, voice).

## 3. Proposed solution & uniqueness
"One flood, many journeys": one risk engine, six persona decisions. The
same Velachery street (~26 cm forecast) is CAUTION for a student and
DO NOT GO for an elderly/wheelchair user. Existing weather apps forecast
rain; SafePaadhai converts rain + drain health + citizen reports into
decisions: go/no-go per person, safest route, nearest shelter, SOS, and
where pumps go first (risk × who is exposed).

## 4. System architecture & technology selection
See ARCHITECTURE.md and diagrams/. Python stdlib REST backend, SQLite,
vanilla-JS responsive frontend, hand-built ML (logistic regression +
Naive Bayes), AWS production path (IoT Core, Lambda, DynamoDB,
SageMaker, Bedrock, SNS, Amplify). Chosen for zero-install reliability,
explainability and serverless cost shape (idle ≈ free, scales in storms).

## 5. AI integration — what is AI and what is not
AI: (1) logistic-regression flood-risk classifier (probability a street
becomes impassable in ~60 min), trained on documented synthetic data
with holdout metrics in TESTING_REPORT.md; (2) Naive Bayes hazard text
classifier (English + transliterated Tamil; low-confidence guesses are flagged and must be confirmed manually, never silently saved); (3) optional LLM alert
polishing behind environment-variable keys with template fallback.
Not AI: Dijkstra routing, persona thresholds, action-queue formula,
approved alert templates, explainable weighted risk score. Simulated
results are never presented as real AI outputs or real sensor data.

## 6. Feature prioritisation
Must: risk map, personas, safe route, alerts, action queue, reports,
SOS, auth, DB. Should: ML probability, AI classification, safe points,
voice, Judge Demo. Could: LLM polishing, feedback. Won't (48h): native
mobile apps, live IMD integration, hardware fleet — roadmap items.

## 7. Development milestones (actual)
V1 risk engine + routing + alerts + dashboard → V2 personas, Am-I-Safe,
SOS, safe points, Judge Demo, one-click/hosted app → V3 audit, SQLite,
auth/roles, validation, trained ML models, API docs → geographical
risk intelligence (MapLibre/OSM graph-to-map, 7 geo APIs, route proof)
→ Leave-Now countdown + What-if rain simulator → offline mode
(installable PWA, SOS/report queue-sync, SMS fallback in hosted app).
Current state (1 Jan 2027): 103 tests passing, 7-slide deck (last slide
Conclusion, no images), live GitHub Pages app + hosted app.
Registration deadline 5 Jan 2027; event 22–24 Jan 2027.

## 8. Debugging & testing
See TESTING_REPORT.md (94 passing tests, actual run). Notable fixes:
app not opening without a server → one-click standalone + hosted app;
duplicate </style> breaking V2 styles → fixed and re-tested; ML recall
too low at 0.5 threshold → class weighting + train-chosen threshold.

## 9. Social impact & future scope
Earlier, personal decisions for the most vulnerable; pump deployment by
exposure not complaint volume; Tamil-first alerts for basic phones.
Future: real ESP32 sensor nodes, GCC/IMD data retraining, pump
automation triggers, school/hospital evacuation checklists, replication
to Mumbai/Kochi/Vizag with local languages.

## 10. Limitations
Simulated sensors; synthetic ML training data; authored hazard examples;
SQLite scale; voice depends on device. Each has a stated production path.
