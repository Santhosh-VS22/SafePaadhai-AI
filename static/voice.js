// SafePaadhai AI — Tamil + English voice assistant (shared by the
// full-stack and standalone builds; the standalone file inlines this
// exact code).
//
// Honesty: understanding is a RULE-BASED intent parser (zone/persona
// names + question shapes), not an LLM. Answers come from the real
// risk engine / Leave-Now countdown / routing data in this app.
// Speech recognition + synthesis use the browser Web Speech API:
// Chrome works best, mic permission is required, and in some browsers
// recognition is processed online. Typed questions and example chips
// always work without a mic — the Judge Demo uses a typed chip so it
// never depends on hall noise or mic permission.
(function () {
  const $v = (id) => document.getElementById(id);
  if (!$v("voiceCard")) return;
  let voiceLang = "ta", recognition = null, listening = false;

  const ZONE_ALIASES = {
    "semmancheri": ["semmancheri", "செம்மஞ்சேரி"],
    "sholinganallur": ["sholinganallur", "சோழிங்கநல்லூர்"],
    "thoraipakkam": ["thoraipakkam", "துரைப்பாக்கம்"],
    "perumbakkam": ["perumbakkam", "பெரும்பாக்கம்"],
    "pallikaranai": ["pallikaranai", "பள்ளிக்கரணை"],
    "velachery": ["velachery", "velacheri", "வேளச்சேரி"],
    "madipakkam": ["madipakkam", "மடிப்பாக்கம்"],
    "tambaram": ["tambaram", "தாம்பரம்"],
    "mylapore": ["mylapore", "மயிலாப்பூர்"],
    "anna-nagar": ["anna nagar", "annanagar", "அண்ணா நகர்", "அண்ணாநகர்"],
    "guindy": ["guindy", "கிண்டி"],
    "saidapet": ["saidapet", "சைதாப்பேட்டை"],
    "chromepet": ["chromepet", "குரோம்பேட்டை"],
    "porur": ["porur", "போரூர்"],
    "koyambedu": ["koyambedu", "கோயம்பேடு"],
    "adyar": ["adyar", "அடையாறு"],
    "t-nagar": ["t nagar", "t. nagar", "tnagar", "தி நகர்", "தி. நகர்"],
  };
  const ZONE_TAMIL = { "semmancheri": "செம்மஞ்சேரி", "sholinganallur": "சோழிங்கநல்லூர்",
    "thoraipakkam": "துரைப்பாக்கம்", "perumbakkam": "பெரும்பாக்கம்",
    "pallikaranai": "பள்ளிக்கரணை", "velachery": "வேளச்சேரி",
    "madipakkam": "மடிப்பாக்கம்", "tambaram": "தாம்பரம்", "mylapore": "மயிலாப்பூர்",
    "anna-nagar": "அண்ணா நகர்", "guindy": "கிண்டி", "saidapet": "சைதாப்பேட்டை",
    "chromepet": "குரோம்பேட்டை", "porur": "போரூர்", "koyambedu": "கோயம்பேடு",
    "adyar": "அடையாறு", "t-nagar": "தி. நகர்" };
  const PERSONA_ALIASES = {
    student: ["student", "மாணவன்", "மாணவி", "மாணவர்", "maanavan"],
    elderly: ["elderly", "wheelchair", "grandmother", "grandfather",
              "பெரியவர்", "முதியவர்", "பாட்டி", "தாத்தா", "periyavar"],
    parent: ["parent", "child", "baby", "குழந்தை", "kuzhandhai"],
    delivery: ["delivery", "rider", "டெலிவரி"],
    ambulance: ["ambulance", "ஆம்புலன்ஸ்"],
    officer: ["officer", "அதிகாரி", "adhikari"],
  };
  const PERSONA_TAMIL_DATIVE = { student: "மாணவருக்கு", elderly: "பெரியவருக்கு",
    parent: "பெற்றோர் மற்றும் குழந்தைக்கு", delivery: "டெலிவரி ரைடருக்கு",
    ambulance: "ஆம்புலன்ஸுக்கு", officer: "வார்டு அதிகாரிக்கு" };
  const EXAMPLES = {
    en: ["Is Velachery safe?", "When should I leave Velachery?",
         "Safe route to Anna Nagar", "Nearest safe point from Velachery",
         "What if 50 mm more rain falls in Velachery?"],
    ta: ["வேளச்சேரி பாதுகாப்பா?", "வேளச்சேரியில் இருந்து எப்போது கிளம்ப வேண்டும்?",
         "அண்ணா நகருக்கு பாதுகாப்பான வழி", "வேளச்சேரிக்கு அருகில் பாதுகாப்பான இடம் எது?",
         "50 மி.மீ. மழை பெய்தால் வேளச்சேரி என்ன ஆகும்?"],
  };
  const SAFE_POINTS_LOCAL = [
    { name: "Anna Nagar School Relief Shelter", type: "Shelter", zone: "anna-nagar", capacity: "400 people" },
    { name: "Tambaram Govt Hospital", type: "Hospital", zone: "tambaram", capacity: "Emergency care" },
    { name: "Chromepet Community Hall", type: "Shelter", zone: "chromepet", capacity: "250 people" },
    { name: "Koyambedu Relief Centre", type: "Shelter", zone: "koyambedu", capacity: "600 people" },
    { name: "Porur Hospital", type: "Hospital", zone: "porur", capacity: "Emergency care" },
    { name: "Mylapore School Shelter", type: "Shelter", zone: "mylapore", capacity: "300 people" },
  ];
  const EDGES_LOCAL = [["semmancheri","sholinganallur",3.4],["semmancheri","perumbakkam",4.1],
    ["sholinganallur","thoraipakkam",4.6],["sholinganallur","perumbakkam",3.8],
    ["perumbakkam","pallikaranai",4.0],["perumbakkam","tambaram",10.5],
    ["pallikaranai","madipakkam",3.6],["pallikaranai","thoraipakkam",3.9],
    ["thoraipakkam","velachery",4.8],["madipakkam","velachery",3.2],
    ["madipakkam","tambaram",11.0],["velachery","guindy",4.4],
    ["velachery","saidapet",5.1],["guindy","saidapet",2.4],
    ["saidapet","mylapore",4.7],["guindy","anna-nagar",9.2],
    ["mylapore","anna-nagar",10.8],["tambaram","guindy",13.5],
    ["tambaram","chromepet",5.2],["chromepet","porur",12.4],
    ["chromepet","guindy",9.8],["porur","koyambedu",6.3],
    ["porur","guindy",8.6],["koyambedu","anna-nagar",3.4],
    ["thoraipakkam","adyar",7.0],["adyar","mylapore",4.2],
    ["adyar","saidapet",3.8],["saidapet","t-nagar",3.1],
    ["t-nagar","mylapore",3.6],["t-nagar","anna-nagar",6.8],
    ["guindy","t-nagar",4.5]];

  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const depth60 = (s) => s.forecast60 ?? s.forecast?.["60_min_cm"];
  const segById = (id) => (typeof segments !== "undefined" ? segments : [])
    .find((s) => s.id === id);
  const limitOf = (p) => ({ student: 30, elderly: 10, parent: 15,
    delivery: 20, ambulance: 35, officer: null })[p];

  function findZones(text) {
    const low = " " + text.toLowerCase() + " ", found = [];
    for (const [id, aliases] of Object.entries(ZONE_ALIASES)) {
      let best = -1;
      for (const a of aliases) {
        const pos = low.indexOf(a.toLowerCase());
        if (pos >= 0 && (best < 0 || pos < best)) best = pos;
      }
      if (best >= 0) found.push([best, id]);
    }
    return found.sort((a, b) => a[0] - b[0]).map((x) => x[1]);
  }
  function findPersona(text) {
    const low = " " + text.toLowerCase() + " ";
    for (const [p, aliases] of Object.entries(PERSONA_ALIASES))
      if (aliases.some((a) => low.includes(a.toLowerCase()))) return p;
    return null;
  }
  function detectIntent(text) {
    const low = " " + text.toLowerCase() + " ";
    const has = (words) => words.some((w) => low.includes(w));
    const mm = low.match(/(\d+(?:\.\d+)?)\s*(mm|மி\.மீ|மிமீ)/);
    if (has(["sos", "rescue", "emergency", "trapped", "help me", "112",
             "காப்பாற்றுங்கள்", "அவசரம்", "kaapathunga"])) return "sos";
    if (mm && has(["what if", "what happens", "rain", "mazhai", "மழை"]))
      return "what_if";
    if (has(["safe point", "shelter", "hospital", "பாதுகாப்பான இடம்",
             "முகாம்", "மருத்துவமனை", "pathukappana idam"])) return "safe_point";
    if (has(["route", "way to", "how to reach", "how to go", "reach",
             "வழி", "epdi porathu", "vazhi"])) return "route";
    if (has(["when should i leave", "when to leave", "leave now", "how long",
             "எப்போது கிளம்ப", "eppo kelambanum", "kelambanum"]))
      return "countdown";
    if (has(["safe", "flood", "water", "risk", "பாதுகாப்பா", "வெள்ளம்",
             "pathukappa", "safe-a", "thanni"]) || findZones(text).length)
      return "safety";
    if (has(["hello", "hi", "hey", "vanakkam", "வணக்கம்", "help",
             "what can you do"])) return "help";
    return "unknown";
  }
  function countdown(s, who) {
    const limit = limitOf(who), cur = s.water_depth_cm, f60 = depth60(s);
    const rise = Math.round((f60 - cur) * 100) / 100;
    if (who === "officer")
      return { state: "ACT_ON_QUEUE", minutes: null, limit, cur, f60 };
    if (cur >= limit)
      return { state: "DO_NOT_GO", minutes: 0, limit, cur, f60 };
    const mins = rise > 0 ? (limit - cur) / rise * 60 : null;
    if (mins === null || mins > 180)
      return { state: "SAFE_WINDOW", minutes: mins === null ? null : Math.round(mins), limit, cur, f60 };
    return { state: mins <= 30 ? "LEAVE_NOW" : "LEAVE_BEFORE",
             minutes: Math.round(mins), limit, cur, f60 };
  }
  function verdictOf(s, who) {
    if (who === "officer") return "ACT";
    const limit = limitOf(who), d = depth60(s);
    return d <= limit * 0.6 ? "SAFE" : d <= limit ? "CAUTION" : "DO_NOT_GO";
  }
  function localRoute(start, goal) {
    const byId = Object.fromEntries((segments || []).map((s) => [s.id, s]));
    const run = (allowCritical) => {
      const graph = {}; (segments || []).forEach((s) => graph[s.id] = []);
      for (const [a, b, km] of EDGES_LOCAL) {
        if (!byId[a] || !byId[b]) continue;
        const worst = Math.max(byId[a].risk_score, byId[b].risk_score);
        if (worst >= 78 && !allowCritical) continue;
        const cost = km * (1 + Math.pow(worst / 100, 2) * 6) +
          0.8 * ((byId[a].hazards || []).length + (byId[b].hazards || []).length);
        graph[a].push([b, cost, km]); graph[b].push([a, cost, km]);
      }
      const dist = { [start]: 0 }, prev = {}, realKm = { [start]: 0 };
      const heap = [[0, start]];
      while (heap.length) {
        heap.sort((x, y) => x[0] - y[0]);
        const [cost, node] = heap.shift();
        if (node === goal) break;
        if (cost > (dist[node] ?? Infinity)) continue;
        for (const [nxt, ec, km] of graph[node] || []) {
          const nc = cost + ec;
          if (nc < (dist[nxt] ?? Infinity)) {
            dist[nxt] = nc; realKm[nxt] = realKm[node] + km;
            prev[nxt] = node; heap.push([nc, nxt]);
          }
        }
      }
      if (!(goal in dist)) return null;
      const path = [goal]; let n = goal;
      while (n !== start) { n = prev[n]; path.push(n); }
      path.reverse();
      return { path, names: path.map((id) => byId[id].name),
               distance_km: Math.round(realKm[goal] * 10) / 10,
               max_risk_on_route: Math.max(...path.map((id) => byId[id].risk_score)),
               warning: allowCritical
                 ? "No fully safe route exists right now." : null };
    };
    return run(false) || run(true);
  }

  // Local parser: mirrors app/voice_assistant.py for core questions.
  function localAnswer(text, lang, who) {
    const detected = findPersona(text);
    who = detected || who;
    const zones = findZones(text), intent = detectIntent(text);
    const out = { ok: true, intent, persona: who, reply_lang: lang,
      engine: "rule-based intent parser (not an LLM) — on-device fallback",
      zone: null, verdict: null, countdown_minutes: null, actions: [] };
    if (detected) out.actions.push({ type: "select_persona", persona: who });
    if (intent === "help" || intent === "unknown") {
      out.examples = EXAMPLES[lang];
      out.reply_text = lang === "ta"
        ? (intent === "help" ? "வணக்கம்! நான் SafePaadhai குரல் உதவியாளர். இப்படி கேளுங்கள்: "
                             : "மன்னிக்கவும், அது புரியவில்லை. இப்படி கேளுங்கள்: ")
          + EXAMPLES.ta.join(" · ")
        : (intent === "help" ? "Hello! I am the SafePaadhai voice assistant. Try asking: "
                             : "Sorry, I did not understand that. Try asking: ")
          + EXAMPLES.en.join(" · ");
      return out;
    }
    if (intent === "sos") {
      out.reply_text = lang === "ta"
        ? "உடனடி ஆபத்து என்றால் 112-க்கு அழைக்கவும். பிறகு SOS பகுதியில் Send SOS அழுத்தவும். நான் இன்னும் எதையும் அனுப்பவில்லை."
        : "If this is life-threatening, call 112 now. Then use the SOS card and press Send SOS. I have not sent anything yet.";
      out.actions.push({ type: "open_sos" });
      return out;
    }
    const current = (typeof selectedId !== "undefined" && selectedId) || "velachery";
    let zoneId = zones[0] || current;
    let extraMm = 0;
    if (intent === "what_if") {
      const m = text.toLowerCase().match(/(\d+(?:\.\d+)?)\s*(mm|மி\.மீ|மிமீ)/);
      extraMm = Math.min(100, m ? parseFloat(m[1]) : 50);
      out.extra_rain_mm = extraMm; out.is_simulation = true;
      out.actions.push({ type: "set_what_if", extra_rain_mm: extraMm });
    }
    const seg = segById(zoneId) || segById("velachery");
    if (!seg) {
      out.reply_text = lang === "ta" ? "தரவு இன்னும் ஏற்றப்படவில்லை — சற்று காத்திருங்கள்."
                                     : "Data is still loading — please wait a moment.";
      return out;
    }
    zoneId = seg.id;
    const cd = countdown(seg, who), verdict = verdictOf(seg, who);
    out.zone = { id: seg.id, name: seg.name, name_ta: ZONE_TAMIL[seg.id] };
    out.verdict = verdict; out.countdown_minutes = cd.minutes;
    out.leave_now_state = cd.state;
    out.actions.push({ type: "select_zone", zone_id: zoneId });

    if (intent === "route") {
      let fromId, toId;
      if (zones.length >= 2) { fromId = zones[0]; toId = zones[zones.length - 1]; }
      else if (zones.length === 1) {
        toId = zones[0];
        fromId = current !== toId ? current : "velachery";
        if (fromId === toId) fromId = "semmancheri";
      } else { fromId = zoneId; toId = "anna-nagar"; }
      const route = localRoute(fromId, toId), dest = segById(toId);
      out.zone = { id: toId, name: dest?.name, name_ta: ZONE_TAMIL[toId] };
      out.verdict = dest ? verdictOf(dest, who) : null;
      out.route = route;
      out.actions = out.actions.filter((a) => a.type === "select_persona");
      out.actions.push({ type: "show_route", from: fromId, to: toId },
                       { type: "scroll_to", target: "routeCard" });
      out.reply_text = !route
        ? (lang === "ta" ? "மன்னிக்கவும், அந்த வழியைக் கண்டுபிடிக்க முடியவில்லை."
                         : "Sorry, I could not find a route for that.")
        : lang === "ta"
          ? `${ZONE_TAMIL[fromId]} இலிருந்து ${ZONE_TAMIL[toId]}க்கு குறைந்த ஆபத்து வழி: ` +
            route.path.map((id) => ZONE_TAMIL[id] || id).join(" → ") +
            `. சுமார் ${route.distance_km} கி.மீ., வழியில் அதிகபட்ச ஆபத்து ${route.max_risk_on_route}. ` +
            `எந்த வழியும் முழுமையாகப் பாதுகாப்பானது என உறுதி செய்ய முடியாது.`
          : `Lowest-risk route from ${segById(fromId)?.name} to ${dest?.name}: ` +
            `${route.names.join(" → ")}. About ${route.distance_km} km, highest risk ` +
            `${route.max_risk_on_route}. No route can be guaranteed completely safe.`;
      return out;
    }
    if (intent === "safe_point") {
      let best = null;
      for (const sp of SAFE_POINTS_LOCAL) {
        if (sp.zone === zoneId) continue;
        const route = localRoute(zoneId, sp.zone);
        if (!route) continue;
        const after = Math.max(...route.path.slice(1)
          .map((id) => segById(id)?.risk_score || 0), 0);
        const score = after + route.distance_km * 1.5;
        if (!best || score < best.score)
          best = { ...sp, zone_id: sp.zone, route, score,
                   zone_name: segById(sp.zone)?.name };
      }
      out.safe_point = best ? { name: best.name, type: best.type,
        capacity: best.capacity, zone_id: best.zone_id,
        distance_km: best.route.distance_km,
        route_names: best.route.names } : null;
      out.actions.push({ type: "show_safe_point", zone_id: zoneId });
      out.reply_text = !best
        ? (lang === "ta" ? "அருகில் பாதுகாப்பான இடம் கிடைக்கவில்லை."
                         : "I could not find a reachable safe point nearby.")
        : lang === "ta"
          ? `${ZONE_TAMIL[zoneId]}க்கு அருகில் சிறந்த பாதுகாப்பான இடம்: ${best.name} ` +
            `(${best.type}, ${best.capacity}), ${ZONE_TAMIL[best.zone_id]} பகுதியில். ` +
            `சுமார் ${best.route.distance_km} கி.மீ. வழி: ${best.route.names.join(" → ")}. ` +
            `இது demo தகவல் — செல்வதற்கு முன் உறுதி செய்யுங்கள்.`
          : `Best nearby safe point from ${seg.name}: ${best.name} (${best.type}, ` +
            `${best.capacity}) in ${best.zone_name}, about ${best.route.distance_km} km via ` +
            `${best.route.names.join(" → ")}. This is demo data — confirm before travelling.`;
      return out;
    }
    // safety / countdown / what_if
    const verdictTa = { SAFE: "பாதுகாப்பானது",
      CAUTION: "எச்சரிக்கை — அவசியம் என்றால் மட்டும் செல்லுங்கள்",
      DO_NOT_GO: "போக வேண்டாம்", ACT: "நடவடிக்கை எடுக்க வேண்டும்" }[verdict];
    const verdictEn = { SAFE: "SAFE", CAUTION: "CAUTION — travel only if needed",
      DO_NOT_GO: "DO NOT GO", ACT: "ACT on the queue" }[verdict];
    const cdTa = cd.state === "DO_NOT_GO" ? "ஏற்கனவே உங்கள் வரம்பைத் தாண்டிவிட்டது — இப்போது போக வேண்டாம்."
      : cd.state === "SAFE_WINDOW" ? "அடுத்த 3 மணி நேரத்தில் உங்கள் வரம்பைத் தாண்டாது என மதிப்பிடப்படுகிறது."
      : cd.state === "ACT_ON_QUEUE" ? "நடவடிக்கை வரிசையைப் பாருங்கள்."
      : `சுமார் ${cd.minutes} நிமிடங்களுக்குள் கிளம்புங்கள்.`;
    const cdEn = cd.state === "DO_NOT_GO" ? "It is already above your limit — do not go now."
      : cd.state === "SAFE_WINDOW" ? "It is not expected to cross your limit in the next 3 hours."
      : cd.state === "ACT_ON_QUEUE" ? "Act on the action queue."
      : `Leave within about ${cd.minutes} minutes.`;
    out.reply_text = lang === "ta"
      ? `${extraMm ? `இது +${extraMm} மி.மீ. கூடுதல் மழைக்கான உருவகப்படுத்துதல் (simulation), நேரடி தகவல் அல்ல. ` : ""}` +
        `${ZONE_TAMIL[zoneId]}: ${PERSONA_TAMIL_DATIVE[who]} ${verdictTa}. ` +
        `தண்ணீர் இப்போது சுமார் ${cd.cur} செ.மீ., 60 நிமிடங்களில் ${cd.f60} செ.மீ. ஆகலாம். ` +
        `${cd.limit ? `உங்கள் வரம்பு சுமார் ${cd.limit} செ.மீ. ` : ""}${cdTa} ` +
        `இது மதிப்பீடு மட்டுமே, உறுதி அல்ல — அதிகாரப்பூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள்.`
      : `${extraMm ? `SIMULATION with +${extraMm} mm extra rain, not live data. ` : ""}` +
        `${seg.name}: ${verdictEn}. Water is about ${cd.cur} cm now and may reach ` +
        `${cd.f60} cm in 60 minutes. ${cd.limit ? `Your safe limit is about ${cd.limit} cm. ` : ""}` +
        `${cdEn} This is an estimate from simulated demo data, not a guarantee.`;
    out.actions.push({ type: "scroll_to", target: "leaveNowCard" });
    return out;
  }

  function setStatus(msg) { const el = $v("voiceStatus"); if (el) el.textContent = msg; }
  function speak(text, lang) {
    try {
      if (!("speechSynthesis" in window)) return;
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang === "ta" ? "ta-IN" : "en-IN";
      u.rate = 0.95;
      const voices = speechSynthesis.getVoices();
      const match = voices.find((v) => v.lang && v.lang.toLowerCase()
        .startsWith(lang === "ta" ? "ta" : "en"));
      if (match) u.voice = match;
      speechSynthesis.speak(u);
    } catch (e) { /* reply text is already on screen */ }
  }
  function applyActions(actions) {
    for (const a of actions || []) {
      try {
        if (a.type === "select_persona" && typeof persona !== "undefined") {
          persona = a.persona;
          if (typeof renderPersonas === "function") renderPersonas();
          if (typeof renderAmISafe === "function") renderAmISafe();
        } else if (a.type === "select_zone" &&
                   typeof showDetail === "function") {
          showDetail(a.zone_id);
        } else if (a.type === "show_route") {
          if ($v("from")) $v("from").value = a.from;
          if ($v("to")) $v("to").value = a.to;
          if ($v("routeForm")) $v("routeForm").requestSubmit();
          else $v("routeBtn")?.click();
        } else if (a.type === "show_safe_point") {
          if (typeof showDetail === "function") showDetail(a.zone_id);
          $v("safePointBtn")?.click();
        } else if (a.type === "open_sos") {
          $v("sosBtn")?.scrollIntoView({ behavior: "smooth", block: "center" });
        } else if (a.type === "scroll_to") {
          $v(a.target)?.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      } catch (e) { /* UI action is best-effort; reply already shown */ }
    }
  }

  async function askVoice(text, opts = {}) {
    text = (text || "").trim();
    if (!text) return null;
    const lang = opts.lang || voiceLang;
    $v("voiceTranscript").innerHTML = "🗣️ <b>" + esc(text) + "</b>";
    setStatus(lang === "ta" ? "யோசிக்கிறேன்…" : "Thinking…");
    // What-if: move the simulator first so on-device data matches the
    // question (backend answer adds the same extra rain to its base).
    const mm = text.toLowerCase().match(/(\d+(?:\.\d+)?)\s*(mm|மி\.மீ|மிமீ)/);
    const isWhatIf = mm && detectIntent(text) === "what_if";
    if (isWhatIf && typeof setWhatIf === "function") {
      setWhatIf(Math.min(100, parseFloat(mm[1])));
      await new Promise((r) => setTimeout(r, 700));
    }
    let answer = null, source = "on-device parser";
    if (typeof SEGMENTS === "undefined" && typeof api === "function") {
      try {
        answer = await api("/api/voice/query", { method: "POST",
          body: JSON.stringify({ text, lang,
            persona: typeof persona !== "undefined" ? persona : "student",
            zone_id: (typeof selectedId !== "undefined" && selectedId) || undefined }) });
        source = "backend /api/voice/query";
      } catch (e) { answer = null; }
    }
    if (!answer || !answer.reply_text) {
      answer = localAnswer(text, lang,
        typeof persona !== "undefined" ? persona : "student");
      source = "on-device parser (backend unreachable or standalone)";
    }
    $v("voiceReply").innerHTML =
      `<div class="voice-answer">${esc(answer.reply_text)}</div>` +
      `<div class="leave-note">Intent: ${esc(answer.intent)} · ${esc(source)} · ` +
      `rule-based parser, not an LLM · simulated demo data, estimate only.</div>`;
    setStatus("");
    applyActions(answer.actions);
    if (opts.speak !== false) speak(answer.reply_text, answer.reply_lang || lang);
    return answer;
  }
  // Judge Demo uses a typed example (never live mic) — see demo scripts.
  window.askVoiceExample = (text, lang) => {
    setVoiceLang(lang || voiceLang);
    $v("voiceCard")?.scrollIntoView({ behavior: "smooth", block: "center" });
    return askVoice(text, { lang: lang || voiceLang, speak: false });
  };

  function setVoiceLang(lang) {
    voiceLang = lang;
    $v("voiceLangTa")?.classList.toggle("active", lang === "ta");
    $v("voiceLangEn")?.classList.toggle("active", lang === "en");
    $v("voiceLangTa")?.setAttribute("aria-pressed", lang === "ta");
    $v("voiceLangEn")?.setAttribute("aria-pressed", lang === "en");
    const input = $v("voiceText");
    if (input) input.placeholder = lang === "ta"
      ? "இங்கே தட்டச்சு செய்யுங்கள் — எ.கா. வேளச்சேரி பாதுகாப்பா?"
      : "Type here — e.g. Is Velachery safe?";
  }
  $v("voiceLangTa")?.addEventListener("click", () => setVoiceLang("ta"));
  $v("voiceLangEn")?.addEventListener("click", () => setVoiceLang("en"));
  $v("voiceAskBtn")?.addEventListener("click", () =>
    askVoice($v("voiceText").value));
  $v("voiceText")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") askVoice($v("voiceText").value);
  });
  document.querySelectorAll("[data-voice-q]").forEach((chip) =>
    chip.addEventListener("click", () => {
      const lang = chip.dataset.voiceLang || voiceLang;
      setVoiceLang(lang);
      $v("voiceText").value = chip.dataset.voiceQ;
      askVoice(chip.dataset.voiceQ, { lang });
    }));
  $v("voiceStopBtn")?.addEventListener("click", () => {
    try { speechSynthesis.cancel(); } catch (e) {}
    if (recognition && listening) recognition.stop();
  });

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const micBtn = $v("voiceMicBtn");
  if (!Recognition) {
    if (micBtn) { micBtn.disabled = true;
      micBtn.textContent = "🎙️ Mic not supported in this browser"; }
    setStatus("Voice input needs Chrome/Edge — typed questions and example chips below still work.");
  } else if (micBtn) {
    micBtn.addEventListener("click", () => {
      if (listening) { recognition?.stop(); return; }
      try { speechSynthesis.cancel(); } catch (e) {}
      recognition = new Recognition();
      recognition.lang = voiceLang === "ta" ? "ta-IN" : "en-IN";
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      recognition.onstart = () => {
        listening = true;
        micBtn.textContent = "⏹️ Listening… tap to stop";
        micBtn.classList.add("listening");
        setStatus(voiceLang === "ta" ? "கேட்கிறேன்… பேசுங்கள்" : "Listening… speak now");
      };
      recognition.onresult = (event) => {
        let interim = "", finalText = "";
        for (const result of event.results) {
          if (result.isFinal) finalText += result[0].transcript;
          else interim += result[0].transcript;
        }
        $v("voiceTranscript").innerHTML = "🗣️ " + esc(finalText || interim);
        if (finalText.trim()) {
          $v("voiceText").value = finalText.trim();
          askVoice(finalText.trim());
        }
      };
      recognition.onerror = (event) => {
        const messages = {
          "not-allowed": "Mic permission denied — allow the microphone, or type your question below.",
          "service-not-allowed": "Speech service blocked — type your question below instead.",
          "no-speech": "I did not hear anything — tap the mic and try again, closer to the phone.",
          "audio-capture": "No microphone found — typed questions and chips still work.",
          "network": "Speech recognition needs a network connection in this browser — typed questions still work offline.",
        };
        setStatus(messages[event.error] ||
          "Voice input error (" + event.error + ") — typed questions still work.");
      };
      recognition.onend = () => {
        listening = false;
        micBtn.textContent = "🎙️ Tap and speak";
        micBtn.classList.remove("listening");
      };
      try { recognition.start(); }
      catch (e) { setStatus("Could not start the microphone — typed questions still work."); }
    });
  }
  setVoiceLang("ta");
})();
