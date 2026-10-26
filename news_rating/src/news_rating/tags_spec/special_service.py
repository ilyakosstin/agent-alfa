"""SPECIAL: создание, переиспользование (дедуп §6.4), выводимые фиксированные теги (§6.5)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .dict import TagDict
from .embed import TagEmbedder, top_k_cosine
from .entail import EntailScorer
from .normalize import NormResult, normalize_special
from .models import SpecialRecord

REJECT_REASONS = {
    "has_digits": "содержит цифры",
    "word_count": "число слов вне диапазона 2-7",
    "finite_verb": "содержит глагол в личной форме",
    "negation": "содержит отрицание",
}


@dataclass
class RejectedSpecial:
    text: str
    reason: str
    reason_text: str


class SpecialService:
    """Единое хранилище SPECIAL для компаний и новостей (SPEC §6.3-6.5)."""

    def __init__(self, tagdict: TagDict, embedder: TagEmbedder, entail: EntailScorer, *, tau_dup: float = 0.9, tau_impl: float = 0.8):
        self.tagdict = tagdict
        self.embedder = embedder
        self.entail = entail
        self.tau_dup = tau_dup
        self.tau_impl = tau_impl
        self.records: dict[str, SpecialRecord] = {}
        self._by_norm: dict[str, str] = {}
        self.log: list[RejectedSpecial] = []
        self._tag_matrix: np.ndarray | None = None
        self._tag_codes: list[str] = []

    # --- словарь тегов как матрица для поиска кандидатов (§6.5 шаг 1) -----------------------------------
    def _tag_embedding_matrix(self) -> tuple[np.ndarray, list[str]]:
        if self._tag_matrix is None:
            codes = [c for c, t in self.tagdict.by_code.items() if t.embedding is not None]
            mat = np.stack([self.tagdict.by_code[c].embedding for c in codes]).astype(np.float32) if codes else np.zeros((0, 768), np.float32)
            self._tag_matrix, self._tag_codes = mat, codes
        return self._tag_matrix, self._tag_codes

    def _special_matrix(self) -> tuple[np.ndarray, list[str]]:
        ids = [r.id for r in self.records.values() if r.embedding is not None]
        mat = np.stack([self.records[i].embedding for i in ids]).astype(np.float32) if ids else np.zeros((0, 768), np.float32)
        return mat, ids

    def _model_versions(self) -> dict[str, str]:
        return {"embedder": self.embedder.name, "entail": self.entail.name}

    # --- §6.5: выводимые фиксированные теги ----------------------------------------------------------
    def compute_implied(self, norm_text: str, vec: np.ndarray, k: int = 10) -> list[tuple[str, float]]:
        mat, codes = self._tag_embedding_matrix()
        cands = top_k_cosine(vec, mat, codes, k)
        if not cands:
            return []
        pairs = [(norm_text, self.tagdict.by_code[c].description) for c, _ in cands]
        scores = self.entail.scores(pairs)
        return [(c, ent) for (c, _), (ent, _con) in zip(cands, scores) if ent >= self.tau_impl]

    # --- §6.4: переиспользование (дедуп) -------------------------------------------------------------
    def get_or_create(self, raw_text: str, origin: str, k_dup: int = 5) -> tuple[SpecialRecord | None, NormResult]:
        norm = normalize_special(raw_text)
        if not norm.ok:
            self.log.append(RejectedSpecial(raw_text, norm.reason or "unknown", REJECT_REASONS.get(norm.reason or "", norm.reason or "")))
            return None, norm

        # шаг 1: точное совпадение
        existing_id = self._by_norm.get(norm.norm_text)
        if existing_id:
            rec = self.records[existing_id]
            rec.usage_count += 1
            return rec, norm

        vec = self.embedder.embed_one(norm.norm_text)

        # шаг 2-3: эмбеддинг, k ближайших, взаимное P_ent >= tau_dup
        mat, ids = self._special_matrix()
        if mat.shape[0] > 0:
            cands = top_k_cosine(vec, mat, ids, k_dup)
            fwd = self.entail.scores([(norm.norm_text, self.records[cid].norm_text) for cid, _ in cands])
            bwd = self.entail.scores([(self.records[cid].norm_text, norm.norm_text) for cid, _ in cands])
            best_id, best_val = None, -1.0
            for (cid, _), (ent_new_x, _), (ent_x_new, _) in zip(cands, fwd, bwd):
                if ent_new_x >= self.tau_dup and ent_x_new >= self.tau_dup:
                    val = min(ent_new_x, ent_x_new)
                    if val > best_val:
                        best_val, best_id = val, cid
            if best_id:
                rec = self.records[best_id]
                rec.usage_count += 1
                return rec, norm

        # шаг 4: новый SPECIAL
        implied = self.compute_implied(norm.norm_text, vec)
        new_id = "sp_" + hashlib.sha256(norm.norm_text.encode("utf-8")).hexdigest()[:16]
        rec = SpecialRecord(id=new_id, norm_text=norm.norm_text, embedding=vec.tolist(), implied=implied,
                            origin=origin, usage_count=1, model_versions=self._model_versions())
        self.records[new_id] = rec
        self._by_norm[norm.norm_text] = new_id
        return rec, norm

    # --- персистентность -------------------------------------------------------------------------------
    def save(self, path: str | Path) -> None:
        doc = {"records": [r.model_dump() for r in self.records.values()],
               "log": [{"text": x.text, "reason": x.reason} for x in self.log]}
        Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")

    def load(self, path: str | Path) -> None:
        p = Path(path)
        if not p.exists():
            return
        doc = json.loads(p.read_text("utf-8"))
        for r in doc.get("records", []):
            rec = SpecialRecord(**r)
            self.records[rec.id] = rec
            self._by_norm[rec.norm_text] = rec.id
