# 🌊 SafePaadhai AI — Monsoon Safety OS for Everyone

**One flood, many journeys.** A hyperlocal urban-flood intelligence system for
Chennai that gives six kinds of people — student, elderly/wheelchair user,
parent & child, delivery rider, ambulance crew and ward officer — different
safety decisions for the same street.

Built for **KAIROS 2027** (AWS Student Builder Group, Sathyabama Institute of
Science and Technology, Chennai, 22–24 January 2027).

## ▶️ Live application — run it in Chrome (anyone, no installation)

### 👉 https://santhosh-vs22.github.io/SafePaadhai-AI/

Open that link in Chrome (or any browser) on phone or computer. The demo
runs entirely in the browser with clearly-labelled simulated sensor data.
You can also open `index.html` / `OPEN-THIS-APP.html` from this repository.

## 🖥️ Run the full stack locally
```bash
git clone https://github.com/Santhosh-VS22/SafePaadhai-AI.git
cd SafePaadhai-AI
python3 ml/train_models.py   # train the ML models
python3 run.py               # http://localhost:8000
python3 -m unittest discover -s tests -v   # 103 tests
```
Demo logins: `officer@safepaadhai.demo / Officer@123` ·
`citizen@safepaadhai.demo / Citizen@123` (change via `.env`, see `.env.example`)

## 🧰 Technology used
| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, vanilla JavaScript, SVG map, Web Speech API |
| Backend | Python 3 standard library REST API (`http.server`) |
| Database | SQLite (schema maps to PostgreSQL / DynamoDB) |
| Authentication | PBKDF2-HMAC-SHA256, hashed session tokens, role-based access |
| AI / ML | Logistic regression (flood-risk), Naive Bayes (hazard text), optional LLM alert polishing via env keys |
| Algorithms | Dijkstra risk-weighted routing, explainable weighted risk engine |
| Cloud (production) | AWS IoT Core, Lambda, DynamoDB, SageMaker, Bedrock, SNS, Amplify |
| CI/CD | GitHub Actions (tests + GitHub Pages deploy) |

## 📂 Repository structure
```
index.html / OPEN-THIS-APP.html   Browser demo (GitHub Pages)
static/                           Frontend: index.html, app.js, voice.js, offline.js, styles.css
app/                              Backend: server, db, auth, ml, risk engine, routing, geo, voice assistant
ml/train_models.py                ML training pipeline (+ model.json)
data/                             Sample sensor data
docs/                             Report, API docs, architecture, testing, Q&A
aws/                              Lambda handler, SAM template, architecture notes
scripts/                          Sensor simulator
tests/                            103 automated tests
```

## ✨ Features
Geographical Risk Intelligence map (MapLibre + OpenStreetMap: graph node →
real map fly-to, clustered risk markers, heatmap, search, my-location,
route comparison) · Persona-personalised safety verdicts · Am-I-Safe with Tamil/English voice
alerts · safest-route planning with risk-reduction proof · nearest safe
shelter/hospital · SOS with authority-queue boost · citizen hazard reports
with AI classification · officer acknowledge/resolve workflow · Tamil/English
alerts · authority action queue (risk × who is exposed) · **Leave-Now countdown**
(minutes until water crosses *your* persona limit — estimate, not a guarantee) ·
**What-if rain simulator** (drag +0–100 mm extra rain; map/verdicts/countdown
recompute live, labelled SIMULATION, base data never mutated) ·
**Offline mode (PWA)** — installable; verdicts/countdown/what-if keep
working with no network on last-saved data (timestamp shown, never
called live); SOS/reports queue on-device and sync on reconnect ·
**Tamil + English voice assistant** — ask by voice or typing ("வேளச்சேரி பாதுகாப்பா?" / "Safe route to Anna Nagar"); rule-based intent parser (not an LLM) answering from the real verdict/countdown/route engine, spoken reply in the same language · 60-second Judge Demo.

