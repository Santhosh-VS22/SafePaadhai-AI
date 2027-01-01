"""ML inference for SafePaadhai AI V3.

What is AI here, honestly:
1. Flood-risk classifier — logistic regression trained by
   ml/train_models.py on documented SYNTHETIC data. Output is a
   probability, always shown next to the explainable rule score.
2. Hazard text classifier — Naive Bayes over authored English /
   transliterated-Tamil examples. Classifies free-text citizen reports.
3. Optional LLM alert rewriter — only if SAFEPAADHAI_LLM_API_KEY and
   SAFEPAADHAI_LLM_ENDPOINT are set in the environment. Any failure
   falls back to approved templates. Keys are never hard-coded.

What is NOT AI: routing (Dijkstra), persona thresholds (rules),
action-queue ranking (formula), alerts (approved templates).
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent.parent / "ml" / "model.json"
# Below this, the classifier is guessing: callers must ask the user to
# confirm the hazard instead of silently saving the guess.
LOW_CONFIDENCE_THRESHOLD = 0.35
TOKEN_SYNONYMS = {"waterlogging": "waterlogged", "waterlog": "waterlogged"}
_model_cache: dict | None = None


def load_model() -> dict | None:
    global _model_cache
    if _model_cache is None:
        try:
            _model_cache = json.loads(MODEL_PATH.read_text())
        except (OSError, json.JSONDecodeError):
            _model_cache = {}
    return _model_cache or None


def predict_impassable(segment: dict, scenario: dict) -> dict:
    """Probability the street becomes impassable within ~60 minutes."""
    model = load_model()
    if not model:
        return {"available": False,
                "reason": "model.json missing — run: python3 ml/train_models.py"}
    rm = model["risk_model"]
    features = [
        float(scenario.get("rainfall_mm_hr", 38.0)),
        float(segment["water_depth_cm"]),
        float(segment.get("effective_blockage", segment["blockage"])),
        float(segment["drain_capacity"]),
        float(segment["elevation_m"]),
        float(scenario.get("tide_m", 0.9)),
        float(len(segment.get("hazards", []))),
    ]
    z = rm["bias"] + sum(w * (x - m) / s for w, x, m, s in
                         zip(rm["weights"], features, rm["means"], rm["stds"]))
    prob = 1 / (1 + math.exp(-max(-30, min(30, z))))
    return {
        "available": True,
        "probability_impassable_60min": round(prob, 4),
        "ml_alert": prob >= rm.get("threshold", 0.5),
        "threshold": rm.get("threshold", 0.5),
        "model_version": model.get("version"),
        "trained_on": model.get("trained_on"),
    }


def classify_hazard_text(text: str) -> dict:
    model = load_model()
    if not model:
        return {"available": False, "reason": "model.json missing"}
    nb = model["hazard_model"]
    tokens = [TOKEN_SYNONYMS.get(tok, tok)
              for tok in re.findall(r"[a-z]+", (text or "").lower())]
    if not tokens:
        return {"available": True, "hazard": None, "confidence": 0.0,
                "low_confidence": True, "needs_confirmation": True,
                "suggested_action": "choose the hazard manually",
                "reason": "no recognisable words"}
    scores = {}
    for cls in nb["classes"]:
        score = nb["log_prior"][cls]
        denom = nb["class_word_total"][cls] + nb["vocab_size"]
        for tok in tokens:
            score += math.log((nb["word_counts"][cls].get(tok, 0) + 1) / denom)
        scores[cls] = score
    best = max(scores, key=scores.get)
    peak = max(scores.values())
    exps = {c: math.exp(s - peak) for c, s in scores.items()}
    confidence = round(exps[best] / sum(exps.values()), 4)
    low = confidence < LOW_CONFIDENCE_THRESHOLD
    return {"available": True, "hazard": best, "confidence": confidence,
            "low_confidence": low, "needs_confirmation": low,
            "suggested_action": ("low confidence — please confirm the hazard "
                                 "manually before submitting" if low else
                                 "you can change it before submitting")}


def model_card() -> dict:
    model = load_model()
    if not model:
        return {"available": False}
    return {
        "available": True,
        "version": model.get("version"),
        "trained_on": model.get("trained_on"),
        "risk_model_type": model["risk_model"]["type"],
        "features": model["risk_model"]["features"],
        "feature_importance": model.get("feature_importance"),
        "holdout_metrics_synthetic": model.get("risk_metrics_holdout_synthetic"),
        "hazard_classifier": "multinomial Naive Bayes (authored examples)",
        "hazard_train_accuracy": model.get("hazard_train_accuracy_authored_examples"),
        "warning": "Metrics describe synthetic/authored data, not real-world flood accuracy.",
    }


def rewrite_alert_with_llm(template_text: str) -> dict:
    """Optional: polish an approved alert via an external LLM.

    Disabled unless env vars are set. On ANY failure returns the
    original template — an alert must never depend on a third party.
    """
    api_key = os.environ.get("SAFEPAADHAI_LLM_API_KEY")
    endpoint = os.environ.get("SAFEPAADHAI_LLM_ENDPOINT")
    if not api_key or not endpoint:
        return {"text": template_text, "source": "approved-template",
                "llm_used": False}
    try:
        payload = json.dumps({
            "model": os.environ.get("SAFEPAADHAI_LLM_MODEL", "default"),
            "messages": [
                {"role": "system", "content":
                 "Rewrite this flood alert in plain, calm language. "
                 "Keep every fact, place, number and instruction. Add nothing."},
                {"role": "user", "content": template_text}],
            "temperature": 0.2,
        }).encode()
        req = urllib.request.Request(
            endpoint, data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {api_key}"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read())
        text = data["choices"][0]["message"]["content"].strip()
        if not text or len(text) > 600:
            raise ValueError("implausible LLM output")
        return {"text": text, "source": "llm-rewrite-of-approved-template",
                "llm_used": True}
    except Exception as exc:  # failure handling: template always wins
        return {"text": template_text, "source": "approved-template-fallback",
                "llm_used": False, "llm_error": type(exc).__name__}
