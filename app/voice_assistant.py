"""Tamil + English voice assistant for SafePaadhai AI.

Honesty first: this is a RULE-BASED intent parser, not an LLM and not
"AI understanding". It recognises zone names (English, common
transliterations and Tamil script), persona mentions and a small set of
question shapes, then answers from the real risk engine / Leave-Now
countdown / routing data. Anything it does not recognise gets a
helpful fallback listing example questions — never a made-up answer.

Speech recognition / synthesis happen in the browser (Web Speech API);
this module only turns recognised *text* into a structured answer:
{intent, zone, persona, verdict, countdown_minutes, reply_text,
 reply_lang, actions}. Sensor data behind the answers is simulated
demo data and every reply says estimates are not guarantees.
"""
from __future__ import annotations

import re

from .data import SEGMENTS
from .leave_now import PERSONA_LABELS, PERSONA_LIMITS, leave_now, \
    scenario_with_extra, verdict_for
from .risk_engine import assess_all
from .routing import safest_route

ENGINE_LABEL = "rule-based intent parser (not an LLM)"
EXAMPLES = {
    "en": ["Is Velachery safe?", "When should I leave Velachery?",
           "Safe route to Anna Nagar", "Nearest safe point from Velachery",
           "What if 50 mm more rain falls in Velachery?"],
    "ta": ["வேளச்சேரி பாதுகாப்பா?", "வேளச்சேரியில் இருந்து எப்போது கிளம்ப வேண்டும்?",
           "அண்ணா நகருக்கு பாதுகாப்பான வழி",
           "வேளச்சேரிக்கு அருகில் பாதுகாப்பான இடம் எது?",
           "50 மி.மீ. மழை பெய்தால் வேளச்சேரி என்ன ஆகும்?"],
}

