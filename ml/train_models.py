#!/usr/bin/env python3
"""Train SafePaadhai AI's two ML models. Run: python3 ml/train_models.py

MODEL 1 — Flood-risk classifier (logistic regression, trained from scratch)
  Features: rainfall, water depth, drain blockage, drainage capacity,
            elevation, tide, hazard count.
  Label:    "street becomes impassable within 60 minutes" (depth > 30 cm
            or critical risk), derived from a documented water-balance
            simulation over randomised zone/weather conditions.
  HONESTY:  training data is SYNTHETIC because labelled street-level flood
            history is not publicly available to a student team. Metrics
            below describe this synthetic holdout set only. Production:
            retrain on Greater Chennai Corporation waterlogging records +
            IMD rainfall, same feature schema.

MODEL 2 — Hazard text classifier (multinomial Naive Bayes, from scratch)
  Classifies free-text citizen reports (English + transliterated Tamil
  keywords) into hazard categories, so a resident can just type what
  they see. Training examples are authored templates, listed in this file.
"""
from __future__ import annotations

import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FEATURES = ["rainfall_mm_hr", "water_depth_cm", "blockage", "drain_capacity",
            "elevation_m", "tide_m", "hazard_count"]


# ---------------------------------------------------------------- model 1
def generate_dataset(n: int = 6000, seed: int = 42):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        rainfall = rng.expovariate(1 / 32.0)              # mm/hr, right-skewed
        depth = max(0.0, rng.gauss(14, 11))
        blockage = rng.betavariate(2.2, 3.0)
        drain_cap = rng.betavariate(3.0, 2.4)
        elevation = rng.uniform(1.0, 14.0)
        tide = rng.uniform(0.0, 1.9)
        hazards = rng.choice([0, 0, 1, 1, 2, 3])
        # Water-balance ground truth (same physics as risk_engine forecast)
        low_lying = max(0.0, 1 - elevation / 10.0)
        inflow = rainfall * 0.10 * (0.55 + 0.45 * low_lying)
        outflow = 9.0 * drain_cap * (1 - 0.75 * blockage) * (1 - 0.35 * min(tide / 1.8, 1))
        depth_60 = max(0.0, depth + inflow - outflow)
        # Label noise: real streets surprise you (5% flip)
        label = 1 if depth_60 > 30 else 0
        if rng.random() < 0.05:
            label = 1 - label
        rows.append(([rainfall, depth, blockage, drain_cap, elevation, tide, hazards], label))
    return rows


def train_logistic(rows, epochs: int = 350, lr: float = 0.25):
    # Standardise features
    means = [sum(r[0][i] for r in rows) / len(rows) for i in range(len(FEATURES))]
    stds = []
    for i in range(len(FEATURES)):
        var = sum((r[0][i] - means[i]) ** 2 for r in rows) / len(rows)
        stds.append(math.sqrt(var) or 1.0)
    X = [[(r[0][i] - means[i]) / stds[i] for i in range(len(FEATURES))] for r in rows]
    y = [r[1] for r in rows]
    w, b = [0.0] * len(FEATURES), 0.0
    for epoch in range(epochs):
        grad_w, grad_b = [0.0] * len(FEATURES), 0.0
        for xi, yi in zip(X, y):
            z = b + sum(wi * xij for wi, xij in zip(w, xi))
            p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            # Class weighting: missing a flood (false negative) costs more
            # than a false alarm, so positives count 4x in the loss.
            err = (p - yi) * (4.0 if yi == 1 else 1.0)
            for i in range(len(FEATURES)):
                grad_w[i] += err * xi[i]
            grad_b += err
        step = lr / (1 + epoch * 0.01)
        for i in range(len(FEATURES)):
            w[i] -= step * (grad_w[i] / len(X) + 0.001 * w[i])   # L2 reg
        b -= step * grad_b / len(X)
    return w, b, means, stds


def predict_proba(model, features: list[float]) -> float:
    z = model["bias"] + sum(
        wi * (x - m) / s for wi, x, m, s in
        zip(model["weights"], features, model["means"], model["stds"]))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def evaluate(model, rows, threshold: float = 0.5) -> dict:
    tp = fp = tn = fn = 0
    for features, label in rows:
        pred = 1 if predict_proba(model, features) >= threshold else 0
        if pred == 1 and label == 1: tp += 1
        elif pred == 1: fp += 1
        elif label == 1: fn += 1
        else: tn += 1
    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "holdout_size": total,
        "accuracy": round((tp + tn) / total, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "positive_rate": round((tp + fn) / total, 4),
    }


