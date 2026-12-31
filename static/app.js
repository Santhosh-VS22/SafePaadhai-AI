// SafePaadhai AI V3 frontend — wired to the REST backend (docs/API.md).
// Every control calls a real API. If the backend is unreachable the UI
// says so plainly and points to the one-click demo file instead of
// silently showing fake "live" data.
const $ = (id) => document.getElementById(id);
const COLOUR = { LOW: "#2ed573", MODERATE: "#ffb020", HIGH: "#ff7a1a", CRITICAL: "#ff3b57" };
const SCENARIOS = { normal: { rain: 12, tide: 6, block: 0 },
                    heavy: { rain: 38, tide: 9, block: 0 },
                    extreme: { rain: 82, tide: 16, block: 20 } };
const PERSONAS = {
  student:  { label: "🎓 Student", threshold: 30,
    advice: "Avoid waterlogged shortcuts and underpasses; tell your hostel/college warden your route.",
    checklist: ["Charge phone + power bank", "ID & documents in a waterproof pouch", "Share live location with a friend"] },
  elderly:  { label: "👵 Elderly / Wheelchair", threshold: 10,
    advice: "Even shallow water hides open drains. Do not wade — move to the nearest safe point early, with help.",
    checklist: ["Medicines & torch within reach", "Ask a neighbour/volunteer to stay in contact", "Move to a safe point before water rises"] },
  parent:   { label: "👨‍👩‍👧 Parent & Child", threshold: 15,
    advice: "Children must never walk or play in floodwater — infection and hidden manholes are the biggest risks.",
    checklist: ["Pack baby food, water & dry clothes", "Keep school emergency number saved", "Never drive through flooded streets with children"] },
  delivery: { label: "🛵 Delivery Rider", threshold: 20,
    advice: "Your bike stalls at ~20 cm. Decline orders into red zones — this screen is your proof for the platform.",
    checklist: ["Check route risk before accepting an order", "Never cross a flooded underpass for a delivery", "Rain gear & phone pouch ready"] },
  ambulance:{ label: "🚑 Ambulance", threshold: 35,
    advice: "Priority routing to the hospital with the lowest maximum risk, even if slightly longer.",
    checklist: ["Confirm receiving hospital is reachable", "Avoid underpasses at HIGH risk or above", "Share ETA + route with control room"] },
  officer:  { label: "🏛️ Ward Officer", threshold: 999,
    advice: "Deploy pumps by the action queue: risk × who is exposed. Clear blocked drains before the next burst.",
    checklist: ["Pre-position pumps at top-3 queue zones", "Close critical underpasses early", "Publish Tamil/English updates every hour"] },
};

let segments = [], routePath = [], lang = "en", selectedId = null, persona = "student";
let currentUser = null;
let token = localStorage.getItem("safepaadhai_token") || null;