# Tamil-script zone names + transliteration variants people actually type/say.
ZONE_ALIASES = {
    "semmancheri": ["semmancheri", "semmanchery", "செம்மஞ்சேரி"],
    "sholinganallur": ["sholinganallur", "sholinganalloor", "சோழிங்கநல்லூர்"],
    "thoraipakkam": ["thoraipakkam", "thoraipakam", "துரைப்பாக்கம்"],
    "perumbakkam": ["perumbakkam", "perumbakam", "பெரும்பாக்கம்"],
    "pallikaranai": ["pallikaranai", "pallikaranai marsh", "பள்ளிக்கரணை"],
    "velachery": ["velachery", "velacheri", "velacherry", "வேளச்சேரி"],
    "madipakkam": ["madipakkam", "madipakam", "மடிப்பாக்கம்"],
    "tambaram": ["tambaram", "தாம்பரம்"],
    "mylapore": ["mylapore", "mylapur", "மயிலாப்பூர்"],
    "anna-nagar": ["anna nagar", "annanagar", "anna-nagar", "அண்ணா நகர்", "அண்ணாநகர்"],
    "guindy": ["guindy", "guindy underpass", "கிண்டி"],
    "saidapet": ["saidapet", "saidapettai", "சைதாப்பேட்டை"],
    "chromepet": ["chromepet", "chrompet", "குரோம்பேட்டை"],
    "porur": ["porur", "போரூர்"],
    "koyambedu": ["koyambedu", "koyambed", "கோயம்பேடு"],
    "adyar": ["adyar", "அடையாறு"],
    "t-nagar": ["t nagar", "t. nagar", "tnagar", "t-nagar",
                "தி நகர்", "தி. நகர்", "தியாகராய நகர்"],
}
ZONE_TAMIL = {
    "semmancheri": "செம்மஞ்சேரி", "sholinganallur": "சோழிங்கநல்லூர்",
    "thoraipakkam": "துரைப்பாக்கம்", "perumbakkam": "பெரும்பாக்கம்",
    "pallikaranai": "பள்ளிக்கரணை", "velachery": "வேளச்சேரி",
    "madipakkam": "மடிப்பாக்கம்", "tambaram": "தாம்பரம்",
    "mylapore": "மயிலாப்பூர்", "anna-nagar": "அண்ணா நகர்",
    "guindy": "கிண்டி", "saidapet": "சைதாப்பேட்டை",
    "chromepet": "குரோம்பேட்டை", "porur": "போரூர்",
    "koyambedu": "கோயம்பேடு", "adyar": "அடையாறு", "t-nagar": "தி. நகர்",
}
PERSONA_ALIASES = {
    "student": ["student", "college student", "மாணவன்", "மாணவி", "மாணவர்",
                "maanavan", "manavan", "maanavi"],
    "elderly": ["elderly", "old age", "senior citizen", "wheelchair",
                "grandmother", "grandfather", "பெரியவர்", "முதியவர்",
                "பாட்டி", "தாத்தா", "சக்கர நாற்காலி",
                "periyavar", "mudiyavar", "paatti", "thatha"],
    "parent": ["parent", "child", "baby", "kids", "குழந்தை", "பெற்றோர்",
               "kuzhandhai", "kuzhanthai"],
    "delivery": ["delivery", "delivery rider", "rider", "டெலிவரி",
                 "விநியோகம்"],
    "ambulance": ["ambulance", "ஆம்புலன்ஸ்"],
    "officer": ["officer", "ward officer", "அதிகாரி", "வார்டு அதிகாரி",
                "adhikari"],
}
PERSONA_TAMIL = {
    "student": "மாணவர்", "elderly": "பெரியவர் / சக்கர நாற்காலி பயனர்",
    "parent": "பெற்றோர் மற்றும் குழந்தை", "delivery": "டெலிவரி ரைடர்",
    "ambulance": "ஆம்புலன்ஸ்", "officer": "வார்டு அதிகாரி",
}
PERSONA_TAMIL_DATIVE = {
    "student": "மாணவருக்கு", "elderly": "பெரியவருக்கு",
    "parent": "பெற்றோர் மற்றும் குழந்தைக்கு", "delivery": "டெலிவரி ரைடருக்கு",
    "ambulance": "ஆம்புலன்ஸுக்கு", "officer": "வார்டு அதிகாரிக்கு",
}
VERDICT_TAMIL = {"SAFE": "பாதுகாப்பானது", "CAUTION": "எச்சரிக்கை — அவசியம் என்றால் மட்டும் செல்லுங்கள்",
                 "DO_NOT_GO": "போக வேண்டாம்", "ACT": "நடவடிக்கை எடுக்க வேண்டும்"}
VERDICT_EN = {"SAFE": "SAFE", "CAUTION": "CAUTION — travel only if needed",
              "DO_NOT_GO": "DO NOT GO", "ACT": "ACT on the queue"}

# Intent keyword sets (English + Tamil script + transliteration).
_SOS_WORDS = ["sos", "help me", "rescue", "emergency", "trapped", "stuck",
              "உதவி", "காப்பாற்றுங்கள்", "அவசரம்", "udhavi", "kaapathunga",
              "112"]
_GREET_WORDS = ["hello", "hi", "hey", "vanakkam", "வணக்கம்", "help",
                "what can you do", "examples", "என்ன செய்ய முடியும்"]
_ROUTE_WORDS = ["route", "way to", "how to reach", "how do i reach",
                "how to go", "reach", "வழி", "செல்வது எப்படி", "போவது எப்படி",
                "epdi porathu", "eppadi povathu", "vazhi"]
_SAFE_POINT_WORDS = ["safe point", "shelter", "hospital", "relief centre",
                     "relief center", "பாதுகாப்பான இடம்", "முகாம்",
                     "மருத்துவமனை", "pathukappana idam", "shelter enga"]
_COUNTDOWN_WORDS = ["when should i leave", "when to leave", "leave now",
                    "how long", "how much time", "deadline",
                    "எப்போது கிளம்ப", "எப்ப கிளம்ப", "eppo kelambanum",
                    "eppa kelambanum", "eppo kelamba", "kelambanum"]
_WHATIF_WORDS = ["what if", "what happens if", "mazhai vandha", "mazhai vantha",
                 "மழை பெய்தால்", "மழை வந்தால்", "extra rain", "more rain"]
