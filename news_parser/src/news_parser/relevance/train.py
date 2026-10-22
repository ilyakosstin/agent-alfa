"""Обучение классификатора релевантности: 5-fold CV, порог под recall(business) ≥ target (SPEC §7.2)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from ..logging_setup import get_logger
from .classifier import RelevanceClassifier, clf_text, make_embedding_model, make_tfidf_pipeline

log = get_logger(__name__)


def load_dataset(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def pick_threshold(y: np.ndarray, p: np.ndarray, target_recall: float) -> float:
    """Максимальный порог p(business), при котором recall класса business на CV ≥ target."""
    pos = np.sort(p[y == 1])
    if len(pos) == 0:
        return 0.5
    # Отбросить не больше (1 - target) доли позитивов: порог = вероятность на этой позиции
    k = int(np.floor(len(pos) * (1 - target_recall)))
    return float(pos[k]) if k < len(pos) else float(pos[-1])


def metrics(y: np.ndarray, pred: np.ndarray) -> dict:
    p, r, f, s = precision_recall_fscore_support(y, pred, labels=[1, 0], zero_division=0)
    return {name: {"precision": round(float(p[i]), 4), "recall": round(float(r[i]), 4), "f1": round(float(f[i]), 4),
                   "support": int(s[i])} for i, name in enumerate(["business", "not_business"])}


def train(rows: list[dict], features: str, target_recall: float, embedder=None) -> tuple[RelevanceClassifier, dict]:
    rows = [r for r in rows if r.get("label") in ("business", "not_business")]
    y = np.array([1 if r["label"] == "business" else 0 for r in rows])
    if len(set(y)) < 2:
        raise ValueError("dataset must contain both classes")
    texts = [clf_text(r.get("title"), r.get("lead")) for r in rows]
    if features == "tfidf":
        X, model = texts, make_tfidf_pipeline()
    else:
        vecs = embedder.embed(texts, kind="query", stage="train") if embedder else None
        if vecs is None:
            raise RuntimeError("embeddings are unavailable; use relevance.features: tfidf")
        X, model = np.asarray(vecs), make_embedding_model()
    n_splits = min(5, int(min(np.bincount(y))))
    if n_splits < 2:
        raise ValueError("need at least 2 examples of each class")
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    proba = cross_val_predict(model, X, y, cv=cv, method="predict_proba")[:, 1]
    threshold = pick_threshold(y, proba, target_recall)
    pred = (proba >= threshold).astype(int)
    m = {
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "features": features,
        "embedding_model": embedder.model_name if (features == "embedding" and embedder) else None,
        "dataset_size": len(rows),
        "class_counts": {"business": int(y.sum()), "not_business": int(len(y) - y.sum())},
        "cv_folds": n_splits,
        "target_recall": target_recall,
        "drop_threshold": round(threshold, 4),
        "cv_at_threshold": metrics(y, pred),
        "cv_at_0_5": metrics(y, (proba >= 0.5).astype(int)),
        "dropped_share_cv": round(float(1 - pred.mean()), 4),
    }
    model.fit(X, y)
    clf = RelevanceClassifier(model, threshold, features, m["embedding_model"])
    return clf, m