function toast(message, kind = "ok") {
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.textContent = message;
  $("toasts").appendChild(el);
  setTimeout(() => el.remove(), 4200);
}
function setBusy(btn, busy, label) {
  if (!btn) return;
  btn.disabled = busy;
  if (label) btn.dataset.label = btn.textContent, btn.textContent = label;
  else if (btn.dataset.label) btn.textContent = btn.dataset.label;
}
async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = "Bearer " + token;
  let res;
  try {
    res = await fetch(path, { ...options, headers });
  } catch (e) {
    throw new Error("Backend unreachable. Start it with: python3 run.py — or open OPEN-THIS-APP.html for the offline demo.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.error?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}
function scenarioQuery() {
  $("rainVal").textContent = $("rain").value + " mm/hr";
  $("tideVal").textContent = ($("tide").value / 10).toFixed(1) + " m";
  $("blockVal").textContent = $("block").value + "%";
  return new URLSearchParams({
    rainfall_mm_hr: $("rain").value,
    tide_m: ($("tide").value / 10).toFixed(1),
    blockage_delta: ($("block").value / 100).toFixed(2),
  }).toString();
}
function xy(seg) {
  return [50 + (seg.lng - 80.07) / (80.30 - 80.07) * 540,
          490 - (seg.lat - 12.84) / (13.11 - 12.84) * 450];
}
function drawMap() {
  const byId = Object.fromEntries(segments.map(s => [s.id, s]));
  let svg = "";
  for (let i = 0; i < segments.length; i++)
    for (let j = i + 1; j < segments.length; j++) {
      const [x1, y1] = xy(segments[i]), [x2, y2] = xy(segments[j]);
      if (Math.hypot(x1 - x2, y1 - y2) < 150)
        svg += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="#1b4468" stroke-width="2"/>`;
    }
  if (routePath.length > 1) {
    const pts = routePath.map(id => xy(byId[id]).join(",")).join(" ");
    svg += `<polyline points="${pts}" fill="none" stroke="#19c2c2" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`;
  }
  for (const seg of segments) {
    const [x, y] = xy(seg), r = 13 + seg.risk_score / 9;
    svg += `<g class="zone" data-id="${seg.id}" tabindex="0" role="button" aria-label="${seg.name} risk ${seg.risk_score}">
      <circle cx="${x}" cy="${y}" r="${r}" fill="${COLOUR[seg.risk_level]}" opacity="0.28"/>
      <circle cx="${x}" cy="${y}" r="8" fill="${COLOUR[seg.risk_level]}"
        stroke="${seg.id === selectedId ? "#fff" : "#06121f"}" stroke-width="2.5"/>
      <text x="${x + 13}" y="${y + 4}">${seg.name.split(" (")[0].split(" /")[0]} · ${Math.round(seg.risk_score)}${seg.sos_active ? " 🆘" : ""}</text></g>`;
  }
  $("map").innerHTML = svg;
  document.querySelectorAll(".zone").forEach(el => {
    el.addEventListener("click", () => showDetail(el.dataset.id));
    el.addEventListener("keydown", e => { if (e.key === "Enter") showDetail(el.dataset.id); });
  });
}
function showDetail(id) {
  selectedId = id;
  const s = segments.find(x => x.id === id);
  if (!s) return;
  drawMap(); renderAmISafe();
  const ml = s.ml?.available
    ? `<br>🧠 <b>ML model:</b> ${Math.round(s.ml.probability_impassable_60min * 100)}% chance this street becomes impassable in ~60 min (synthetic-trained, see model card)`
    : "";
  $("detail").innerHTML = `
    <span class="score" style="color:${COLOUR[s.risk_level]}">${s.risk_score}</span>
    <span class="pill ${s.risk_level}">${s.risk_level}</span>
    <b style="font-size:18px">&nbsp;${s.name}</b>${s.sos_active ? " 🆘 SOS active" : ""}<br>
    Water now <b>${s.water_depth_cm} cm</b> → in 60 min <b>${s.forecast["60_min_cm"]} cm</b>
    (rising ${s.net_rise_cm_per_hr} cm/hr) · drain blockage ${Math.round(s.effective_blockage * 100)}%<br>
    <b>Why:</b> ${s.top_factors.map(f => `${f.factor} (${f.contribution_pct}%)`).join(" · ")}${ml}<br>
    <b>Action:</b> ${s.recommended_action}<br>
    <span style="color:#9db8d2">Exposed: ~${s.population.toLocaleString("en-IN")} people · ${s.critical.join(", ")}</span>`;
}
function renderPersonas() {
  $("personas").innerHTML = Object.entries(PERSONAS).map(([id, p]) =>
    `<button data-persona="${id}" class="${id === persona ? "active" : ""}">${p.label}</button>`).join("");
  document.querySelectorAll("[data-persona]").forEach(b =>
    b.addEventListener("click", () => { persona = b.dataset.persona; renderPersonas(); renderAmISafe(); }));
}
function renderImpact() {
  const order = { LOW: 0, MODERATE: 1, HIGH: 2, CRITICAL: 3 };
  const exposed = segments.filter(s => order[s.risk_level] >= 2)
                          .reduce((a, s) => a + s.population, 0);
  const critical = segments.filter(s => s.risk_level === "CRITICAL").length;
  $("impact").innerHTML = `
    <div class="stat"><div class="num">${segments.length}</div><div class="lbl">street zones monitored</div></div>
    <div class="stat"><div class="num">${exposed.toLocaleString("en-IN")}</div><div class="lbl">people in high-risk zones (simulated)</div></div>
    <div class="stat"><div class="num">${critical}</div><div class="lbl">critical zones right now</div></div>
    <div class="stat"><div class="num">6</div><div class="lbl">personas protected, one engine</div></div>
    <div class="stat"><div class="num">2</div><div class="lbl">languages · SMS / IVR / app</div></div>`;
}
function renderAmISafe() {
  const s = segments.find(x => x.id === selectedId) || segments[0];
  if (!s) return;
  const p = PERSONAS[persona], depth = s.forecast["60_min_cm"];
  const verdict = persona === "officer" ? `${s.risk_level} — act on the queue below`
    : depth <= p.threshold * 0.6 ? "✅ SAFE for you right now"
    : depth <= p.threshold ? "⚠️ CAUTION — travel only if needed"
    : "⛔ DO NOT GO — unsafe for you";
  const colour = verdict.startsWith("✅") ? "#2ed573" : verdict.startsWith("⚠️") ? "#ffb020" : "#ff3b57";
  $("amISafe").innerHTML = `
    <div class="verdict" style="color:${colour}">${verdict}</div>
    <b>${p.label}</b> in <b>${s.name}</b>: water may reach <b>${depth} cm</b> in 60 min
    (your safe limit ≈ ${p.threshold === 999 ? "—" : p.threshold + " cm"}).<br>${p.advice}
    <ul class="checklist">${p.checklist.map(c => `<li>${c}</li>`).join("")}</ul>`;
}
async function refresh() {
  const q = scenarioQuery();
  try {
    const [segRes, queueRes, alertRes, reportRes] = await Promise.all([
      api(`/api/segments?${q}`), api(`/api/action-queue?${q}`),
      api(`/api/alerts?${q}&lang=${lang}`), api(`/api/reports`),
    ]);
    segments = segRes.segments;
    $("mapSkeleton")?.remove();
    $("apiStatus").textContent = "● Backend live · DB + ML connected";
    $("apiStatus").style.color = "#7dffb8";
    $("banner").classList.add("hidden");
    drawMap(); renderImpact();
    if (selectedId) showDetail(selectedId); else renderAmISafe();
    $("queue").innerHTML = queueRes.queue.slice(0, 5).map(item => `
      <li><b>${item.name}</b>${item.sos_active ? " 🆘" : ""} — priority ${item.priority_score}
        <span class="pill ${item.risk_level}">${item.risk_level}</span>
        <span class="why">${item.action}. Why: ${item.why}.</span></li>`).join("");
    $("alerts").innerHTML = alertRes.alerts.length
      ? alertRes.alerts.slice(0, 4).map(a =>
          `<div class="alert ${a.risk_level}">${a.message}</div>`).join("")
      : `<div class="alert">No alerts at this rainfall level.</div>`;
    renderReports(reportRes.reports);
  } catch (e) {
    $("apiStatus").textContent = "● Backend offline";
    $("apiStatus").style.color = "#ff8fa3";
    $("banner").textContent = "⚠️ " + e.message;
    $("banner").classList.remove("hidden");
    $("mapSkeleton") && ($("mapSkeleton").textContent = "Could not load live data — see banner above.");
  }
}
function renderReports(reports) {
  if (!reports.length) { $("reportsList").textContent = "No reports yet. Be the first to report a hazard."; return; }
  const canAct = currentUser && ["officer", "admin"].includes(currentUser.role);
  $("reportsList").innerHTML = reports.slice(0, 6).map(r => `
    <div class="report-row"><b>${r.hazard}</b> · ${r.zone_id} · <span class="pill ${r.status === "resolved" ? "LOW" : r.status === "acknowledged" ? "MODERATE" : "HIGH"}">${r.status}</span>
    ${r.ai_hazard ? `<span class="why">AI: ${r.ai_hazard} (${Math.round((r.ai_confidence || 0) * 100)}%)</span>` : ""}
    ${canAct && r.status !== "resolved" ? `<button class="small" data-ack="${r.id}">Acknowledge</button>
      <button class="small" data-resolve="${r.id}">Resolve</button>` : ""}</div>`).join("");
  document.querySelectorAll("[data-ack],[data-resolve]").forEach(btn =>
    btn.addEventListener("click", async () => {
      const id = btn.dataset.ack || btn.dataset.resolve;
      const status = btn.dataset.ack ? "acknowledged" : "resolved";
      setBusy(btn, true, "Saving…");
      try {
        await api(`/api/reports/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
        toast(`Report ${status}.`); refresh();
      } catch (e) { toast(e.message, "err"); setBusy(btn, false); }
    }));
}
function fillSelects() {
  const opts = segments.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
  $("from").innerHTML = opts; $("to").innerHTML = opts; $("reportSeg").innerHTML = opts;
  $("from").value = "semmancheri"; $("to").value = "anna-nagar"; $("reportSeg").value = "velachery";
}