_SAFETY_WORDS = ["safe", "safety", "flood", "water", "risk", "danger",
                 "பாதுகாப்பா", "பாதுகாப்பு", "வெள்ளம்", "தண்ணீர்",
                 "pathukappa", "paathukappa", "safe-a", "safe ah",
                 "thanni", "vellam"]


def _normalise(text: str) -> str:
    return " " + re.sub(r"\s+", " ", text.strip().lower()) + " "


def find_zones(text: str) -> list[tuple[int, str]]:
    """All zone mentions as (position, zone_id), longest alias wins."""
    low = _normalise(text)
    found = []
    for zone_id, aliases in ZONE_ALIASES.items():
        best = None
        for alias in aliases:
            pos = low.find(alias.lower())
            if pos >= 0 and (best is None or len(alias) > best[1]):
                best = (pos, len(alias))
        if best:
            found.append((best[0], zone_id))
    # Drop a shorter zone fully inside a longer match (e.g. Adyar in
    # "Saidapet / Adyar Bank" style names is not a query concern; keep
    # simple: sort by position, de-duplicate ids).
    found.sort()
    seen, out = set(), []
    for pos, zone_id in found:
        if zone_id not in seen:
            seen.add(zone_id)
            out.append((pos, zone_id))
    return out


def find_persona(text: str) -> str | None:
    low = _normalise(text)
    for persona, aliases in PERSONA_ALIASES.items():
        if any(alias.lower() in low for alias in aliases):
            return persona
    return None


def _has(low: str, words: list[str]) -> bool:
    return any(w in low for w in words)


def detect_intent(text: str) -> str:
    low = _normalise(text)
    mm = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|மி\.மீ|மிமீ)", low)
    if _has(low, _SOS_WORDS) and not _has(low, _ROUTE_WORDS):
        # "help" alone is greeting/help, handled below.
        if low.strip() not in ("help", "உதவி"):
            return "sos"
    if mm and (_has(low, _WHATIF_WORDS) or "rain" in low or "mazhai" in low
               or "மழை" in low):
        return "what_if"
    if _has(low, _SAFE_POINT_WORDS):
        return "safe_point"
    if _has(low, _ROUTE_WORDS):
        return "route"
    if _has(low, _COUNTDOWN_WORDS):
        return "countdown"
    if _has(low, _SAFETY_WORDS) or find_zones(text):
        return "safety"
    if _has(low, _GREET_WORDS):
        return "help"
    return "unknown"


def _fmt(value) -> str:
    return f"{value:g}" if isinstance(value, (int, float)) else str(value)


def _countdown_phrase(cd: dict, lang: str) -> str:
    state, mins = cd["state"], cd["minutes_to_limit"]
    if lang == "ta":
        if state == "DO_NOT_GO":
            return "ஏற்கனவே உங்கள் வரம்பைத் தாண்டிவிட்டது — இப்போது போக வேண்டாம்."
        if state == "SAFE_WINDOW":
            return "அடுத்த 3 மணி நேரத்தில் உங்கள் வரம்பைத் தாண்டாது என மதிப்பிடப்படுகிறது."
        if state == "ACT_ON_QUEUE":
            return f"முன்னுரிமை {cd.get('priority_score')} — நடவடிக்கை வரிசையைப் பாருங்கள்."
        return f"சுமார் {mins} நிமிடங்களுக்குள் கிளம்புங்கள்."
    if state == "DO_NOT_GO":
        return "It is already above your limit — do not go now."
    if state == "SAFE_WINDOW":
        return "It is not expected to cross your limit in the next 3 hours."
    if state == "ACT_ON_QUEUE":
        return f"Queue priority {cd.get('priority_score')} — act on the action queue."
    return f"Leave within about {mins} minutes."


