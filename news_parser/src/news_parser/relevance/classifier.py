"""Классификатор «бизнес / не бизнес» по заголовку и лиду (SPEC §7.2).

Признаки: `tfidf` (символьные и словесные n-граммы, без внешних моделей) или `embedding` (§8.4).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline


def clf_text(title: str | None, lead: str | None) -> str:
    return f"{title or ''}\n{lead or ''}".strip()


def make_tfidf_pipeline() -> Pipeline:
    feats = FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True, max_features=50000)),
    ])
    return Pipeline([("feats", feats), ("lr", LogisticRegression(class_weight="balanced", max_iter=1000))])


def make_embedding_model() -> LogisticRegression:
    return LogisticRegression(class_weight="balanced", max_iter=1000)


@dataclass
class RelevanceClassifier:
    model: Any
    threshold: float
    features: str                 # tfidf | embedding
    embedding_model: str | None = None

    @classmethod
    def load(cls, path: Path) -> "RelevanceClassifier | None":
        if not path.is_file():
            return None
        d = joblib.load(path)
        return cls(d["model"], d["threshold"], d["features"], d.get("embedding_model"))

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": self.model, "threshold": self.threshold, "features": self.features,
                     "embedding_model": self.embedding_model}, path)

    def p_business(self, text: str, embedder=None) -> float | None:
        """Вероятность класса business; None — если нужные признаки посчитать нельзя."""
        if self.features == "tfidf":
            X = [text]
        else:
            vec = embedder.embed_one(text, kind="query", stage="filter") if embedder else None
            if vec is None:
                return None
            X = np.asarray([vec])
        classes = list(self.model.classes_)
        return float(self.model.predict_proba(X)[0][classes.index(1)])