// ---- route / safe point ----
$("routeForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  setBusy($("routeBtn"), true, "Finding…");
  try {
    const q = scenarioQuery();
    const { route } = await api(`/api/route?from=${$("from").value}&to=${$("to").value}&${q}`);
    routePath = route.path; drawMap(); showExactRoute(route.path);
    $("routeOut").innerHTML =
      `<b>${route.names.join(" → ")}</b><br>${route.distance_km} km · highest risk on route: <b>${route.max_risk_on_route}</b>` +
      (route.warning ? `<br>⚠️ ${route.warning}` : `<br>✅ Route avoids critical flooded segments.`);
  } catch (err) { $("routeOut").textContent = "⚠️ " + err.message; toast(err.message, "err"); }
  setBusy($("routeBtn"), false);
});
$("safePointBtn").addEventListener("click", async () => {
  setBusy($("safePointBtn"), true, "Searching…");
  try {
    const from = selectedId || "velachery";
    const q = scenarioQuery();
    const { safe_points } = await api("/api/safe-points");
    const byId = Object.fromEntries(segments.map(s => [s.id, s]));
    let best = null;
    for (const sp of safe_points) {
      if (sp.zone_id === from) continue;
      const { route } = await api(`/api/route?from=${from}&to=${sp.zone_id}&${q}`);
      const routeRisk = Math.max(...route.segments.slice(1).map(s => s.risk_score), 0);
      const score = routeRisk + route.distance_km * 1.5;
      if (!best || score < best.score) best = { ...sp, route, score, routeRisk };
    }
    routePath = best.route.path; drawMap(); showExactRoute(best.route.path);
    $("safePointOut").innerHTML =
      `🏫 <b>${best.name}</b> (${best.type}, ${best.capacity}) in ${byId[best.zone_id].name}<br>` +
      `Route: ${best.route.names.join(" → ")}<br>${best.route.distance_km} km · highest risk after leaving your zone: <b>${best.routeRisk}</b>` +
      (best.route.warning ? `<br>⚠️ ${best.route.warning}` : `<br>✅ Reachable without crossing critical zones.`);
  } catch (err) { $("safePointOut").textContent = "⚠️ " + err.message; }
  setBusy($("safePointBtn"), false);
});

