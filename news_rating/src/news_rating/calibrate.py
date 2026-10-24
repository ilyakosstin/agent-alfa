"""Подбор порогов SPECIAL для эмбеддера по размеченным парам (SPEC §15.3)."""
from __future__ import annotations

import json
from pathlib import Path

from .embeddings import Embedder, cosine


def calibrate_special(embedder: Embedder, pairs: list[dict], min_precision_lo: float = 0.9, min_gap: float = 0.1) -> dict:
    texts = [t for p in pairs for t in (p["special"], p["text"])]
    vecs = embedder.embed(texts)
    if vecs is None:
        return {"error": "эмбеддер недоступен"}
    scored = sorted(((cosine(vecs[2 * i], vecs[2 * i + 1]), p["label"]) for i, p in enumerate(pairs)), reverse=True)

    def prec_rec(t: float) -> tuple[float, float]:
        sel = [l for c, l in scored if c >= t]
        tp = sum(sel)
        pos = sum(l for _, l in scored)
        return (tp / len(sel) if sel else 1.0), (tp / pos if pos else 0.0)

    cands = sorted({round(c, 3) for c, _ in scored}, reverse=False)
    lo = next((t for t in cands if prec_rec(t)[0] >= min_precision_lo), cands[-1])
    hi = next((t for t in cands if t >= lo + min_gap and prec_rec(t)[0] >= 0.97), max(cands[-1], lo + min_gap))
    return {"embedder": embedder.name, "lo": round(lo, 3), "hi": round(hi, 3), "precision_lo": round(prec_rec(lo)[0], 3), "recall_lo": round(prec_rec(lo)[1], 3),
            "precision_hi": round(prec_rec(hi)[0], 3), "recall_hi": round(prec_rec(hi)[1], 3), "n": len(pairs)}