## 📴 Offline mode — try it
Open the live app once while online (the service worker saves it on
your device; use **Install app** if offered). Then switch on airplane
mode / DevTools → Network → Offline and reload: the app still opens,
the pill says *"You are offline — showing last saved data from HH:MM"*,
and persona verdicts, the Leave-Now countdown and the what-if slider
all keep working on-device. Send an SOS or hazard report offline — it
is queued visibly on the device (never claimed as sent) and syncs
automatically when the connection returns (full-stack build; the
standalone demo keeps it labelled "saved on this device"). Unviewed
map tiles may be unavailable offline — the location list still works.


## 🎙️ Voice assistant — Tamil + English

Tap **🎙️ Tap and speak** (தமிழ் / English toggle), type a question, or
tap an example chip. Try: *“வேளச்சேரி பாதுகாப்பா?”*, *“eppo kelambanum?”*,
*“Is Velachery safe for elderly?”*, *“Safe route to Anna Nagar”*,
*“What if 50 mm more rain falls in Velachery?”* Answers use your persona,
the Leave-Now countdown and the safest route, and are spoken back in the
same language. Understanding is a **rule-based intent parser**
(`app/voice_assistant.py`, `POST /api/voice/query`) — not an LLM; unknown
questions get example questions, never a made-up answer, and SOS questions
direct you to 112 + the SOS card without claiming anything was sent.

Browser honesty: speech recognition uses the Web Speech API — **Chrome /
Edge work best**, mic permission is required, and in some browsers
recognition is processed online (so voice input may need internet even
though the app itself works offline). Typed questions and example chips
always work without a mic; the Judge Demo uses a typed Tamil example so
it never depends on hall noise or mic permission.

**Voice not heard? Troubleshooting:** keep **🔊 Voice ON**, turn device
sound up, and tap **🔊 Listen / கேளுங்கள்** under any answer to replay it.
Many Windows Chrome installs have **no Tamil text-to-speech voice**, so a
Tamil answer is then spoken in **Tanglish** (romanised Tamil, e.g.
"Velachery: periyavarkku poga vendam") with an English voice, with an
on-screen note — the displayed answer stays in Tamil script. For native
Tamil voice install a Tamil TTS voice (Windows: Settings → Time &
language → Speech → add Tamil; Android: Settings → Text-to-speech), or
switch the assistant to English. Allow microphone permission for voice
input; typed questions always work.

## 🧠 AI honesty
ML models are trained on documented **synthetic/authored data** (holdout:
accuracy 0.9325, precision 0.7963, recall 0.5931, F1 0.6798, n=1200) and
labelled as such everywhere. Sensor data in the demo is simulated.
Production retrains on municipal/IMD history and ingests real sensors.

## 📄 Documentation
[Project report](docs/PROJECT_REPORT.md) · [API](docs/API.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Testing](docs/TESTING_REPORT.md) ·
[Judge Q&A](docs/JUDGE_QA_32.md) · [3-min demo](docs/DEMO_3MIN.md) ·
[Module guide](docs/MODULE_GUIDE.md) · [Audit](docs/AUDIT_AND_PLAN.md)

---
*Warnings don't save people. Decisions do.*


---

**KAIROS 2027 · AWS Student Builder Group, Sathyabama Institute of Science and Technology**

SafePaadhai AI is a hyperlocal urban-flood intelligence system for Chennai.
City-level rain warnings tell people *that* it will rain. SafePaadhai answers
the questions people and authorities actually face:

1. **Which streets** will flood, how deep, and in how many minutes?
2. **Which route home** avoids flooded roads, underpasses and open manholes?
3. **Where should pumps and rescue teams go first** — based on risk *and*
   who is exposed (hospitals, schools, elderly and low-income housing)?
4. **How do we warn everyone**, including people with basic phones, in Tamil
   and English, even when connectivity is poor?

## V3 — full engineering upgrade
Backend REST API + SQLite database + authentication/roles + trained ML
models (risk classifier + hazard text classifier) + geographical risk
intelligence map (MapLibre/OSM, graph→map navigation, route comparison)
+ 103 automated tests.
Docs: `docs/GEO_RISK_INTELLIGENCE.md`, `docs/AUDIT_AND_PLAN.md`, `docs/PROJECT_REPORT.md`, `docs/API.md`,
`docs/ARCHITECTURE.md`, `docs/TESTING_REPORT.md`, `docs/JUDGE_QA_32.md`,
`docs/DEMO_3MIN.md`, `docs/MODULE_GUIDE.md`, `docs/TEAM_CONTRIBUTIONS.md`.