// ---- SOS / report / classify / feedback ----
$("sosForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  setBusy($("sosBtn"), true, "Sending…");
  try {
    const res = await api("/api/sos", { method: "POST", body: JSON.stringify({
      zone_id: selectedId || "velachery", need: $("sosNeed").value, persona }) });
    $("sosOut").innerHTML = `<b>SOS saved (ID ${res.sos_id}) &amp; zone boosted in authority queue:</b><br>${res.message}
      <br><button id="copySos" class="small" style="margin-top:8px">📋 Copy SOS message</button>`;
    $("copySos").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(res.message); $("copySos").textContent = "✅ Copied"; }
      catch { $("copySos").textContent = "Copy failed — long-press the text above"; }
    });
    toast("SOS sent and saved."); refresh();
  } catch (err) { toast(err.message, "err"); $("sosOut").textContent = "⚠️ " + err.message; }
  setBusy($("sosBtn"), false);
});
$("classifyBtn").addEventListener("click", async () => {
  const text = $("reportText").value.trim();
  if (text.length < 3) { toast("Describe the hazard first, then let AI classify it.", "err"); return; }
  setBusy($("classifyBtn"), true, "Classifying…");
  try {
    const { classification } = await api("/api/classify",
      { method: "POST", body: JSON.stringify({ text }) });
    if (classification.hazard) {
      $("reportHazard").value = classification.hazard;
      $("reportOut").innerHTML =
        `🤖 AI classified this as <b>${classification.hazard}</b> (${Math.round(classification.confidence * 100)}% confidence). You can change it before submitting.`;
    } else $("reportOut").textContent = "🤖 AI could not classify that — please choose a hazard manually.";
  } catch (err) { toast(err.message, "err"); }
  setBusy($("classifyBtn"), false);
});
$("reportForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  setBusy($("reportBtn"), true, "Submitting…");
  try {
    const res = await api("/api/reports", { method: "POST", body: JSON.stringify({
      zone_id: $("reportSeg").value,
      hazard: $("reportHazard").value || undefined,
      description: $("reportText").value.trim() }) });
    $("reportOut").innerHTML =
      `✅ Report #${res.report_id} saved as <b>${res.hazard}</b>` +
      (res.ai_classification?.hazard
        ? ` · AI said ${res.ai_classification.hazard} (${Math.round(res.ai_classification.confidence * 100)}%)` : "") +
      `. Risk updated for everyone.`;
    selectedId = $("reportSeg").value;
    toast("Report saved."); refresh();
  } catch (err) { toast(err.message, "err"); $("reportOut").textContent = "⚠️ " + err.message; }
  setBusy($("reportBtn"), false);
});
$("feedbackForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/feedback", { method: "POST", body: JSON.stringify({
      rating: Number($("fbRating").value), name: $("fbName").value.trim(),
      message: $("fbMsg").value.trim() }) });
    $("feedbackOut").textContent = "✅ " + res.message;
    $("fbMsg").value = ""; toast("Feedback sent.");
  } catch (err) { toast(err.message, "err"); }
});

