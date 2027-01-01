# SafePaadhai AI — Complete Explanation

## 1. Problem statement (use this wording in Round 1)

> **Chennai receives city- and ward-level heavy-rain warnings, but residents
> and authorities still do not know which specific streets, underpasses and
> drains will become dangerous, when they will flood, or which route remains
> safe. SafePaadhai AI converts rainfall, water-level, drain-health and
> citizen-report data into street-level flood risk, safe routes, multilingual
> alerts and a prioritised action queue for authorities — so warnings become
> decisions, and decisions save time, property and lives.**

### Why this problem is real
- During Cyclone Michaung (Dec 2023), official data reported **399 stormwater
  stagnation locations** across Chennai, and stations recorded roughly
  **430–440 mm of rain in 36 hours**.
  Source: https://theprint.in/india/power-cuts-floods-scramble-for-essentials-chennai-grinds-to-a-halt-in-aftermath-of-cyclone-michaung/1875217/
- Urban flooding is decided locally: drainage capacity, blocked outfalls,
  tide timing, land slope and short-duration rain intensity matter as much
  as total rainfall — which is why two neighbouring streets can have
  completely different outcomes.
  Source: https://www.business-standard.com/amp/india-news/how-urban-flood-warning-systems-work-mumbai-chennai-show-the-way-126070900246_1.html
- The venue itself is in south Chennai (Semmancheri/Sholinganallur corridor),
  an area that repeatedly waterlogs — judges will recognise the problem.

### The gap in existing systems
Weather apps and IMD bulletins answer *"how much rain, over which district?"*
They do not answer: *Is my street safe? Which route avoids the flooded
underpass? Which drain should the corporation clear first?* SafePaadhai is
the **last-mile decision layer** between a forecast and an action.

## 2. Solution in one picture

```
Rain + tide + water-level sensors + drain health + citizen reports
                              │
                    Explainable AI risk engine
                    (score 0–100 per street zone,
                     30/60/120-min depth forecast,
                     top-3 reasons for every score)
                              │
        ┌─────────────────────┼──────────────────────┐
   Residents             Authorities              Everyone
   safe route home       action queue             Tamil/English
   + street alerts       (pumps/rescue first)     SMS · IVR · push
```

### Five features that make it more than "another flood app"
1. **Hyperlocal risk, with reasons.** Every red zone explains itself
   ("drain blockage 31%, rainfall intensity 27%, current depth 22%").
   Officials trust and can defend decisions they can explain.
2. **Safe routing, not just warnings.** Dijkstra routing where road cost =
   distance × flood-risk penalty + hazard penalty. If no safe route exists,
   the system says so instead of inventing one.
3. **Equity-aware action queue.** Pump/rescue priority = risk × population
   vulnerability. A street beside a hospital or resettlement housing can
   outrank a higher-risk empty arterial road.
4. **Citizen sensing.** One tap reports a blocked drain / open manhole /
   electrical hazard and instantly re-scores that street for everyone.
5. **Works when networks don't.** SMS/IVR alerts in Tamil and English for
   basic phones; offline-cached safe routes in the production app.

## 3. How the code works (walkthrough for judges)

### `app/risk_engine.py` — the brain
- Each zone has elevation, drain capacity, blockage, current water depth,
  population and vulnerability (`app/data.py`, 17 Chennai zones).
- Seven normalised drivers (rainfall, depth, blockage, drainage gap,
  low-lying terrain, tide backflow, reported hazards) are weighted and
  summed, plus an **interaction term**: heavy rain × blocked drains is
  worse than either alone. A logistic curve squashes the result to 0–100.
- A simple water-balance model forecasts depth at 30/60/120 minutes:
  inflow from rain minus drainage outflow (reduced by blockage and tide).
- Output includes score, level (LOW/MODERATE/HIGH/CRITICAL), forecast,
  top-3 contributing factors, recommended action and priority score.

### `app/routing.py` — safest way home
- Builds the road graph, penalises edges through risky zones quadratically,
  and treats CRITICAL segments as blocked.
- Runs Dijkstra. If every path is critical, returns the least-risk route
  **with an explicit warning** — a deliberate safety design choice.

### `app/alerts.py` — last-mile warning
- Approved Tamil/English templates per risk level, each stating the place,
  expected depth, time window and the action to take.
- HIGH/CRITICAL alerts go to push + SMS + IVR; lower levels are push-only
  to avoid alert fatigue.

### `app/server.py` + `static/` — the demo
- Zero-dependency Python API (`/api/segments`, `/api/route`,
  `/api/action-queue`, `/api/alerts`, `/api/report`) and a live dashboard:
  risk map, scenario simulator (normal / heavy / Michaung-like burst),
  rainfall-tide-blockage sliders, route planner, citizen reporting,
  bilingual alerts. Runs on any laptop with `python3 run.py`.

### `aws/` — production path
- `lambda_handler.py`: IoT Core / API Gateway ingestion + scoring,
  DynamoDB state, SNS alert fan-out.