```bash
python3 ml/train_models.py   # train ML models (synthetic data, labelled)
python3 run.py               # full app: http://localhost:8000
python3 -m unittest discover -s tests -v   # 103 tests
```
Demo logins: officer@safepaadhai.demo / Officer@123 ·
citizen@safepaadhai.demo / Citizen@123 (change via env, see .env.example)

## Open the app (easiest — one click)

**Double-click `OPEN-THIS-APP.html`.** That's it. No Python, no server,
no internet needed. It contains the full dashboard in a single file.

## Run the full-stack demo (optional)

Requires Python 3.10+. No third-party packages.

```bash
cd SafePaadhai-AI
python3 run.py
# open http://localhost:8000
```

**New in V2 (judge edition):** 6 personas (student, elderly/wheelchair,
parent & child, delivery rider, ambulance, ward officer) get different
safety verdicts for the same street; "Am I safe?" with voice alerts and
large-text mode; nearest safe shelter/hospital; SOS that boosts your zone
in the authority queue; route risk-reduction proof vs the shortest route;
impact strip; and a one-click **▶ Judge Demo (60 sec)** guided tour.

Try this demo flow:
1. Click **🌀 Michaung-like burst** — watch south Chennai turn red.
2. Click **Velachery** — see the score, the 60-minute depth forecast and *why*.
3. Click **Velachery** in the network graph — the **Geographical Risk
   Intelligence** map (MapLibre + OpenStreetMap) flies to real Velachery
   with clustered colour-coded risk markers, heatmap/risk-zone layers,
   search, my-location, nearby hotspots, history and precautions.
4. Find the safest route **Semmancheri → Anna Nagar** — then see the **exact road route** on a real map (OpenStreetMap + OSRM) with turn-by-turn directions, distance/time, and an **Open in Google Maps** button that follows the same safe waypoints.
5. Report an **open manhole** in Velachery — the risk updates instantly.
6. Toggle alerts to **தமிழ்** and read the SMS a resident would receive.
7. Check the **Authority action queue** — where pumps go first, and why.

Run tests:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/simulate_sensors.py --burst
```

## What's inside

| Path | What it is |
|---|---|
| `app/risk_engine.py` | Explainable 0–100 flood-risk scoring + depth forecast + action queue |
| `app/routing.py` | Risk-weighted Dijkstra safe routing (refuses to fake a safe route) |
| `app/geo.py` | Geographical risk intelligence: locations, nearby, GeoJSON zones, history, route comparison, live-data status |
| `app/alerts.py` | Tamil/English alert templates for SMS, IVR, push |
| `app/data.py` | 17 Chennai demo zones + road graph (simulated sensors) |
| `app/server.py` | Zero-dependency API + dashboard server |
| `static/` | Live risk-map dashboard (HTML/CSS/JS) |
| `aws/` | Lambda handler, SAM template, AWS architecture |
| `tests/` | 8 unit tests |
| `EXPLANATION.md` | Full project explanation + code walkthrough |
| `PITCH_AND_QA.md` | 2-minute & 5-minute pitch scripts + judge Q&A |
| `docs/` | Demo script + submission checklist |

## Honesty box (say this to judges before they ask)
- Demo sensor data is **simulated** and labelled as such.
- The MVP risk model is an **explainable scoring engine**; production trains
  a SageMaker model on historical waterlogging labels, keeping the explainable
  engine as fallback/audit.
- SafePaadhai **supports** official IMD/municipal warnings; it never replaces them.

## AWS production architecture
Sensors → **IoT Core** → **Lambda/Kinesis** → **DynamoDB + S3** →
**SageMaker** (risk model) + **Bedrock** (alert drafting with guardrails) →
**SNS/Pinpoint** (SMS/IVR/push) + **Amplify/CloudFront** dashboards,
**Cognito** for ward officers, **CloudWatch** for sensor/model health.
See `aws/architecture.md`.