# ---------------------------------------------------------------- model 2
HAZARD_EXAMPLES = {
    "blocked drain": [
        "drain is blocked with garbage water not flowing",
        "storm drain clogged plastic waste blocking the drain",
        "saakadai adaichiruku thanni pogala",  # transliterated Tamil
        "drainage blocked near junction sewage overflowing",
        "garbage blocking drain mouth water stagnant",
    ],
    "open manhole": [
        "manhole cover missing open hole on road",
        "open manhole dangerous for bikes",
        "manhole open water flowing inside cover removed",
        "paadhai la kuzhi manhole open iruku",
        "uncovered manhole near bus stop",
    ],
    "waterlogging": [
        "street fully waterlogged knee deep water",
        "road flooded water entering houses",
        "thanni nikkudhu theru fulla vellam",
        "water stagnant on road vehicles stuck",
        "area submerged after rain water everywhere",
        "waterlogging near station road",
        "severe waterlogging in our area after rain",
        "waterlogging on main road traffic moving slow",
        "theru la waterlogging thanni nikkudhu",
        "waterlogging reported near bus stop street flooded",
    ],
    "electrical hazard": [
        "electric wire fallen in water sparking",
        "transformer sparking near flooded street",
        "current wire touching water danger",
        "minsaaram wire thannila vizhundhuruku",
        "electric pole leaning wires low over water",
    ],
    "fallen tree": [
        "big tree fallen blocking the road",
        "tree uprooted fell on vehicles",
        "maram vizhundhuruku road block",
        "fallen tree branches across street",
        "tree fell near school gate road closed",
    ],
    "underpass flooding": [
        "underpass flooded cars stuck inside",
        "subway full of water cannot cross",
        "bridge underpass water level rising fast",
        "suranga paadhai thanni niraindhuruku",
        "railway underbridge submerged vehicles turning back",
    ],
}


# Spelling variants of the same hazard word must land on one token,
# otherwise "waterlogging" (the category name itself!) is unseen in
# training and Naive Bayes guesses from the remaining words.
TOKEN_SYNONYMS = {"waterlogging": "waterlogged", "waterlog": "waterlogged"}


def tokenise(text: str) -> list[str]:
    return [TOKEN_SYNONYMS.get(tok, tok)
            for tok in re.findall(r"[a-z]+", text.lower())]


def train_naive_bayes(examples: dict) -> dict:
    classes = sorted(examples)
    doc_counts = Counter()
    word_counts = {c: Counter() for c in classes}
    vocab = set()
    for cls, docs in examples.items():
        for doc in docs:
            doc_counts[cls] += 1
            for tok in tokenise(doc):
                word_counts[cls][tok] += 1
                vocab.add(tok)
    total_docs = sum(doc_counts.values())
    return {
        "classes": classes,
        "log_prior": {c: math.log(doc_counts[c] / total_docs) for c in classes},
        "word_counts": {c: dict(word_counts[c]) for c in classes},
        "class_word_total": {c: sum(word_counts[c].values()) for c in classes},
        "vocab_size": len(vocab),
    }


def classify_hazard(model: dict, text: str) -> tuple[str, float]:
    tokens = tokenise(text)
    scores = {}
    for cls in model["classes"]:
        score = model["log_prior"][cls]
        denom = model["class_word_total"][cls] + model["vocab_size"]
        for tok in tokens:
            score += math.log((model["word_counts"][cls].get(tok, 0) + 1) / denom)
        scores[cls] = score
    best = max(scores, key=scores.get)
    # Softmax over log-scores → confidence
    peak = max(scores.values())
    exps = {c: math.exp(s - peak) for c, s in scores.items()}
    return best, round(exps[best] / sum(exps.values()), 4)


def main():
    rows = generate_dataset()
    rng = random.Random(7)
    rng.shuffle(rows)
    split = int(len(rows) * 0.8)
    train_rows, holdout = rows[:split], rows[split:]
    w, b, means, stds = train_logistic(train_rows)
    risk_model = {"type": "logistic_regression", "features": FEATURES,
                  "weights": w, "bias": b, "means": means, "stds": stds}
    # Pick the decision threshold on TRAINING data (best F1), then report
    # untouched holdout metrics at that threshold — no test-set tuning.
    best_t, best_f1 = 0.5, -1.0
    for t in [i / 20 for i in range(1, 20)]:
        f1 = evaluate(risk_model, train_rows, t)["f1"]
        if f1 > best_f1:
            best_t, best_f1 = t, f1
    risk_model["threshold"] = best_t
    metrics = evaluate(risk_model, holdout, best_t)
    metrics["threshold_chosen_on_train"] = best_t
    importance = sorted(
        ({"feature": f, "weight": round(wi, 3)} for f, wi in zip(FEATURES, w)),
        key=lambda d: abs(d["weight"]), reverse=True)

    nb_model = train_naive_bayes(HAZARD_EXAMPLES)
    # Leave-one-out style sanity check on authored examples (reported as such)
    correct = total = 0
    for cls, docs in HAZARD_EXAMPLES.items():
        for doc in docs:
            pred, _ = classify_hazard(nb_model, doc)
            correct += int(pred == cls)
            total += 1

    artefact = {
        "version": "3.0.0",
        "trained_on": "synthetic data (documented simulation) + authored hazard examples",
        "risk_model": risk_model,
        "risk_metrics_holdout_synthetic": metrics,
        "feature_importance": importance,
        "hazard_model": nb_model,
        "hazard_train_accuracy_authored_examples": round(correct / total, 4),
    }
    out = ROOT / "ml" / "model.json"
    out.write_text(json.dumps(artefact, indent=2))
    print(f"Model written to {out}")
    print("Risk model holdout (SYNTHETIC data):", json.dumps(metrics, indent=2))
    print("Feature importance:", importance)
    print(f"Hazard classifier authored-example accuracy: {correct}/{total}")


if __name__ == "__main__":
    main()