- `template.yaml`: deployable SAM stack (Lambda, DynamoDB, S3, SNS).
- `architecture.md`: full AWS design and MVP-vs-production table.

### Tests
103 automated tests verify score ranges, explainability, monotonicity
(more rain / more blockage ⇒ more risk), queue ranking, routing, bilingual
alerts, backend/auth/ML, geo APIs, Leave-Now/What-if, offline/PWA and
audit fixes (classifier low-confidence guard, OpenAPI, HEAD):
`python3 -m unittest discover -s tests -v`

## 4. AWS architecture (why each service earns its place)
| Service | Role | Why |
|---|---|---|
| IoT Core | Sensor telemetry (MQTT) | Secure device identity at drain/underpass scale |
| Lambda + Kinesis | Validate, score, stream | Event-driven; scales with the storm, idle cost ≈ 0 |
| DynamoDB + S3 | Latest state + raw history | Fast reads for dashboards; data lake for training |
| SageMaker | Trained risk model | Learns per-ward patterns from historical labels |
| Bedrock | Alert drafting (guardrailed) | Plain-language Tamil/English from approved templates |
| SNS / Pinpoint | SMS, IVR, push | Reaches basic phones, not just smartphones |
| Amplify + CloudFront | Dashboards | Fast, cheap, global edge delivery |
| Cognito | Ward-officer access | Each officer sees only their ward |
| CloudWatch | Sensor/model health | Detects dead sensors and model drift |

## 5. 48-hour build plan (what your team does at the venue)
- **Hours 0–6:** Freeze scope. Deploy API + dashboard skeleton on AWS
  (Amplify + Lambda). Assign owners: frontend, backend/AWS, ML/data, pitch.
- **Hours 6–18:** Risk engine + map + scenario simulator. One ESP32 +
  ultrasonic sensor publishing to IoT Core as the live hardware proof.
- **Hours 18–30:** Safe routing, citizen reports, Tamil/English alerts via SNS.
- **Hours 30–40:** Authority action queue, polish, failure-mode testing
  (sensor offline, no safe route, alert dedup).
- **Hours 40–48:** Demo rehearsal ×3, backup video, final deck, sleep in shifts.

## 6. Impact & business model (no invented numbers)
- **Customers:** municipal corporations / smart-city missions (B2G),
  campuses, hospitals, logistics and insurers (B2B) who need street-level
  flood decisions.
- **Revenue:** per-ward SaaS + sensor-node deployment/maintenance contracts.
- **Impact targets to state as targets:** earlier street-level warning than
  ward bulletins, fewer vehicles stranded in underpasses, pump deployment
  ordered by exposure instead of complaint volume.
- **Moat:** drain-health + citizen-report data that improves every monsoon,
  and ward-level calibration competitors can't copy from rainfall data alone.

## 7. Risks & honest limitations
- Sensor theft/power loss → solar + battery telemetry, dead-sensor detection,
  graceful degradation to rainfall-only scoring.
- False citizen reports → moderation, corroboration weighting, photo proof
  in production.
- Model accuracy → validate against historical waterlogging points; publish
  precision/recall; keep explainable fallback; official warnings prevail.
- Privacy → zone-level aggregation, no individual tracking needed for alerts.

## 8. Future scope
River/lake-level integration, pump automation triggers, school/hospital
evacuation checklists, insurance risk maps, and replication to other
coastal cities (Mumbai, Kochi, Vizag) with local-language alerts.

## 9. V2 — Monsoon Safety OS for Everyone (the uniqueness upgrade)

Most flood projects stop at a red map. SafePaadhai's differentiator is
**"One flood, many journeys"**: the same street is a different decision
for different people, so one risk engine personalises the answer.

| Persona | Safe water limit | What changes |
|---|---|---|
| 🎓 Student | ~30 cm | Hostel/warden advice, document checklist |
| 👵 Elderly / Wheelchair | ~10 cm | Early move to safe point, medicine checklist |
| 👨‍👩‍👧 Parent & Child | ~15 cm | Child-safety warnings, school contacts |
| 🛵 Delivery Rider | ~20 cm | Proof to decline red-zone orders |
| 🚑 Ambulance | ~35 cm | Lowest-max-risk hospital routing |
| 🏛️ Ward Officer | — | Pump/rescue action queue |

Demo proof: in Velachery (forecast ~26 cm in 60 min) a student gets
**CAUTION** while an elderly user gets **DO NOT GO** — same data,
different decision. That single interaction is the pitch.

Other V2 features: "Am I safe?" verdict + voice alert (Tamil/English) +
large-text accessibility mode; nearest safe shelter/hospital routing;
SOS message generator that boosts the zone in the authority queue;
route risk-reduction proof (safe route peak risk vs shortest route);
live impact strip; and a guided 60-second Judge Demo mode so the
presentation runs itself even if the presenter is nervous.