// ---- voice / language / accessibility ----
$("voiceBtn").addEventListener("click", async () => {
  try {
    const q = scenarioQuery();
    const { alerts } = await api(`/api/alerts?${q}&lang=${lang}`);
    const s = segments.find(x => x.id === selectedId);
    const alert = alerts.find(a => a.segment_id === selectedId) || alerts[0];
    const text = (alert?.message || `No active alert for ${s?.name || "your area"}.`)
      .replace(/[🔴🟠🟡🟢]/g, "");
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === "ta" ? "ta-IN" : "en-IN"; u.rate = 0.95;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  } catch (err) { toast(err.message, "err"); }
});
$("langBtn").addEventListener("click", () => { lang = lang === "en" ? "ta" : "en"; refresh(); });
$("largeBtn").addEventListener("click", () => document.body.classList.toggle("large"));
document.querySelectorAll("[data-scenario]").forEach(btn =>
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-scenario]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const s = SCENARIOS[btn.dataset.scenario];
    $("rain").value = s.rain; $("tide").value = s.tide; $("block").value = s.block;
    routePath = []; refresh();
  }));
["rain", "tide", "block"].forEach(id => $(id).addEventListener("input", refresh));

// ---- auth ----
let authMode = "login";
function renderAuth() {
  const loggedIn = !!currentUser;
  $("authBtn").classList.toggle("hidden", loggedIn);
  $("logoutBtn").classList.toggle("hidden", !loggedIn);
  $("userBadge").classList.toggle("hidden", !loggedIn);
  if (loggedIn) $("userBadge").textContent =
    `👤 ${currentUser.name} · ${currentUser.role}`;
}
$("authBtn").addEventListener("click", () => $("authModal").classList.remove("hidden"));
$("authClose").addEventListener("click", () => $("authModal").classList.add("hidden"));
$("authModal").addEventListener("click", e => {
  if (e.target === $("authModal")) $("authModal").classList.add("hidden");
});
$("authToggle").addEventListener("click", () => {
  authMode = authMode === "login" ? "register" : "login";
  $("authTitle").textContent = authMode === "login" ? "Log in" : "Create account";
  $("authSubmit").textContent = authMode === "login" ? "Log in" : "Create account";
  $("nameField").classList.toggle("hidden", authMode === "login");
  $("personaField").classList.toggle("hidden", authMode === "login");
  $("authToggle").textContent = authMode === "login" ? "Create an account" : "Log in instead";
  $("authError").textContent = "";
});
$("authForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("authError").textContent = "";
  setBusy($("authSubmit"), true, "Please wait…");
  try {
    const body = { email: $("authEmail").value.trim(), password: $("authPassword").value };
    if (authMode === "register") {
      body.name = $("authName").value.trim();
      body.persona = $("authPersona").value;
    }
    const res = await api(`/api/auth/${authMode}`, { method: "POST", body: JSON.stringify(body) });
    token = res.token; currentUser = res.user;
    localStorage.setItem("safepaadhai_token", token);
    if (PERSONAS[currentUser.persona]) { persona = currentUser.persona; renderPersonas(); }
    $("authModal").classList.add("hidden");
    renderAuth(); toast(`Welcome, ${currentUser.name}.`); refresh();
  } catch (err) { $("authError").textContent = err.message; }
  setBusy($("authSubmit"), false);
});
$("logoutBtn").addEventListener("click", async () => {
  try { await api("/api/auth/logout", { method: "POST", body: "{}" }); } catch {}
  token = null; currentUser = null;
  localStorage.removeItem("safepaadhai_token");
  renderAuth(); toast("Logged out."); refresh();
});

