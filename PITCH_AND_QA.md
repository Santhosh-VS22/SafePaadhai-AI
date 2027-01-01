# SafePaadhai AI — Pitch Scripts & Judge Q&A

## The one line judges will remember
**"One flood, many journeys."** The same street is CAUTION for a student
and DO NOT GO for a grandmother in a wheelchair. SafePaadhai is the only
system that personalises flood safety for six personas — student, elderly,
parent, delivery rider, ambulance and ward officer — from one risk engine.
Open the app, press **▶ Judge Demo**, and let it prove itself in 60 seconds.

## 30-second elevator pitch
"One flood, many journeys. Chennai gets rain warnings for the whole city — but nobody tells you whether
*your street* will flood, which route home is safe, or where the corporation
should send pumps first. SafePaadhai AI turns rain, water-level, drain-health
and citizen-report data into street-level flood risk with reasons, safe
routes, Tamil-English SMS alerts, and a prioritised action queue for
authorities. We built a working demo, and it runs on AWS serverless so it
scales exactly when the storm hits. Warnings don't save people. Decisions do."

## 2-minute Round 1 pitch (memorise the beats, not the words)
1. **Hook (20s):** "One flood, many journeys. In December 2023, Cyclone Michaung left 399 locations in
   Chennai under stagnant water. People had warnings — what they didn't have
   was street-level answers."
2. **Problem (25s):** "A ward-level bulletin can't tell a student in
   Semmancheri if the Sholinganallur junction is passable, or tell an officer
   which of 50 flooded streets gets the first pump. Flooding is local:
   drains, blockage, tide and slope decide it street by street."
3. **Solution (35s):** "SafePaadhai scores every street zone 0–100 and
   explains why. It forecasts water depth for the next hour, routes people
   around flooded roads and open manholes, alerts residents in Tamil and
   English even on basic phones, and gives authorities an action queue
   ranked by risk and who is exposed — hospitals and vulnerable housing first."
4. **Proof (25s):** "This is working today — live map, scenario simulator,
   safe routing, citizen reports that re-score a street instantly, bilingual
   alerts, 94 passing tests. Demo data is simulated; the production design is
   IoT Core, Lambda, DynamoDB, SageMaker and SNS on AWS."
5. **Close (15s):** "Warnings don't save people. Decisions do. SafePaadhai
   turns every warning into a decision — for residents, and for the city."

## 5-minute version: add these
- Demo live: Michaung-like burst → Velachery detail → safe route →
  citizen report → Tamil alert → action queue. (See `docs/DEMO_SCRIPT.md`)
- 48-hour plan and team roles. Business model: B2G per-ward SaaS + sensors.
- Honest limitations + mitigations (below). Judges reward teams that know
  their weak points before being asked.

## Judge Q&A — likely questions, strong answers

**Q: Isn't this just a weather app?**
A: Weather apps forecast rain over a district. We model what the rain *does*
to a specific street — drainage, blockage, tide, elevation — and output
decisions: route, alert, pump order. Different layer of the stack.

**Q: Your data is simulated. Why should we believe the model?**
A: The demo proves the pipeline and decision logic end-to-end. The scoring
features are the same ones a SageMaker model trains on with historical
waterlogging labels, and the explainable engine stays as an audit/fallback.
We label simulated data as simulated — we'd rather be honest than impressive.

**Q: How accurate is it?**
A: We won't invent a number. Validation plan: back-test against recorded
waterlogging points from Michaung and later monsoons, report precision/recall
per risk level, calibrate thresholds per ward. Targets, not claims.

**Q: What if sensors fail or there's no network?**
A: Battery/solar telemetry with dead-sensor detection in CloudWatch; scoring
degrades gracefully to rainfall + drain-health; alerts go by SMS/IVR, and
safe routes can be cached offline. A flood system must fail soft.

**Q: Why AWS / why serverless?**
A: Load is bursty — idle for months, city-wide during a storm. IoT Core,
Lambda, DynamoDB on-demand and SNS scale with the emergency and cost almost
nothing between monsoons. That cost shape is what makes B2G viable.

**Q: How do you stop fake citizen reports?**
A: Corroboration weighting (multiple independent reports), photo proof,
moderation queue, and reports only *raise* caution — they can't declare a
street safe. Asymmetric trust by design.

**Q: Who pays?**
A: Municipal corporations/smart-city missions per ward, plus campuses,
hospitals and logistics fleets that lose money when streets flood. Sensor
deployment and maintenance are part of the contract.

**Q: What about privacy?**
A: Alerts are zone-based; no individual tracking is required. Authority
access is role-scoped per ward through Cognito.

**Q: What will you actually finish in 48 hours?**
A: The decision layer you see today, deployed on AWS, plus one live ESP32
water-level node publishing to IoT Core. Scope is frozen; everything else is
roadmap. (Show the hour-by-hour plan.)

**Q: Why will this win / what's the moat?**
A: Drain-health and citizen-report data compound every monsoon, and
ward-level calibration can't be copied from public rainfall data. Plus the
equity-aware action queue — nobody else ranks pumps by who is exposed.

## Delivery tips
- One speaker for the story, one driver for the demo. Never read slides.
- Say "simulated demo data" before a judge discovers it. Honesty = credibility.
- End every answer by returning to the user: resident, officer, student.
- Keep a recorded backup demo video. Venue Wi-Fi owes you nothing.