def _safety_reply(seg, persona, lang, cd, verdict, extra_mm=0.0):
    limit = PERSONA_LIMITS[persona]
    if lang == "ta":
        zone = ZONE_TAMIL.get(seg["id"], seg["name"])
        who = PERSONA_TAMIL_DATIVE[persona]
        sim = (f"இது +{_fmt(extra_mm)} மி.மீ. கூடுதல் மழைக்கான உருவகப்படுத்துதல் "
               f"(simulation), நேரடி தகவல் அல்ல. " if extra_mm else "")
        limit_txt = f"உங்கள் வரம்பு சுமார் {limit} செ.மீ. " if limit else ""
        return (f"{sim}{zone}: {who} {VERDICT_TAMIL[verdict]}. "
                f"தண்ணீர் இப்போது சுமார் {_fmt(seg['water_depth_cm'])} செ.மீ., "
                f"60 நிமிடங்களில் {_fmt(seg['forecast']['60_min_cm'])} செ.மீ. ஆகலாம். "
                f"{limit_txt}{_countdown_phrase(cd, lang)} "
                f"இது மதிப்பீடு மட்டுமே, உறுதி அல்ல — அதிகாரப்பூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள்.")
    sim = (f"SIMULATION with +{_fmt(extra_mm)} mm extra rain, not live data. "
           if extra_mm else "")
    limit_txt = f"Your safe limit is about {limit} cm. " if limit else ""
    return (f"{sim}{seg['name']} for a {PERSONA_LABELS[persona]}: "
            f"{VERDICT_EN[verdict]}. Water is about "
            f"{_fmt(seg['water_depth_cm'])} cm now and may reach "
            f"{_fmt(seg['forecast']['60_min_cm'])} cm in 60 minutes. "
            f"{limit_txt}{_countdown_phrase(cd, lang)} "
            f"This is an estimate from simulated demo data, not a guarantee — "
            f"follow official IMD / municipal warnings.")


def _nearest_safe_point(from_id, scenario, extra_hazards, safe_points):
    by_id = {s["id"]: s for s in assess_all(scenario, extra_hazards)}
    best = None
    for name, kind, zone_id, capacity in safe_points:
        if zone_id == from_id:
            continue
        route = safest_route(from_id, zone_id, scenario, extra_hazards)
        if not route.get("ok"):
            continue
        route_risk = max([s["risk_score"] for s in route["segments"][1:]] or [0])
        score = route_risk + route["distance_km"] * 1.5
        if best is None or score < best["score"]:
            best = {"name": name, "type": kind, "zone_id": zone_id,
                    "zone_name": by_id[zone_id]["name"], "capacity": capacity,
                    "distance_km": route["distance_km"],
                    "max_risk_after_leaving": route_risk,
                    "route_names": route["names"], "score": score,
                    "warning": route.get("warning")}
    if best:
        best.pop("score")
    return best