// ---- model card ----
async function loadModel() {
  try {
    const { model_card } = await api("/api/model");
    if (!model_card.available) { $("modelOut").textContent = "Model not trained yet — run: python3 ml/train_models.py"; return; }
    const m = model_card.holdout_metrics_synthetic;
    $("modelOut").innerHTML = `
      <b>Risk classifier:</b> ${model_card.risk_model_type} · features: ${model_card.features.join(", ")}<br>
      <b>Holdout (synthetic data, n=${m.holdout_size}):</b> accuracy ${m.accuracy} ·
      precision ${m.precision} · recall ${m.recall} · F1 ${m.f1}<br>
      <b>Top factors:</b> ${model_card.feature_importance.slice(0, 3).map(f => f.feature).join(" > ")}<br>
      <b>Hazard classifier:</b> ${model_card.hazard_classifier}<br>
      <span class="why">⚠️ ${model_card.warning} Trained on: ${model_card.trained_on}.</span>`;
  } catch (e) { $("modelOut").textContent = "⚠️ " + e.message; }
}

// ---- guided judge demo ----
let demoRunning = false;
$("demoBtn").addEventListener("click", async () => {
  if (demoRunning) return; demoRunning = true;
  const cap = $("demoCaption"); cap.style.display = "block";
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const say = t => { cap.innerHTML = "🎤 <b>Judge demo:</b> " + t; };
  try {
    say("Chennai gets city-level rain warnings — but nobody knows which street floods. Watch a Michaung-like burst hit south Chennai.");
    document.querySelector('[data-scenario="extreme"]').click(); await wait(2800);
    say("Velachery turns critical. Every score explains itself, and the ML model estimates the chance it becomes impassable.");
    showDetail("velachery"); await wait(3200);
    say("One flood, many journeys. Switch to Elderly / Wheelchair — the same street becomes DO NOT GO, with a personal checklist.");
    persona = "elderly"; renderPersonas(); renderAmISafe(); await wait(3400);
    say("One tap finds the nearest safe shelter and a route that avoids critical zones.");
    $("safePointBtn").click(); await wait(3400);
    say("A resident describes a hazard in plain words — AI classifies it, saves it to the database, and the street re-scores for everyone.");
    $("reportSeg").value = "velachery";
    $("reportText").value = "manhole cover missing open hole near bus stop";
    $("classifyBtn").click(); await wait(2200);
    $("reportBtn").click(); await wait(2800);
    say("Alerts reach basic phones in Tamil, by SMS and voice. Authorities see where pumps go first — risk × who is exposed.");
    if (lang === "en") $("langBtn").click();
    $("queueCard").scrollIntoView({ behavior: "smooth", block: "center" });
    await wait(3600);
    say("SafePaadhai AI: warnings don't save people. Decisions do. Thank you!");
    await wait(2800);
  } finally { cap.style.display = "none"; demoRunning = false; }
});

// ---- boot ----
(async function boot() {
  renderPersonas();
  if (token) {
    try {
      const { user } = await api("/api/auth/me");
      currentUser = user;
      if (PERSONAS[user.persona]) { persona = user.persona; renderPersonas(); }
    } catch { token = null; localStorage.removeItem("safepaadhai_token"); }
  }
  renderAuth();
  await refresh();
  if (segments.length) { fillSelects(); showDetail("velachery"); }
  loadModel();
})();

