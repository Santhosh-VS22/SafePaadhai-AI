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
    const err = new Error("Backend unreachable. Start it with: python3 run.py — or open OPEN-THIS-APP.html for the offline demo.");
    err.offline = true;  // caller may queue the submission on-device
    throw err;
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.error?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}
function scenarioQuery(includeWhatIf = true) {
  $("rainVal").textContent = $("rain").value + " mm/hr";
  $("tideVal").textContent = ($("tide").value / 10).toFixed(1) + " m";
  $("blockVal").textContent = $("block").value + "%";
  return new URLSearchParams({
    rainfall_mm_hr: +$("rain").value + (includeWhatIf ? whatIfRain : 0),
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
    el.addEventListener("click", () => selectLocation(el.dataset.id, { fromGraph: true }));
    el.addEventListener("keydown", e => { if (e.key === "Enter") selectLocation(el.dataset.id, { fromGraph: true }); });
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
  renderLeaveNow();
}

// ---- Leave-Now countdown + What-if rain simulator ----
// Countdown = minutes until forecast water depth crosses YOUR persona
// limit, from the current trend (forecast60 - current depth). It is an
// estimate from simulated/demo sensors, never a guarantee. The what-if
// slider adds extra rain on top of the scenario and recomputes the
// whole dashboard; base data is never mutated and reset restores it.
let whatIfRain = 0, leaveNowSeq = 0, leaveNowTimer = null, whatIfTimer = null;
const LEAVE_COLOUR = { DO_NOT_GO: "#ff3b57", LEAVE_NOW: "#ff3b57",
  LEAVE_BEFORE: "#ffb020", SAFE_WINDOW: "#2ed573", ACT_ON_QUEUE: "#ff7a1a" };
function leaveClock(minutes) {
  return new Date(Date.now() + minutes * 60000)
    .toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}
function computeLeaveNow(s) {
  const p = PERSONAS[persona], cur = s.water_depth_cm;
  const f60 = s.forecast["60_min_cm"], rise = Math.round((f60 - cur) * 100) / 100;
  const out = { zone: s.name, cur, f60, rise, limit: p.threshold };
  if (persona === "officer") {
    const mins = cur >= 45 ? 0 : rise > 0 ? Math.round((45 - cur) / rise * 60) : null;
    return { ...out, state: "ACT_ON_QUEUE",
      headline: `ACT ON THE QUEUE — priority ${s.priority_score}`,
      detail: `${s.name} is ${s.risk_level} risk (${s.risk_score}). ${s.recommended_action}.` +
        (mins !== null ? ` Street may become impassable (~45 cm) in ~${mins} min.` : "") };
  }
  if (cur >= p.threshold)
    return { ...out, state: "DO_NOT_GO", minutes: 0,
      headline: "⛔ DO NOT GO — already above your limit",
      detail: `Water is already ~${cur} cm in ${s.name}; your safe limit is ~${p.threshold} cm. Move to a safe point with help, or wait for the official all-clear.` };
  const mins = rise > 0 ? (p.threshold - cur) / rise * 60 : null;
  if (mins === null || mins > 180)
    return { ...out, state: "SAFE_WINDOW", minutes: mins === null ? null : Math.round(mins),
      headline: "✅ Safe window open",
      detail: `At the current trend, ${s.name} is not expected to cross your ~${p.threshold} cm limit in the next 3 hours. Re-check before travelling.` };
  if (mins <= 30)
    return { ...out, state: "LEAVE_NOW", minutes: Math.round(mins),
      headline: `🚨 LEAVE NOW — ~${Math.round(mins)} min left`,
      detail: `Water in ${s.name} is estimated to cross your ~${p.threshold} cm limit by ${leaveClock(mins)}. Leave now or move to the nearest safe point.` };
  return { ...out, state: "LEAVE_BEFORE", minutes: Math.round(mins),
    headline: `⏱️ Leave within ~${Math.round(mins)} min`,
    detail: `Water in ${s.name} is estimated to cross your ~${p.threshold} cm limit by ${leaveClock(mins)}. Plan to leave well before then.` };
}
function paintLeaveNow(ln, source) {
  const box = $("leaveNowOut"); if (!box) return;
  box.innerHTML = `
    <div class="leave-headline" style="color:${LEAVE_COLOUR[ln.state]}">${ln.headline}</div>
    <b>${PERSONAS[persona].label}</b> in <b>${ln.zone}</b> · water now <b>${ln.cur} cm</b>
    → in 60 min <b>${ln.f60} cm</b> (${ln.rise >= 0 ? "rising" : "falling"} ${Math.abs(ln.rise)} cm/hr)
    ${ln.limit === 999 ? "" : `· your limit ≈ <b>${ln.limit} cm</b>`}<br>${ln.detail}
    <div class="leave-note">${whatIfRain > 0 ? "🧪 SIMULATION with +" + whatIfRain + " mm extra rain — not live data. " : ""}
    Estimate from the simulated/demo sensor trend — not a guarantee. Supports, never replaces,
    official IMD / municipal warnings. <span>(${source})</span></div>`;
}
function renderLeaveNow() {
  const s = segments.find(x => x.id === selectedId) || segments[0];
  const banner = $("whatIfBanner");
  if (banner) banner.classList.toggle("hidden", whatIfRain <= 0);
  const val = $("whatIfVal"); if (val) val.textContent = "+" + whatIfRain + " mm";
  if (!s) return;
  paintLeaveNow(computeLeaveNow(s), "local estimate");
  // Confirm with the backend countdown API; keep the local estimate as
  // fallback if the backend is unreachable.
  const seq = ++leaveNowSeq, zoneId = s.id, who = persona, extra = whatIfRain;
  clearTimeout(leaveNowTimer);
  leaveNowTimer = setTimeout(async () => {
    try {
      const q = scenarioQuery(false);
      const { leave_now } = await api(
        `/api/leave-now?zone=${zoneId}&persona=${who}&extra_rain_mm=${extra}&${q}`);
      if (seq !== leaveNowSeq) return;
      paintLeaveNow({ state: leave_now.state,
        headline: (leave_now.state === "DO_NOT_GO" ? "⛔ " :
                   leave_now.state === "LEAVE_NOW" ? "🚨 " :
                   leave_now.state === "SAFE_WINDOW" ? "✅ " : "⏱️ ") +
          leave_now.headline +
          (leave_now.leave_before
            ? ` — by ${new Date(leave_now.leave_before)
                .toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`
            : ""),
        detail: leave_now.detail, zone: leave_now.zone_name,
        cur: leave_now.current_depth_cm, f60: leave_now.forecast_60_min_cm,
        rise: leave_now.rise_cm_per_hr,
        limit: leave_now.safe_limit_cm ?? 999 },
        "backend /api/leave-now");
    } catch (e) { /* local estimate already shown */ }
  }, 300);
}
function setWhatIf(mm) {
  whatIfRain = mm;
  const slider = $("whatIfRain"); if (slider) slider.value = mm;
  renderLeaveNow();
  clearTimeout(whatIfTimer);
  whatIfTimer = setTimeout(refresh, 200);
}
$("whatIfRain")?.addEventListener("input", e => setWhatIf(+e.target.value));
$("whatIfReset")?.addEventListener("click", () => setWhatIf(0));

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
    drawMap(); renderImpact(); updateGeoData();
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
    if (window.SafeOffline) SafeOffline.saveState();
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
    loadRouteCompare($("from").value, $("to").value);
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
  const sosPayload = { zone_id: selectedId || "velachery", need: $("sosNeed").value, persona };
  if (!navigator.onLine && window.SafeOffline) {
    SafeOffline.enqueue("sos", sosPayload);
    $("sosOut").innerHTML = "📥 <b>You are offline — SOS queued on this device.</b> It will sync automatically when the connection returns. It has <b>not</b> been sent yet — if this is life-threatening, call emergency services directly.";
    toast("SOS queued — will sync when online."); setBusy($("sosBtn"), false); return;
  }
  try {
    const res = await api("/api/sos", { method: "POST", body: JSON.stringify(sosPayload) });
    $("sosOut").innerHTML = `<b>SOS saved (ID ${res.sos_id}) &amp; zone boosted in authority queue:</b><br>${res.message}
      <br><button id="copySos" class="small" style="margin-top:8px">📋 Copy SOS message</button>`;
    $("copySos").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(res.message); $("copySos").textContent = "✅ Copied"; }
      catch { $("copySos").textContent = "Copy failed — long-press the text above"; }
    });
    toast("SOS sent and saved."); refresh();
  } catch (err) {
    if (err.offline && window.SafeOffline) {
      SafeOffline.enqueue("sos", sosPayload);
      $("sosOut").innerHTML = "📥 <b>Backend unreachable — SOS queued on this device.</b> It will sync automatically when the connection returns. It has <b>not</b> been sent yet.";
      toast("SOS queued — will sync when online.");
    } else { toast(err.message, "err"); $("sosOut").textContent = "⚠️ " + err.message; }
  }
  setBusy($("sosBtn"), false);
});
$("classifyBtn").addEventListener("click", async () => {
  const text = $("reportText").value.trim();
  if (text.length < 3) { toast("Describe the hazard first, then let AI classify it.", "err"); return; }
  setBusy($("classifyBtn"), true, "Classifying…");
  try {
    const { classification } = await api("/api/classify",
      { method: "POST", body: JSON.stringify({ text }) });
    if (classification.hazard && classification.low_confidence) {
      // Do not auto-select a guess: the user must confirm manually.
      $("reportHazard").value = "";
      $("reportOut").innerHTML =
        `⚠️ AI is not sure (best guess <b>${classification.hazard}</b>, only ${Math.round(classification.confidence * 100)}% confidence). Please choose the hazard manually above to confirm before submitting.`;
    } else if (classification.hazard) {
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
  const reportPayload = {
    zone_id: $("reportSeg").value,
    hazard: $("reportHazard").value || undefined,
    description: $("reportText").value.trim() };
  if (!navigator.onLine && window.SafeOffline) {
    SafeOffline.enqueue("report", reportPayload);
    $("reportOut").innerHTML = "📥 <b>You are offline — report queued on this device.</b> It will sync automatically when the connection returns.";
    toast("Report queued — will sync when online."); setBusy($("reportBtn"), false); return;
  }
  try {
    const res = await api("/api/reports", { method: "POST", body: JSON.stringify(reportPayload) });
    $("reportOut").innerHTML =
      `✅ Report #${res.report_id} saved as <b>${res.hazard}</b>` +
      (res.ai_classification?.hazard
        ? ` · AI said ${res.ai_classification.hazard} (${Math.round(res.ai_classification.confidence * 100)}%)` : "") +
      `. Risk updated for everyone.`;
    selectedId = $("reportSeg").value;
    toast("Report saved."); refresh();
  } catch (err) {
    if (err.offline && window.SafeOffline) {
      SafeOffline.enqueue("report", reportPayload);
      $("reportOut").innerHTML = "📥 <b>Backend unreachable — report queued on this device.</b> It will sync automatically when the connection returns.";
      toast("Report queued — will sync when online.");
    } else { toast(err.message, "err"); $("reportOut").textContent = "⚠️ " + err.message; }
  }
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
    say("Leave Now or Wait? For a student the window is still open — now drag the What-if slider: 60 mm extra rain and the countdown appears. Simulation, clearly labelled.");
    persona = "student"; renderPersonas(); renderAmISafe();
    $("leaveNowCard")?.scrollIntoView({ behavior: "smooth", block: "center" });
    setWhatIf(60); await wait(3800);
    setWhatIf(0); await wait(900);
    say("Ask in Tamil, get a decision in Tamil. Typed example here so the demo never depends on mic permission or hall noise.");
    if (window.askVoiceExample) await askVoiceExample("வேளச்சேரி பாதுகாப்பா?", "ta");
    await wait(3400);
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


// ===== Geographical Risk Intelligence (MapLibre GL + OpenStreetMap) =====
// Graph node -> real map: clicking a network-graph zone flies the
// geographical map to that zone's actual latitude/longitude, highlights
// it, and shows risk detail, nearby hotspots, history and precautions.
// Full-stack build reads /api/locations, /api/nearby, /api/history and
// /api/routes/compare with a segment-data fallback; the standalone
// one-click build computes the same views from its inline demo data.
// Demo/simulated data is labelled as such; routes are never "guaranteed safe".
const GEO_STANDALONE = typeof SEGMENTS !== "undefined";
const GEO_CATEGORIES = ["CRITICAL", "HIGH", "MODERATE", "LOW"];
let geoMap = null, geoReady = false, geoSelectedId = null, geoCluster = true;
let geoTheme = "dark", geoPulseTimer = null, geoUserMarker = null;
const geoFilters = new Set(GEO_CATEGORIES);

function geoEsc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function geoDepth60(s) {
  return s.forecast60 ?? s.forecast?.["60_min_cm"] ?? s.forecast_depth_cm?.["60_min_cm"] ?? "–";
}
function geoSeg(id) { return segments.find(s => s.id === id); }
function geoFeature(s) {
  return { type: "Feature",
    geometry: { type: "Point", coordinates: [s.lng, s.lat] },
    properties: { id: s.id, name: s.name, risk_score: s.risk_score,
      risk_level: s.risk_level, risk_category: s.risk_level,
      colour: COLOUR[s.risk_level] } };
}
function geoGeoJSON() {
  return { type: "FeatureCollection",
           features: segments.filter(s => geoFilters.has(s.risk_level)).map(geoFeature) };
}
function geoHaversine(aLat, aLng, bLat, bLng) {
  const R = 6371.0088, p = Math.PI / 180;
  const dLat = (bLat - aLat) * p, dLng = (bLng - aLng) * p;
  const h = Math.sin(dLat / 2) ** 2 +
    Math.cos(aLat * p) * Math.cos(bLat * p) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
function geoNearbyLocal(seg, radiusKm = 8) {
  return segments.filter(s => s.id !== seg.id)
    .map(s => ({ ...s, distance_km: Math.round(
      geoHaversine(seg.lat, seg.lng, s.lat, s.lng) * 100) / 100 }))
    .filter(s => s.distance_km <= radiusKm)
    .sort((a, b) => a.distance_km - b.distance_km);
}
function geoPrecautions(s) {
  const base = {
    CRITICAL: ["Avoid this area and all underpasses; never walk or drive through floodwater.",
      "Move vehicles and valuables to higher ground now.",
      "Elderly, children and wheelchair users: move to a safe point early, with help."],
    HIGH: ["Avoid low-lying streets and underpasses; use the recommended lower-risk route.",
      "Keep phone charged; share live location with family.",
      "Watch for open manholes hidden under water."],
    MODERATE: ["Travel carefully; expect waterlogging on low stretches.",
      "Avoid shortcuts through underpasses and marsh-edge roads."],
    LOW: ["Routine caution — rain can change conditions quickly; re-check before travelling."],
  }[s.risk_level] || [];
  if ((s.hazards || []).includes("open manhole"))
    base.push("Open manhole reported here — keep away from drain edges.");
  if ((s.hazards || []).includes("underpass flooding"))
    base.push("Underpass flooding reported — never enter a flooded underpass.");
  return base;
}
function geoDemoHistory(s) {
  // Deterministic DEMO trend ending at the current score (not measured).
  let seed = 0; for (const ch of s.id) seed = (seed * 31 + ch.charCodeAt(0)) % 9973;
  const pts = [], now = Date.now();
  for (let i = 24; i >= 0; i--) {
    const frac = 1 - i / 24;
    const wave = Math.sin((seed + (24 - i) * 37) * Math.PI / 180) * 6;
    const score = i === 0 ? s.risk_score
      : Math.max(2, Math.min(99, s.risk_score * (0.35 + 0.65 * frac) + wave));
    pts.push({ timestamp: new Date(now - i * 3600e3).toISOString(),
               risk_score: Math.round(score * 10) / 10 });
  }
  return { source: "demo", is_demo: true, points: pts,
           note: "Deterministic demo trend — not measured history." };
}
function geoSparkline(points) {
  if (!points?.length) return "<span class='why'>No history available.</span>";
  const w = 260, h = 56, max = 100;
  const xy = points.map((p, i) =>
    `${(i / Math.max(1, points.length - 1) * w).toFixed(1)},${(h - p.risk_score / max * (h - 6) - 3).toFixed(1)}`);
  const last = points[points.length - 1];
  return `<svg class="geo-spark" viewBox="0 0 ${w} ${h}" role="img"
      aria-label="Risk trend, latest ${last.risk_score}">
    <polyline points="${xy.join(" ")}" fill="none" stroke="#19c2c2" stroke-width="2.5"/>
    <circle cx="${xy[xy.length - 1].split(",")[0]}" cy="${xy[xy.length - 1].split(",")[1]}" r="3.5" fill="#ff3b57"/></svg>
    <div class="why">${points.length} points · latest ${last.risk_score} · ${geoEsc(last.timestamp || "")}</div>`;
}

const GEO_BASEMAPS = {
  streets: { label: "Streets (OpenStreetMap)",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors" },
  dark: { label: "Dark (OSM)", paint: { "raster-brightness-min": 0.55, "raster-brightness-max": 0.05, "raster-saturation": -0.4, "raster-contrast": 0.1 },
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors" },
  light: { label: "Light (OSM)",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            "https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenStreetMap contributors" },
  satellite: { label: "Satellite (Esri)",
    tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
    attribution: "Esri, Maxar, Earthstar Geographics" },
};
function geoStyle(basemap) {
  const b = GEO_BASEMAPS[basemap] || GEO_BASEMAPS.dark;
  return { version: 8,
    sources: { basemap: { type: "raster", tiles: b.tiles, tileSize: 256,
                          attribution: b.attribution } },
    layers: [{ id: "basemap", type: "raster", source: "basemap", paint: b.paint || {} }] };
}

function geoSetStatus(msg, isError) {
  const el = $("geoStatus");
  if (el) { el.textContent = msg; el.classList.toggle("geo-error", !!isError); }
}
function geoAddZoneLayers() {
  if (!geoMap) return;
  for (const id of ["geo-clusters", "geo-cluster-count", "geo-points",
                    "geo-heat", "geo-circles", "geo-selected", "geo-selected-dot"])
    if (geoMap.getLayer(id)) geoMap.removeLayer(id);
  for (const id of ["geo-zones", "geo-selected-src"])
    if (geoMap.getSource(id)) geoMap.removeSource(id);

  geoMap.addSource("geo-zones", { type: "geojson", data: geoGeoJSON(),
    cluster: geoCluster, clusterMaxZoom: 13, clusterRadius: 45 });
  geoMap.addLayer({ id: "geo-heat", type: "heatmap", source: "geo-zones",
    layout: { visibility: $("geoHeatToggle")?.checked ? "visible" : "none" },
    paint: { "heatmap-weight": ["interpolate", ["linear"], ["get", "risk_score"], 0, 0, 100, 1],
      "heatmap-intensity": 1.1, "heatmap-radius": 42, "heatmap-opacity": 0.75,
      "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"],
        0, "rgba(46,213,115,0)", 0.35, "#ffb020", 0.65, "#ff7a1a", 1, "#ff3b57"] } });
  geoMap.addLayer({ id: "geo-circles", type: "circle", source: "geo-zones",
    filter: ["!", ["has", "point_count"]],
    layout: { visibility: $("geoCirclesToggle")?.checked ? "visible" : "none" },
    paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 26, 14, 90],
      "circle-color": ["get", "colour"], "circle-opacity": 0.16,
      "circle-stroke-color": ["get", "colour"], "circle-stroke-width": 1.5,
      "circle-stroke-opacity": 0.55 } });
  geoMap.addLayer({ id: "geo-clusters", type: "circle", source: "geo-zones",
    filter: ["has", "point_count"],
    paint: { "circle-color": "#123453", "circle-stroke-color": "#19c2c2",
      "circle-stroke-width": 2,
      "circle-radius": ["step", ["get", "point_count"], 17, 5, 22, 10, 27] } });
  geoMap.addLayer({ id: "geo-cluster-count", type: "symbol", source: "geo-zones",
    filter: ["has", "point_count"],
    layout: { "text-field": "{point_count_abbreviated}", "text-size": 13 },
    paint: { "text-color": "#eaf4ff" } });
  geoMap.addLayer({ id: "geo-points", type: "circle", source: "geo-zones",
    filter: ["!", ["has", "point_count"]],
    paint: { "circle-radius": ["interpolate", ["linear"], ["get", "risk_score"], 0, 8, 100, 15],
      "circle-color": ["get", "colour"], "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 2 } });

  const sel = geoSelectedId ? geoSeg(geoSelectedId) : null;
  geoMap.addSource("geo-selected-src", { type: "geojson",
    data: { type: "FeatureCollection", features: sel ? [geoFeature(sel)] : [] } });
  geoMap.addLayer({ id: "geo-selected", type: "circle", source: "geo-selected-src",
    paint: { "circle-radius": 22, "circle-color": "rgba(25,194,194,0.18)",
      "circle-stroke-color": "#19c2c2", "circle-stroke-width": 3 } });
  geoMap.addLayer({ id: "geo-selected-dot", type: "circle", source: "geo-selected-src",
    paint: { "circle-radius": 7, "circle-color": "#ffffff",
      "circle-stroke-color": "#19c2c2", "circle-stroke-width": 3 } });
  geoStartPulse();
}
function geoStartPulse() {
  clearInterval(geoPulseTimer);
  let r = 16, growing = true;
  geoPulseTimer = setInterval(() => {
    if (!geoMap || !geoReady || !geoMap.getLayer("geo-selected")) return;
    r += growing ? 1.2 : -1.2;
    if (r > 30) growing = false; if (r < 16) growing = true;
    try { geoMap.setPaintProperty("geo-selected", "circle-radius", r); } catch (e) {}
  }, 90);
}
function updateGeoData() {
  if (!geoMap || !geoReady) return;
  const src = geoMap.getSource("geo-zones");
  if (src) src.setData(geoGeoJSON());
  const sel = geoSelectedId ? geoSeg(geoSelectedId) : null;
  const ssrc = geoMap.getSource("geo-selected-src");
  if (ssrc) ssrc.setData({ type: "FeatureCollection",
                           features: sel ? [geoFeature(sel)] : [] });
  if (geoSelectedId) renderGeoInfo(geoSelectedId, { keepMap: true });
}

async function geoFetchDetail(seg) {
  if (GEO_STANDALONE) return null;
  try {
    const q = scenarioQuery();
    const [detail, nearby, history] = await Promise.all([
      api(`/api/locations/${seg.id}?${q}`),
      api(`/api/nearby?lat=${seg.lat}&lng=${seg.lng}&radius_km=8&${q}`),
      api(`/api/history?zone=${seg.id}&${q}`),
    ]);
    return { detail: detail.location,
             nearby: (nearby.nearby || []).filter(n => n.id !== seg.id),
             history };
  } catch (e) {
    geoSetStatus("Geo APIs unreachable — showing segment data fallback. " + e.message, true);
    return null;
  }
}

async function renderGeoInfo(id, opts = {}) {
  const seg = geoSeg(id);
  const panel = $("geoInfo");
  if (!seg || !panel) return;
  geoSelectedId = id;
  panel.innerHTML = `<div class="skeleton">Loading ${geoEsc(seg.name)} risk intelligence…</div>`;
  const remote = await geoFetchDetail(seg);
  if (geoSelectedId !== id) return;               // user clicked elsewhere
  const d = remote?.detail || {};
  const nearby = remote?.nearby?.length ? remote.nearby : geoNearbyLocal(seg);
  const history = remote?.history || geoDemoHistory(seg);
  const reports = d.recent_reports || (GEO_STANDALONE
    ? (citizenHazards[seg.id] || []).map(h => ({ hazard: h, status: "open (this device)" }))
    : []);
  const precautions = d.precautions || geoPrecautions(seg);
  const factors = d.risk_factors || seg.top_factors || [];
  panel.innerHTML = `
    <div class="geo-info-head">
      <span class="score" style="color:${COLOUR[seg.risk_level]}">${seg.risk_score}</span>
      <span class="pill ${seg.risk_level}">${seg.risk_level} RISK</span>
      <b>${geoEsc(seg.name)}</b>
    </div>
    <div class="why">📍 ${seg.lat.toFixed(4)}, ${seg.lng.toFixed(4)} ·
      water now <b>${seg.water_depth_cm} cm</b> → 60 min <b>${geoDepth60(seg)} cm</b><br>
      Source: ${geoEsc(d.data_source || "demo (simulated sensors, approximate zone centroids)")} ·
      updated ${geoEsc(d.last_updated || new Date().toISOString())}</div>
    <h3>Why this risk?</h3>
    <ul class="checklist">${factors.map(f =>
      `<li>${geoEsc(f.factor)} (${f.contribution_pct}%)</li>`).join("") || "<li>—</li>"}</ul>
    <h3>Recommended precautions</h3>
    <ul class="checklist">${precautions.map(p => `<li>${geoEsc(p)}</li>`).join("")}</ul>
    <h3>Recent reports</h3>
    ${reports.length ? reports.slice(0, 5).map(r =>
      `<div class="report-row"><b>${geoEsc(r.hazard)}</b> · ${geoEsc(r.status || "open")}
       ${r.description ? `<span class="why">${geoEsc(r.description)}</span>` : ""}
       ${r.created_at ? `<span class="why">${geoEsc(r.created_at)}</span>` : ""}</div>`).join("")
      : `<div class="why">No recent reports for this zone.</div>`}
    <h3>Historical risk trend ${history.is_demo ? "(demo)" : ""}</h3>
    ${geoSparkline(history.points)}
    <div class="why">${geoEsc(history.note || ("Source: " + (history.source || "database")))}</div>
    <h3>Nearby locations &amp; risk</h3>
    <div class="geo-nearby">${nearby.slice(0, 6).map(n => `
      <button class="geo-nearby-btn" data-geo-near="${n.id}">
        <i class="dot" style="background:${COLOUR[n.risk_level]}"></i>
        ${geoEsc(n.name.split(" (")[0].split(" /")[0])} · <b>${Math.round(n.risk_score)}</b>
        <span class="why">${n.distance_km} km</span></button>`).join("")
      || "<span class='why'>No zones within 8 km.</span>"}</div>
    <div class="row" style="margin-top:10px">
      <button id="geoRouteTo" class="primary">🧭 Route here (lowest risk)</button>
      <a class="gmaps-btn" target="_blank" rel="noopener"
         href="https://www.google.com/maps/search/?api=1&query=${seg.lat},${seg.lng}">Open in Google Maps ↗</a>
    </div>`;
  panel.querySelectorAll("[data-geo-near]").forEach(b =>
    b.addEventListener("click", () => selectLocation(b.dataset.geoNear, { fromGraph: true })));
  $("geoRouteTo")?.addEventListener("click", () => {
    const from = $("from")?.value || "semmancheri";
    if ($("to")) $("to").value = id;
    if (GEO_STANDALONE) $("routeBtn")?.click();
    else $("routeForm")?.requestSubmit();
    $("routeCard")?.scrollIntoView({ behavior: "smooth", block: "center" });
    if (from === id) geoSetStatus("Start and destination are the same zone — pick a different start.", true);
  });
  updateGeoDataSelectionOnly();
}
function updateGeoDataSelectionOnly() {
  if (!geoMap || !geoReady) return;
  const sel = geoSelectedId ? geoSeg(geoSelectedId) : null;
  geoMap.getSource("geo-selected-src")?.setData(
    { type: "FeatureCollection", features: sel ? [geoFeature(sel)] : [] });
}

// Graph node / marker / search all funnel through here.
function selectLocation(id, opts = {}) {
  const seg = geoSeg(id);
  if (!seg) return;
  geoSelectedId = id;
  showDetail(id);
  if (opts.scroll !== false)
    $("geoCard")?.scrollIntoView({ behavior: "smooth", block: "start" });
  const fly = () => {
    if (!geoMap) return;
    geoMap.flyTo({ center: [seg.lng, seg.lat], zoom: Math.max(geoMap.getZoom(), 13.5),
                   speed: 1.1, curve: 1.4, essential: true });
  };
  if (geoReady) fly();
  else initGeoMap().then(fly);
  renderGeoInfo(id);
}

function geoFallbackList(reason) {
  const wrap = $("geoMapWrap");
  if (!wrap) return;
  geoSetStatus("Interactive map unavailable (" + reason + "). " +
    "Location list below still works — tap a place for full risk detail.", true);
  $("geoMap").innerHTML = `<div class="geo-fallback">${segments.map(s => `
    <button class="geo-nearby-btn" data-geo-fallback="${s.id}">
      <i class="dot" style="background:${COLOUR[s.risk_level]}"></i>
      ${geoEsc(s.name)} · <b>${Math.round(s.risk_score)}</b> ${s.risk_level}
      <span class="why">${s.lat.toFixed(3)}, ${s.lng.toFixed(3)}</span></button>`).join("")}</div>`;
  document.querySelectorAll("[data-geo-fallback]").forEach(b =>
    b.addEventListener("click", () => selectLocation(b.dataset.geoFallback, { scroll: false })));
}

let geoInitPromise = null;
function initGeoMap() {
  if (geoInitPromise) return geoInitPromise;
  geoInitPromise = new Promise(resolve => {
    const el = $("geoMap");
    if (!el) return resolve(false);
    if (!window.maplibregl) { geoFallbackList("MapLibre library did not load — check internet"); return resolve(false); }
    if (!navigator.onLine) { geoFallbackList("you are offline — map tiles unavailable, last-saved risk data below"); return resolve(false); }
    geoSetStatus("Loading interactive geographical map…");
    try {
      geoMap = new maplibregl.Map({
        container: "geoMap",
        style: geoStyle(geoTheme === "dark" ? "dark" : "light"),
        center: [80.21, 12.99], zoom: 10.6, attributionControl: true,
      });
    } catch (e) { geoFallbackList(e.message); return resolve(false); }
    geoMap.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
    geoMap.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    geoMap.addControl(new maplibregl.FullscreenControl(), "top-right");
    geoMap.on("load", () => {
      geoReady = true;
      geoAddZoneLayers();
      geoSetStatus(GEO_STANDALONE
        ? "Demo data (simulated sensors) on a real OpenStreetMap base. Tap a graph node or marker."
        : "Risk data from SafePaadhai APIs (demo sensors labelled) on a real OpenStreetMap base.");
      if (geoSelectedId) { updateGeoDataSelectionOnly(); }
      resolve(true);
    });
    geoMap.on("error", e => {
      if (!geoReady) { geoFallbackList(e?.error?.message || "tile/style error"); resolve(false); }
    });
    geoMap.on("click", "geo-points", e => {
      const id = e.features?.[0]?.properties?.id;
      if (id) selectLocation(id, { scroll: false });
    });
    geoMap.on("click", "geo-clusters", e => {
      const f = geoMap.queryRenderedFeatures(e.point, { layers: ["geo-clusters"] })[0];
      const clusterId = f?.properties?.cluster_id;
      if (clusterId == null) return;
      geoMap.getSource("geo-zones").getClusterExpansionZoom(clusterId, (err, zoom) => {
        if (!err) geoMap.easeTo({ center: f.geometry.coordinates, zoom });
      });
    });
    geoMap.on("mouseenter", "geo-points", () => geoMap.getCanvas().style.cursor = "pointer");
    geoMap.on("mouseleave", "geo-points", () => geoMap.getCanvas().style.cursor = "");
  });
  return geoInitPromise;
}

function geoSetBasemap(name) {
  if (!geoMap) return;
  const center = geoMap.getCenter(), zoom = geoMap.getZoom();
  geoReady = false;
  geoMap.setStyle(geoStyle(name));
  geoMap.once("style.load", () => {
    geoReady = true;
    geoAddZoneLayers();
    geoMap.jumpTo({ center, zoom });
    if (geoRouteLines) geoDrawRouteLines(geoRouteLines.rec, geoRouteLines.alt, false);
  });
}

// ---- route comparison (safest vs shortest + OSRM road alternatives) ----
let geoRouteLines = null;
function geoLocalCompare(from, to) {
  const safest = safestRoute(from, to);
  const shortest = typeof shortestRoute === "function" ? shortestRoute(from, to) : null;
  if (!safest || !shortest) return null;
  const summarise = (r, label) => {
    const scores = r.path.map(id => geoSeg(id).risk_score);
    return { label, path: r.path, names: r.names || r.path.map(id => geoSeg(id).name),
      distance_km: r.distance_km, estimated_minutes: Math.round(r.distance_km / 28 * 60),
      max_risk: Math.max(...scores),
      avg_risk: Math.round(scores.reduce((a, b) => a + b, 0) / scores.length * 10) / 10,
      high_risk_zones: r.path.filter(id => ["HIGH", "CRITICAL"].includes(geoSeg(id).risk_level))
        .map(id => ({ id, name: geoSeg(id).name, risk_score: geoSeg(id).risk_score,
                      risk_level: geoSeg(id).risk_level, hazards: geoSeg(id).hazards || [] })),
      warnings: r.warning ? [r.warning] : [],
      waypoints: r.path.map(id => ({ lat: geoSeg(id).lat, lng: geoSeg(id).lng })) };
  };
  const rec = summarise(safest, "recommended_lowest_risk");
  const alt = summarise(shortest, "shortest_distance");
  rec.google_maps_url = gmapsUrl(rec.waypoints.map((w, i) => ({ ...w, name: rec.names[i] })));
  alt.google_maps_url = gmapsUrl(alt.waypoints.map((w, i) => ({ ...w, name: alt.names[i] })));
  return { recommended: rec, alternative: alt, same_route: rec.path.join() === alt.path.join(),
    disclaimer: "Recommendation is based on available (demo) risk data and is the " +
      "lowest-risk option we can compute — NOT a guarantee the route is completely safe. " +
      "Follow official IMD / municipal advisories." };
}
async function geoOsrmAlternatives(fromSeg, toSeg) {
  try {
    const url = `https://router.project-osrm.org/route/v1/driving/` +
      `${fromSeg.lng},${fromSeg.lat};${toSeg.lng},${toSeg.lat}` +
      `?overview=false&alternatives=true`;
    const r = await fetch(url);
    if (!r.ok) throw new Error("OSRM " + r.status);
    const data = await r.json();
    return (data.routes || []).map((rt, i) => ({
      label: i === 0 ? "OSRM fastest road route" : `OSRM alternative ${i}`,
      distance_km: Math.round(rt.distance / 100) / 10,
      minutes: Math.round(rt.duration / 60) }));
  } catch (e) { return []; }
}
function geoDrawRouteLines(rec, alt, fit = true) {
  geoRouteLines = { rec, alt };
  if (!geoMap || !geoReady) return;
  const line = (route, colour, dash) => ({
    type: "Feature", properties: { colour, dash: dash ? 1 : 0 },
    geometry: { type: "LineString",
      coordinates: (route.waypoints || route.path.map(id => geoSeg(id)))
        .map(w => [w.lng, w.lat]) } });
  const data = { type: "FeatureCollection",
                 features: [line(alt, "#9db8d2", true), line(rec, "#19c2c2", false)] };
  if (geoMap.getSource("geo-routes")) geoMap.getSource("geo-routes").setData(data);
  else {
    geoMap.addSource("geo-routes", { type: "geojson", data });
    geoMap.addLayer({ id: "geo-routes-line", type: "line", source: "geo-routes",
      paint: { "line-color": ["get", "colour"], "line-width": 5, "line-opacity": 0.9 } },
      geoMap.getLayer("geo-points") ? "geo-points" : undefined);
  }
  if (fit && rec.waypoints?.length) {
    const lngs = rec.waypoints.map(w => w.lng), lats = rec.waypoints.map(w => w.lat);
    geoMap.fitBounds([[Math.min(...lngs), Math.min(...lats)],
                      [Math.max(...lngs), Math.max(...lats)]],
                     { padding: 60, duration: 900 });
  }
}
async function loadRouteCompare(from, to) {
  const box = $("routeCompare");
  if (!box || !from || !to || from === to) return;
  box.innerHTML = `<div class="skeleton">Comparing lowest-risk vs shortest route…</div>`;
  let cmp = null;
  if (!GEO_STANDALONE) {
    try { cmp = await api(`/api/routes/compare?from=${from}&to=${to}&${scenarioQuery()}`); }
    catch (e) { cmp = null; }
  }
  if (!cmp) cmp = geoLocalCompare(from, to);
  if (!cmp) { box.innerHTML = "⚠️ Could not compare routes for this pair."; return; }
  const osrm = await geoOsrmAlternatives(geoSeg(from), geoSeg(to));
  const card = (r, title, cls) => `
    <div class="geo-route-card ${cls}">
      <b>${title}</b><br>${geoEsc(r.names.join(" → "))}<br>
      ${r.distance_km} km · ~${r.estimated_minutes} min (estimate) ·
      max risk <b>${r.max_risk}</b> · avg risk ${r.avg_risk}<br>
      ${r.high_risk_zones?.length
        ? `⚠️ High-risk on route: ${r.high_risk_zones.map(h =>
            `${geoEsc(h.name)} (${h.risk_level} ${h.risk_score})`).join(", ")}<br>` : "No HIGH/CRITICAL zones on this corridor.<br>"}
      ${(r.warnings || []).map(w => `⚠️ ${geoEsc(w)}<br>`).join("")}
      ${r.google_maps_url ? `<a class="gmaps-btn" target="_blank" rel="noopener" href="${r.google_maps_url}">Open in Google Maps ↗</a>` : ""}
    </div>`;
  box.innerHTML = `<h3>🧭 Route comparison</h3>
    <div class="geo-route-grid">
      ${card(cmp.recommended, "🛡️ Recommended — lowest risk", "rec")}
      ${card(cmp.alternative, "📏 Alternative — shortest distance", "alt")}
    </div>
    ${cmp.same_route ? "<div class='why'>Both methods choose the same corridor for this pair.</div>" : ""}
    ${osrm.length ? `<div class="why">Real-road check (OSRM, start→destination): ${
      osrm.map(o => `${o.label}: ${o.distance_km} km · ~${o.minutes} min`).join(" · ")}</div>`
      : "<div class='why'>OSRM road alternatives unavailable right now; corridor comparison above still applies.</div>"}
    <div class="why">⚠️ ${geoEsc(cmp.disclaimer || "")}</div>`;
  geoDrawRouteLines(cmp.recommended, cmp.alternative);
}

// ---- geo controls wiring ----
function initGeoControls() {
  const search = $("geoSearch"), sugg = $("geoSuggestions");
  if (search && sugg) {
    search.addEventListener("input", () => {
      const q = search.value.trim().toLowerCase();
      if (!q) { sugg.innerHTML = ""; sugg.classList.add("hidden"); return; }
      const hits = segments.filter(s => s.name.toLowerCase().includes(q)).slice(0, 6);
      sugg.innerHTML = hits.map(s => `<button data-geo-search="${s.id}">
        <i class="dot" style="background:${COLOUR[s.risk_level]}"></i>
        ${geoEsc(s.name)} · <b>${Math.round(s.risk_score)}</b> ${s.risk_level}</button>`).join("")
        || `<div class="why" style="padding:10px">No matching zone. Try “Velachery”.</div>`;
      sugg.classList.remove("hidden");
      sugg.querySelectorAll("[data-geo-search]").forEach(b =>
        b.addEventListener("click", () => {
          sugg.classList.add("hidden"); search.value = geoSeg(b.dataset.geoSearch).name;
          selectLocation(b.dataset.geoSearch, { fromGraph: true });
        }));
    });
    document.addEventListener("click", e => {
      if (!e.target.closest(".geo-search-wrap")) sugg.classList.add("hidden");
    });
  }
  $("geoLocateBtn")?.addEventListener("click", () => {
    if (!navigator.geolocation) { geoSetStatus("Geolocation is not supported on this device/browser.", true); return; }
    geoSetStatus("Asking for your location permission…");
    navigator.geolocation.getCurrentPosition(async pos => {
      const { latitude: lat, longitude: lng } = pos.coords;
      await initGeoMap();
      if (geoMap && geoReady) {
        geoMap.flyTo({ center: [lng, lat], zoom: 13, essential: true });
        if (geoUserMarker) geoUserMarker.remove();
        geoUserMarker = new maplibregl.Marker({ color: "#1a73e8" })
          .setLngLat([lng, lat])
          .setPopup(new maplibregl.Popup().setText("You are here"))
          .addTo(geoMap);
      }
      let near = [];
      if (!GEO_STANDALONE) {
        try { near = (await api(`/api/nearby?lat=${lat}&lng=${lng}&radius_km=10`)).nearby || []; }
        catch (e) { near = []; }
      }
      if (!near.length)
        near = segments.map(s => ({ ...s, distance_km: Math.round(
            geoHaversine(lat, lng, s.lat, s.lng) * 100) / 100 }))
          .sort((a, b) => a.distance_km - b.distance_km).slice(0, 5);
      geoSetStatus("📍 Your location shown. Nearest monitored zones: " +
        near.slice(0, 3).map(n => `${n.name.split(" (")[0]} (${n.distance_km} km, risk ${Math.round(n.risk_score)})`).join(" · "));
      if (near[0]) selectLocation(near[0].id, { scroll: false });
    }, err => geoSetStatus("Location permission denied/unavailable: " + err.message, true),
    { enableHighAccuracy: true, timeout: 10000 });
  });
  $("geoLayerSelect")?.addEventListener("change", e => geoSetBasemap(e.target.value));
  $("geoThemeBtn")?.addEventListener("click", () => {
    geoTheme = geoTheme === "dark" ? "light" : "dark";
    $("geoCard")?.classList.toggle("geo-light", geoTheme === "light");
    $("geoThemeBtn").textContent = geoTheme === "dark" ? "☀️ Light map" : "🌙 Dark map";
    const sel = $("geoLayerSelect"); if (sel) sel.value = geoTheme;
    geoSetBasemap(geoTheme);
  });
  document.querySelectorAll("[data-geo-filter]").forEach(cb =>
    cb.addEventListener("change", () => {
      if (cb.checked) geoFilters.add(cb.dataset.geoFilter);
      else geoFilters.delete(cb.dataset.geoFilter);
      updateGeoData();
    }));
  $("geoHeatToggle")?.addEventListener("change", e => {
    if (geoMap?.getLayer("geo-heat"))
      geoMap.setLayoutProperty("geo-heat", "visibility", e.target.checked ? "visible" : "none");
  });
  $("geoCirclesToggle")?.addEventListener("change", e => {
    if (geoMap?.getLayer("geo-circles"))
      geoMap.setLayoutProperty("geo-circles", "visibility", e.target.checked ? "visible" : "none");
  });
  $("geoClusterToggle")?.addEventListener("change", e => {
    geoCluster = e.target.checked;
    if (geoReady) geoAddZoneLayers();
  });
  $("geoCompareBtn")?.addEventListener("click", () =>
    loadRouteCompare($("from")?.value, $("to")?.value));
  // Lazy-init when the map section first scrolls into view.
  const card = $("geoCard");
  if (card && "IntersectionObserver" in window) {
    const io = new IntersectionObserver(entries => {
      if (entries.some(en => en.isIntersecting)) { initGeoMap(); io.disconnect(); }
    }, { rootMargin: "200px" });
    io.observe(card);
  } else initGeoMap();
}
initGeoControls();

// ---- boot ----
(async function boot() {
  if (window.SafeOffline) {
    SafeOffline.init({
      standalone: false,
      getState: () => ({ persona, selectedId, lang, whatIfRain,
        rain: $("rain").value, tide: $("tide").value, block: $("block").value }),
      syncItem: (item) => api(item.type === "sos" ? "/api/sos" : "/api/reports",
        { method: "POST", body: JSON.stringify(item.payload) }),
      onSynced: (n, left) => {
        toast(`✅ ${n} queued item(s) synced to the server.` +
          (left ? ` ${left} still waiting.` : ""));
        refresh();
      },
    });
    const saved = SafeOffline.loadState();
    if (saved) {
      if (PERSONAS[saved.persona]) persona = saved.persona;
      if (saved.selectedId) selectedId = saved.selectedId;
      if (saved.lang) lang = saved.lang;
      if (saved.rain != null) $("rain").value = saved.rain;
      if (saved.tide != null) $("tide").value = saved.tide;
      if (saved.block != null) $("block").value = saved.block;
      if (saved.whatIfRain) { whatIfRain = saved.whatIfRain; $("whatIfRain").value = saved.whatIfRain; }
    }
  }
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
  if (segments.length) { fillSelects(); showDetail(selectedId || "velachery"); }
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
  const pts = pathIds.map(id=>segments.find(x=>x.id===id)).filter(p=>p && p.lat && p.lng);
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