def _answer_query_impl(text: str, lang: str = "en", persona: str = "student",
                 scenario: dict | None = None, extra_hazards=None,
                 safe_points=None, current_zone: str | None = None) -> dict:
    """Answer one recognised question from the real engine data."""
    from .data import DEFAULT_SCENARIO
    scenario = scenario or dict(DEFAULT_SCENARIO)
    lang = lang if lang in ("en", "ta") else "en"
    detected_persona = find_persona(text)
    persona = detected_persona or persona
    zones = [z for _, z in find_zones(text)]
    intent = detect_intent(text)
    base = {"ok": True, "intent": intent, "persona": persona,
            "persona_label": PERSONA_LABELS[persona],
            "reply_lang": lang, "engine": ENGINE_LABEL,
            "data_source": "demo (simulated sensors, approximate zone centroids)",
            "zone": None, "verdict": None, "countdown_minutes": None,
            "actions": []}
    if detected_persona:
        base["actions"].append({"type": "select_persona", "persona": persona})

    if intent == "help":
        examples = EXAMPLES[lang]
        base["reply_text"] = (
            "வணக்கம்! நான் SafePaadhai குரல் உதவியாளர். இப்படி கேளுங்கள்: "
            + " · ".join(examples) if lang == "ta" else
            "Hello! I am the SafePaadhai voice assistant. Try asking: "
            + " · ".join(examples))
        base["examples"] = examples
        return base

    if intent == "sos":
        base["reply_text"] = (
            "உடனடி ஆபத்து என்றால் 112-க்கு அழைக்கவும். பிறகு இந்த app-இல் "
            "SOS பகுதியில் உங்கள் தேவையைத் தேர்ந்து Send SOS அழுத்தவும். "
            "நான் இன்னும் எதையும் அனுப்பவில்லை." if lang == "ta" else
            "If this is life-threatening, call 112 now. Then use the SOS "
            "card in this app: choose what you need and press Send SOS. "
            "I have not sent anything yet.")
        base["actions"].append({"type": "open_sos"})
        return base

    if intent == "unknown":
        examples = EXAMPLES[lang]
        base["reply_text"] = (
            "மன்னிக்கவும், அது புரியவில்லை. நான் விதி அடிப்படையிலான உதவியாளர்; "
            "இப்படி கேளுங்கள்: " + " · ".join(examples) if lang == "ta" else
            "Sorry, I did not understand that. I am a rule-based assistant; "
            "try asking: " + " · ".join(examples))
        base["examples"] = examples
        return base

    # Zone resolution: explicit mention > current UI zone > Velachery demo.
    zone_id = zones[0] if zones else (current_zone or "velachery")
    if zone_id not in {s["id"] for s in SEGMENTS}:
        zone_id = "velachery"

    extra_mm = 0.0
    if intent == "what_if":
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|மி\.மீ|மிமீ)", text.lower())
        extra_mm = min(100.0, float(m.group(1))) if m else 50.0
        base["extra_rain_mm"] = extra_mm
        base["is_simulation"] = True
        base["actions"].append({"type": "set_what_if", "extra_rain_mm": extra_mm})

    effective = scenario_with_extra(scenario, extra_mm) if extra_mm else scenario
    assessed = {s["id"]: s for s in assess_all(effective, extra_hazards)}
    seg = assessed[zone_id]
    cd = leave_now(seg, persona, extra_mm)
    verdict = verdict_for(seg, persona)
    base.update(zone={"id": seg["id"], "name": seg["name"],
                      "name_ta": ZONE_TAMIL.get(seg["id"])},
                verdict=verdict, countdown_minutes=cd["minutes_to_limit"],
                leave_now_state=cd["state"],
                current_depth_cm=seg["water_depth_cm"],
                forecast_60_min_cm=seg["forecast"]["60_min_cm"],
                safe_limit_cm=PERSONA_LIMITS[persona],
                risk_score=seg["risk_score"], risk_level=seg["risk_level"])
    base["actions"].append({"type": "select_zone", "zone_id": zone_id})

    if intent in ("safety", "countdown", "what_if"):
        base["reply_text"] = _safety_reply(seg, persona, lang, cd, verdict, extra_mm)
        base["actions"].append({"type": "scroll_to", "target": "leaveNowCard"})
        return base

    if intent == "route":
        # "X to Y" / "X irundhu Y" -> first zone is origin, last is goal.
        # "route to Y" -> origin is the current zone (or Velachery demo).
        if len(zones) >= 2:
            from_id, to_id = zones[0], zones[-1]
        elif zones:
            to_id = zones[0]
            from_id = current_zone if current_zone in assessed \
                and current_zone != to_id else "velachery"
            if from_id == to_id:
                from_id = "semmancheri"
        else:
            from_id, to_id = zone_id, "anna-nagar"
        route = safest_route(from_id, to_id, scenario, extra_hazards)
        dest = assessed[to_id]
        base.update(zone={"id": dest["id"], "name": dest["name"],
                          "name_ta": ZONE_TAMIL.get(to_id)},
                    verdict=verdict_for(dest, persona), route=route)
        base["actions"] = [a for a in base["actions"]
                           if a["type"] == "select_persona"]
        base["actions"] += [{"type": "show_route", "from": from_id, "to": to_id},
                            {"type": "scroll_to", "target": "routeCard"}]
        if not route.get("ok"):
            base["reply_text"] = (
                "மன்னிக்கவும், அந்த வழியைக் கண்டுபிடிக்க முடியவில்லை."
                if lang == "ta" else
                "Sorry, I could not find a route for that.")
            return base
        warn = (" எச்சரிக்கை: முழுமையாகப் பாதுகாப்பான வழி இல்லை."
                if route.get("warning") and lang == "ta" else
                " Warning: no fully safe route exists right now."
                if route.get("warning") else "")
        if lang == "ta":
            names = " → ".join(ZONE_TAMIL.get(p, assessed[p]["name"])
                                for p in route["path"])
            base["reply_text"] = (
                f"{ZONE_TAMIL.get(from_id)} இலிருந்து {ZONE_TAMIL.get(to_id)}க்கு "
                f"குறைந்த ஆபத்து வழி: {names}. சுமார் {route['distance_km']} கி.மீ., "
                f"வழியில் அதிகபட்ச ஆபத்து மதிப்பெண் {route['max_risk_on_route']}.{warn} "
                f"எந்த வழியும் முழுமையாகப் பாதுகாப்பானது என உறுதி செய்ய முடியாது.")
        else:
            base["reply_text"] = (
                f"Lowest-risk route from {assessed[from_id]['name']} to "
                f"{dest['name']}: {' → '.join(route['names'])}. About "
                f"{route['distance_km']} km, highest risk on the route "
                f"{route['max_risk_on_route']}.{warn} No route can be "
                f"guaranteed completely safe — follow official advisories.")
        return base

    if intent == "safe_point":
        from .db import SAFE_POINTS
        best = _nearest_safe_point(zone_id, scenario, extra_hazards,
                                   safe_points or SAFE_POINTS)
        base["safe_point"] = best
        base["actions"].append({"type": "show_safe_point", "zone_id": zone_id})
        if not best:
            base["reply_text"] = (
                "அருகில் பாதுகாப்பான இடம் கிடைக்கவில்லை." if lang == "ta"
                else "I could not find a reachable safe point nearby.")
            return base
        if lang == "ta":
            base["reply_text"] = (
                f"{ZONE_TAMIL.get(zone_id)}க்கு அருகில் சிறந்த பாதுகாப்பான இடம்: "
                f"{best['name']} ({best['type']}, {best['capacity']}), "
                f"{ZONE_TAMIL.get(best['zone_id'], best['zone_name'])} பகுதியில். "
                f"சுமார் {best['distance_km']} கி.மீ. வழி: "
                f"{' → '.join(best['route_names'])}. இது demo தகவல் — செல்வதற்கு முன் உறுதி செய்யுங்கள்.")
        else:
            base["reply_text"] = (
                f"Best nearby safe point from {seg['name']}: {best['name']} "
                f"({best['type']}, {best['capacity']}) in {best['zone_name']}, "
                f"about {best['distance_km']} km via "
                f"{' → '.join(best['route_names'])}. This is demo data — "
                f"confirm before travelling.")
        return base

    base["reply_text"] = EXAMPLES[lang][0]
    return base


