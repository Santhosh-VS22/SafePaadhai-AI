# SafePaadhai AI — Judge Q&A (32 questions)

**1. Isn't this just a weather app?**
Weather apps forecast rain over a district. We model what rain does to a specific street — drainage, blockage, tide, elevation — and output decisions per person: go/no-go, route, shelter, pump order.

**2. What is genuinely unique?**
One flood, many journeys: six personas get different verdicts for the same street from one engine, plus equity-aware pump prioritisation. Nobody else personalises flood safety this way.

**3. Is your data real?**
Sensor data in the demo is simulated and labelled. The pipeline, DB, auth, routing and ML inference are real and tested. Production ingests ESP32/IoT Core + IMD feeds through the same API.

**4. How accurate is the ML model?**
On synthetic holdout data: accuracy, precision, recall and F1 are in the model card and testing report. We do not claim real-world accuracy until retrained on GCC/IMD history.

**5. Why logistic regression, not deep learning?**
Explainability, tiny data, trains in seconds, coefficients judges can inspect. Deep learning would be theatre here.

**6. Why is recall emphasised?**
Missing a flood costs more than a false alarm. We class-weighted training and chose the threshold on training data by F1.

**7. What does the hazard classifier do?**
Naive Bayes over English + transliterated Tamil examples; residents type what they see, AI suggests the category, human can override.

**8. What if AI classification is wrong?**
The user sees confidence and can change the category before submitting. Reports only raise caution; they cannot declare a street safe.

**9. Why SQLite?**
Zero-config, transactional, perfect for hackathon scale. Schema maps to PostgreSQL/DynamoDB; API contract unchanged.

**10. How is authentication secured?**
PBKDF2-HMAC-SHA256, 260k iterations, per-user salt; session tokens stored hashed; role checks server-side; generic login errors.

**11. How do you prevent SQL injection / abuse?**
Parameterised queries everywhere, central validation, 64 KB body cap, per-IP rate limiting, security headers, secrets only from environment variables.

**12. Who can acknowledge reports?**
Officer/admin roles only; every status change is audit-logged with actor and time.

**13. What happens when the network fails?**
One-click offline demo, SMS/IVR alert design, cached safe routes in production app, approved templates if LLM/API fails.

**14. What if a sensor dies?**
Battery telemetry + health checks in production; scoring degrades to rainfall + drain-health; dead zones are flagged, not silently trusted.

**15. Why AWS serverless?**
Flood load is bursty: idle for months, city-wide in a storm. Lambda/DynamoDB/SNS scale with the emergency and cost ~nothing between monsoons.

**16. Where does Bedrock fit?**
Optional, guardrailed alert drafting from approved templates. Facts never come from the LLM; failure falls back to templates.

**17. How does safe routing work?**
Dijkstra where road cost = distance × flood-risk penalty + hazard penalty; critical segments blocked; if no safe route exists it says so honestly.

**18. How is the action queue ranked?**
Priority = risk × population vulnerability × exposure, SOS-boosted. A hospital street can outrank an empty arterial road.

**19. Why six personas?**
Because 25 cm of water is a delay for a student, a stall for a rider, and a danger for a wheelchair user. One threshold fits nobody.

**20. How do elderly users without smartphones benefit?**
SMS/IVR in Tamil, large-text and voice in the app, family/volunteer SOS, safe-point routing.

**21. How do you stop fake reports?**
Corroboration, AI confidence display, officer moderation, audit trail, asymmetric trust: reports raise caution only.

**22. What about privacy?**
Zone-level alerts, no individual tracking required, role-scoped officer access, hashed credentials.

**23. Who pays for this?**
Municipal corporations/smart-city missions per ward (B2G); campuses, hospitals, logistics (B2B). Sensor deployment + maintenance in contract.

**24. What is the moat?**
Drain-health + citizen-report data compounding every monsoon and ward-level calibration that rainfall data alone cannot copy.

**25. Can this work in other cities?**
Yes: same engine, local zones/drains/languages. Mumbai, Kochi, Vizag are natural next pilots.

**26. What did you actually build vs use libraries?**
Backend, DB layer, auth, validation, ML training/inference, routing, frontend — all hand-built on Python/JS standard libraries. No copied template.

**27. How many tests and what do they cover?**
103 automated tests: core logic, auth, DB persistence, API errors, ML behaviour (incl. low-confidence classifier guard), sensor ingest, officer workflow, geo APIs, Leave-Now/What-if, offline/PWA. Actual report in docs/TESTING_REPORT.md.

**28. What breaks first at scale?**
SQLite writes and single-process server. Migration path: PostgreSQL/DynamoDB + Lambda/API Gateway, already sketched in aws/.

**29. How will you validate with real data?**
Back-test against recorded waterlogging points, publish precision/recall per risk level, calibrate thresholds per ward with GCC.

**30. What will you finish in 48 hours at the venue?**
Deploy this stack on AWS, connect one live ESP32 water-level node, freeze scope, rehearse demo. Everything else is roadmap.

**31. Why should you be in the Top 75?**
Real local problem, unique persona decision layer, working full-stack + ML prototype, honest engineering, and a demo judges can verify in 60 seconds.

**32. What is your biggest limitation?**
Synthetic training data and simulated sensors. We label both, show metrics honestly, and have a concrete retraining/ingestion path.

