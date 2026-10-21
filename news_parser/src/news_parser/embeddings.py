"""Эмбеддинги (SPEC §8.4): provider api | local | none.

Если провайдер недоступен или размерность не совпадает с embeddings.dim — эмбеддинги отключаются до конца процесса
с warning, пайплайн продолжает работать (колонки embedding остаются NULL).
"""
from __future__ import annotations

import time

import numpy as np

from .llm.budget import BudgetExhausted, cost_rub
from .logging_setup import get_logger
from .settings import Settings

log = get_logger(__name__)


class Embedder:
    def __init__(self, settings: Settings, llm=None):
        self.settings = settings
        self.cfg = settings.cfg.embeddings
        self.llm = llm                        # LlmClient — для provider: api (журнал и бюджет)
        self.disabled_reason: str | None = None
        self._local = None
        if self.cfg.provider == "none":
            self.disabled_reason = "provider none"
        elif self.cfg.provider == "api" and not settings.env.llm_embedding_model:
            self.disabled_reason = "LLM_EMBEDDING_MODEL is not set"

    @property
    def enabled(self) -> bool:
        return self.disabled_reason is None

    @property
    def model_name(self) -> str:
        return self.settings.env.llm_embedding_model if self.cfg.provider == "api" else self.cfg.model

    def _disable(self, reason: str) -> None:
        if self.disabled_reason is None:
            log.warning("embeddings disabled", reason=reason)
        self.disabled_reason = reason

    def embed(self, texts: list[str], kind: str = "passage", stage: str = "embed",
              article_id: int | None = None) -> list[list[float]] | None:
        if not self.enabled or not texts:
            return None
        try:
            out: list[list[float]] = []
            bs = self.cfg.batch_size
            for i in range(0, len(texts), bs):
                batch = texts[i:i + bs]
                out += self._embed_api(batch, stage, article_id) if self.cfg.provider == "api" else self._embed_local(batch, kind)
        except BudgetExhausted:
            return None              # бюджет вернётся завтра — эмбеддинги не отключаем
        except Exception as e:
            self._disable(f"{type(e).__name__}: {e}")
            return None
        if out and len(out[0]) != self.cfg.dim:
            self._disable(f"dimension {len(out[0])} != embeddings.dim {self.cfg.dim}")
            return None
        return [_l2(v) for v in out]

    def embed_one(self, text: str, **kw) -> list[float] | None:
        res = self.embed([text], **kw)
        return res[0] if res else None

    def _embed_api(self, texts: list[str], stage: str, article_id: int | None) -> list[list[float]]:
        llm = self.llm
        llm.budget.check()
        t0 = time.monotonic()
        model = self.settings.env.llm_embedding_model
        try:
            resp = llm.api.embeddings.create(model=model, input=texts)
        except Exception as e:
            llm._log_call(stage, article_id, "embedding", model, "embeddings", 0, 0, 0.0,
                          int((time.monotonic() - t0) * 1000), False, str(e))
            raise
        tin = resp.usage.prompt_tokens if resp.usage else 0
        llm._log_call(stage, article_id, "embedding", model, "embeddings", tin, 0,
                      cost_rub(llm.cfg, "embedding", tin, 0), int((time.monotonic() - t0) * 1000), True, None)
        return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]

    def _embed_local(self, texts: list[str], kind: str) -> list[list[float]]:
        if self._local is None:
            from sentence_transformers import SentenceTransformer

            self._local = SentenceTransformer(self.cfg.model, device="cpu")
        prefix = "query: " if kind == "query" else "passage: "
        if "e5" not in self.cfg.model.lower():
            prefix = ""
        return self._local.encode([prefix + t for t in texts], normalize_embeddings=True).tolist()


def _l2(v: list[float]) -> list[float]:
    a = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(a))
    return (a / n).tolist() if n > 0 else a.tolist()