# --- Spoken text -------------------------------------------------------
# Displayed Tamil replies stay in Tamil script. For speech, many devices
# (especially Windows Chrome) have NO Tamil TTS voice, so a ta-IN utterance
# fails silently. spoken_text therefore carries a template-generated
# Tanglish (romanised Tamil) version the frontend speaks with an en-IN
# voice only when no Tamil voice exists on the device. It is generated
# from the same structured fields as reply_text, never transliterated
# arbitrary text.
_PERSONA_TANGLISH_DATIVE = {
    "student": "maanavarkku", "elderly": "periyavarkku",
    "parent": "petror matrum kuzhandhaikku",
    "delivery": "delivery riderukku", "ambulance": "ambulancekku",
    "officer": "ward adhikarikkku",
}
_VERDICT_TANGLISH = {
    "SAFE": "paadhukaappaanadhu",
    "CAUTION": "echarikkai, avasiyam endraal mattum sellungal",
    "DO_NOT_GO": "poga vendam",
    "ACT": "nadavadikkai edukka vendum",
}


def _tanglish_spoken(r: dict) -> str:
    intent = r.get("intent")
    if intent == "sos":
        return ("Udanadi aabathu endraal 112 ku azhaikkavum. Piragu indha "
                "app il SOS pagudhiyil Send SOS azhuththavum. Naan innum "
                "edhayum anuppavillai.")
    if intent in ("help", "unknown"):
        return ("Vanakkam! Naan SafePaadhai kural udhaviyaalar. Ippadi "
                "kelungal: Velachery safe-a? Eppo kelambanum? Anna Nagar "
                "safe route sollu.")
    zone = (r.get("zone") or {}).get("name") or "Velachery"
    if intent == "route" and r.get("route", {}).get("ok"):
        route = r["route"]
        names = ", apram ".join(route["names"])
        return (f"Kuraindha aabathu vazhi: {names}. Sumaar "
                f"{route['distance_km']} kilometre, vazhiyil adhigapatcha "
                f"aabathu {route['max_risk_on_route']}. Endha vazhiyum "
                f"muzhumaiyaaga paadhukaappaanadhu endru urudhi seiya "
                f"mudiyaadhu.")
    if intent == "safe_point" and r.get("safe_point"):
        sp = r["safe_point"]
        return (f"{zone}kku arugil sirandha paadhukaappaana idam: "
                f"{sp['name']}, {sp['zone_name']} pagudhiyil. Sumaar "
                f"{sp['distance_km']} kilometre. Idhu demo thagaval, "
                f"selvadharku mun urudhi seiyungal.")
    who = _PERSONA_TANGLISH_DATIVE.get(r.get("persona"), "ungalukku")
    verdict = _VERDICT_TANGLISH.get(r.get("verdict"), "")
    sim = (f"Idhu plus {_fmt(r['extra_rain_mm'])} millimeter koodudhal "
           f"mazhaikkaana simulation, neradi thagaval alla. "
           if r.get("extra_rain_mm") else "")
    state, mins = r.get("leave_now_state"), r.get("countdown_minutes")
    if state == "DO_NOT_GO":
        cd = "Erkanave ungal varambai thaandivittadhu, ippo poga vendam."
    elif state == "SAFE_WINDOW":
        cd = ("Adutha moonru mani nerathil ungal varambai thaandaadhu "
              "endru madhippidappadugiradhu.")
    elif state == "ACT_ON_QUEUE":
        cd = "Nadavadikkai varisaiyai paarungal."
    elif mins is not None:
        cd = f"Sumaar {mins} nimidangalukkul kelambungal."
    else:
        cd = ""
    limit = r.get("safe_limit_cm")
    limit_txt = f"Ungal varambu sumaar {limit} centimeter. " if limit else ""
    return (f"{sim}{zone}: {who} {verdict}. Thanneer ippo sumaar "
            f"{_fmt(r.get('current_depth_cm'))} centimeter, arubadhu "
            f"nimidangalil {_fmt(r.get('forecast_60_min_cm'))} centimeter "
            f"aagalaam. {limit_txt}{cd} Idhu madhippeedu mattume, urudhi "
            f"alla. Adhikaarappoorva echarikkaigalai pinpatrungal.")


def answer_query(text: str, lang: str = "en", persona: str = "student",
                 scenario: dict | None = None, extra_hazards=None,
                 safe_points=None, current_zone: str | None = None) -> dict:
    """Answer + spoken_text/spoken_lang for browser text-to-speech.

    English: spoken_text is the reply, spoken_lang en-IN. Tamil:
    spoken_text is a Tanglish fallback to speak with an en-IN voice when
    the device has no Tamil voice (frontend prefers reply_text with a
    real ta-IN voice when one exists).
    """
    result = _answer_query_impl(text, lang, persona, scenario,
                                extra_hazards, safe_points, current_zone)
    if result.get("reply_lang") == "ta":
        result["spoken_text"] = _tanglish_spoken(result)
        result["spoken_lang"] = "en-IN"
        result["spoken_note"] = ("Tanglish fallback for devices without a "
                                 "Tamil TTS voice; displayed reply stays "
                                 "in Tamil script.")
    else:
        result["spoken_text"] = result.get("reply_text", "")
        result["spoken_lang"] = "en-IN"
    return result
