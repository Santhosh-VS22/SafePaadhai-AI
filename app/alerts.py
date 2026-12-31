"""Multilingual, low-bandwidth alerts.

Design rule: an alert must work on a basic phone, in the language the
resident actually speaks, and must say WHAT to do — not just a colour.
Production delivery: Amazon SNS / Pinpoint (SMS), IVR voice, WhatsApp
and app push. Amazon Bedrock may draft wording, but templates below are
the approved fallback and official warnings always take precedence.
"""

TEMPLATES = {
    "en": {
        "CRITICAL": "🔴 FLOOD ALERT {name}: water may reach {depth} cm in 60 min. "
                    "Avoid this area and underpasses. Move vehicles/valuables to higher ground. "
                    "Follow official advisories. — SafePaadhai AI",
        "HIGH": "🟠 FLOOD WARNING {name}: water may reach {depth} cm in 60 min. "
                "Avoid low-lying streets; use the safe route in the app/SMS link. — SafePaadhai AI",
        "MODERATE": "🟡 FLOOD WATCH {name}: heavy rain may waterlog streets "
                    "(~{depth} cm in 60 min). Travel carefully. — SafePaadhai AI",
        "LOW": "🟢 {name}: no significant flood risk expected in the next hour. — SafePaadhai AI",
    },
    "ta": {
        "CRITICAL": "🔴 வெள்ள எச்சரிக்கை {name}: 60 நிமிடங்களில் நீர் {depth} செ.மீ. வரை உயரலாம். "
                    "இந்தப் பகுதி மற்றும் சுரங்கப் பாதைகளைத் தவிர்க்கவும். வாகனங்கள்/முக்கியப் பொருட்களை "
                    "உயரமான இடத்திற்கு மாற்றவும். அதிகாரப்பூர்வ அறிவிப்புகளைப் பின்பற்றவும். — SafePaadhai AI",
        "HIGH": "🟠 வெள்ள எச்சரிக்கை {name}: 60 நிமிடங்களில் நீர் {depth} செ.மீ. வரை உயரலாம். "
                "தாழ்வான தெருக்களைத் தவிர்த்து, பாதுகாப்பான வழியைப் பயன்படுத்தவும். — SafePaadhai AI",
        "MODERATE": "🟡 வெள்ளக் கண்காணிப்பு {name}: கனமழையால் தெருக்களில் நீர் தேங்கலாம் "
                    "(60 நிமிடங்களில் ~{depth} செ.மீ.). கவனமாகப் பயணம் செய்யவும். — SafePaadhai AI",
        "LOW": "🟢 {name}: அடுத்த ஒரு மணி நேரத்தில் குறிப்பிடத்தக்க வெள்ள அபாயம் இல்லை. — SafePaadhai AI",
    },
}


def make_alert(segment: dict, lang: str = "en") -> dict:
    lang = lang if lang in TEMPLATES else "en"
    text = TEMPLATES[lang][segment["risk_level"]].format(
        name=segment["name"], depth=segment["forecast"]["60_min_cm"])
    return {
        "segment_id": segment["id"],
        "name": segment["name"],
        "risk_level": segment["risk_level"],
        "risk_score": segment["risk_score"],
        "lang": lang,
        "message": text,
        "channels": ["app_push", "sms", "ivr"] if segment["risk_level"] in ("HIGH", "CRITICAL")
                    else ["app_push"],
    }


def alerts_for(assessed: list[dict], lang: str = "en", min_level: str = "MODERATE") -> list[dict]:
    order = {"LOW": 0, "MODERATE": 1, "HIGH": 2, "CRITICAL": 3}
    chosen = [s for s in assessed if order[s["risk_level"]] >= order[min_level]]
    return [make_alert(s, lang) for s in sorted(chosen, key=lambda s: -s["risk_score"])]