// ---- Exact road route, Google-Maps style ----
// SafePaadhai picks the safest zones; then the real road geometry and
// turn-by-turn steps through those safe waypoints come from OSRM/OpenStreetMap.
// If that service is unreachable, we still give a Google Maps link that
// follows the same safe waypoints.
let exactMap = null, exactLayer = null;
function gmapsUrl(pts){
  const o = pts[0], d = pts[pts.length-1];
  const wp = pts.slice(1,-1).map(p=>p.lat+","+p.lng).join("|");
  return "https://www.google.com/maps/dir/?api=1&origin="+o.lat+","+o.lng+
         "&destination="+d.lat+","+d.lng+(wp?"&waypoints="+encodeURIComponent(wp):"")+
         "&travelmode=driving";
}
function stepText(st){
  const m = st.maneuver||{}, road = st.name ? " on "+st.name : "";
  const mod = m.modifier ? m.modifier.replace(/-/g," ") : "";
  let verb = {depart:"Start",arrive:"Arrive at destination",turn:"Turn "+mod,
    "new name":"Continue"+road,continue:"Continue"+road,merge:"Merge "+mod,
    "on ramp":"Take the ramp "+mod,"off ramp":"Take the exit "+mod,
    fork:"Keep "+mod,"end of road":"At the end of the road, turn "+mod,
    roundabout:"At the roundabout, take exit "+(m.exit||""),"rotary":"At the roundabout, take exit "+(m.exit||"")}[m.type] || ("Continue"+road);
  if((m.type==="turn"||m.type==="end of road") && road) verb += road;
  const km = st.distance>=1000 ? (st.distance/1000).toFixed(1)+" km" : Math.round(st.distance)+" m";
  return verb + ' <span class="dist">· '+km+"</span>";
}
async function showExactRoute(pathIds){
  const box = document.getElementById("exactRoute");
  if(!box) return;
  const pts = pathIds.map(id=>byId[id]).filter(p=>p && p.lat && p.lng);
  if(pts.length<2){ box.innerHTML=""; return; }
  const g = gmapsUrl(pts);
  box.innerHTML = '<div class="exact-head"><b>🗺️ Exact road route</b>'+
    '<a class="gmaps-btn" target="_blank" rel="noopener" href="'+g+'">Open in Google Maps ↗</a></div>'+
    '<div id="exactMap"></div><div id="exactSteps" class="output">Loading exact roads…</div>';
  const coords = pts.map(p=>p.lng+","+p.lat).join(";");
  try{
    const r = await fetch("https://router.project-osrm.org/route/v1/driving/"+coords+
      "?overview=full&geometries=geojson&steps=true");
    if(!r.ok) throw new Error("routing service "+r.status);
    const data = await r.json();
    const route = data.routes && data.routes[0];
    if(!route) throw new Error("no road route");
    const line = route.geometry.coordinates.map(c=>[c[1],c[0]]);
    if(window.L){
      if(exactMap){ exactMap.remove(); exactMap=null; }
      exactMap = L.map("exactMap");
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        {attribution:"© OpenStreetMap contributors", maxZoom:19}).addTo(exactMap);
      exactLayer = L.polyline(line,{color:"#1a73e8",weight:6,opacity:.9}).addTo(exactMap);
      pts.forEach((p,i)=>{
        const label = i===0 ? "🟢 Start: "+p.name : i===pts.length-1 ? "🔴 Destination: "+p.name : "🛡️ Safe waypoint: "+p.name;
        L.circleMarker([p.lat,p.lng],{radius:i===0||i===pts.length-1?9:6,
          color:"#fff",weight:2,fillColor:i===0?"#22c55e":i===pts.length-1?"#ef4444":"#f59e0b",fillOpacity:1})
          .addTo(exactMap).bindPopup(label);
      });
      exactMap.fitBounds(exactLayer.getBounds(),{padding:[24,24]});
    }
    const steps = [];
    (route.legs||[]).forEach(leg=>(leg.steps||[]).forEach(st=>steps.push(st)));
    document.getElementById("exactSteps").innerHTML =
      "<b>"+(route.distance/1000).toFixed(1)+" km · about "+Math.round(route.duration/60)+
      " min by road</b> (exact roads through SafePaadhai's safe waypoints)"+
      '<ol class="steps">'+steps.map(st=>"<li>"+stepText(st)+"</li>").join("")+"</ol>";
  }catch(err){
    document.getElementById("exactSteps").innerHTML =
      "⚠️ Exact-road service unreachable right now. Use <b>Open in Google Maps</b> above — "+
      "it follows the same safe waypoints: <b>"+pts.map(p=>p.name).join(" → ")+"</b>.";
  }
}
