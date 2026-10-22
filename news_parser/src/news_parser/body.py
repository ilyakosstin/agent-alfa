"""Стадия 5 — body: чанки без LLM, факты и числа качественной LLM (SPEC §9)."""
from __future__ import annotations

import re
from dataclasses import dataclass
import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .llm import LlmClient, LlmError, Prompt, sanitize
from .logging_setup import get_logger
from .settings import BodyCfg
from .textnorm import n_tokens, normalize

log = get_logger(__name__)

_SENT = re.compile(r"(?<=[.!?…])\s+(?=[\"«(]?[A-ZА-ЯЁ0-9])")


@dataclass
class Chunk:
    idx: int
    text: str
    n_tokens: int


def split_sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text.strip()) if s]


def _split_long(par: str, max_t: int, counter: str) -> list[str]:
    """Абзац длиннее максимума — по предложениям; сверхдлинное предложение — по словам."""
    if n_tokens(par, counter) <= max_t:
        return [par]
    pieces, cur = [], ""
    units = []
    for s in split_sentences(par):
        if n_tokens(s, counter) <= max_t:
            units.append(s)
        else:
            words, buf = s.split(), ""
            for w in words:
                if buf and n_tokens(buf + " " + w, counter) > max_t:
                    units.append(buf)
                    buf = w
                else:
                    buf = (buf + " " + w).strip()
            if buf:
                units.append(buf)
    for u in units:
        if cur and n_tokens(cur + " " + u, counter) > max_t:
            pieces.append(cur)
            cur = u
        else:
            cur = (cur + " " + u).strip()
    if cur:
        pieces.append(cur)
    return pieces


def _overlap_tail(piece: str, overlap_t: int, counter: str) -> str:
    if n_tokens(piece, counter) <= overlap_t:
        return piece
    tail = ""
    for s in reversed(split_sentences(piece)):
        cand = (s + " " + tail).strip()
        if n_tokens(cand, counter) > overlap_t:
            break
        tail = cand
    if tail:
        return tail
    words = piece.split()
    out: list[str] = []
    for w in reversed(words):
        if n_tokens(" ".join([w, *out]), counter) > overlap_t:
            break
        out.insert(0, w)
    return " ".join(out)


def make_chunks(paragraphs: list[str], cfg: BodyCfg) -> list[Chunk]:
    counter = cfg.token_counter
    max_t, min_t, ov_t = cfg.chunk_max_tokens, cfg.chunk_min_tokens, cfg.chunk_overlap_tokens
    pieces = [p for par in paragraphs if par.strip() for p in _split_long(par.strip(), max_t, counter)]
    chunks: list[Chunk] = []
    cur: list[str] = []
    has_new = False                  # в текущем чанке есть что-то кроме перекрытия

    def tokens(parts: list[str]) -> int:
        return n_tokens("\n\n".join(parts), counter)

    def emit() -> None:
        nonlocal cur, has_new
        text = "\n\n".join(cur)
        chunks.append(Chunk(len(chunks), text, n_tokens(text, counter)))
        tail = _overlap_tail(cur[-1], ov_t, counter) if ov_t > 0 else ""
        cur = [tail] if tail else []
        has_new = False

    for p in pieces:
        if has_new and tokens([*cur, p]) > max_t:
            # Мелкий хвост не отправляем отдельно, если превышение умеренное
            if tokens(cur) >= min_t or tokens([*cur, p]) > max_t * 1.5:
                emit()
                if cur and tokens([*cur, p]) > max_t:
                    cur = []
        cur.append(p)
        has_new = True
    if has_new:
        text = "\n\n".join(cur)
        chunks.append(Chunk(len(chunks), text, n_tokens(text, counter)))
    return chunks


# --- LLM: факты и числа ----------------------------------------------------

class BodyFact(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    quote: str
    chunk_idx: int = 0
    kind: Literal["fact", "forecast", "opinion"] = "fact"
    confidence: float | None = Field(None, ge=0, le=1)

    @field_validator("kind", mode="before")
    @classmethod
    def _kind(cls, v):
        v = str(v or "fact").lower().strip()
        return v if v in ("fact", "forecast", "opinion") else "fact"

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v):
        try:
            return None if v is None else min(1.0, max(0.0, float(v)))
        except (TypeError, ValueError):
            return None

    @field_validator("chunk_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0


class BodyNumber(BaseModel):
    model_config = ConfigDict(extra="ignore")
    metric: str
    value: float
    unit: str | None = None
    date: dt.date | None = None
    period: str | None = None
    quote: str
    chunk_idx: int = 0

    @field_validator("value", mode="before")
    @classmethod
    def _value(cls, v):
        if isinstance(v, str):
            v = v.replace(" ", "").replace(" ", "").replace(",", ".")
        return v

    @field_validator("date", mode="before")
    @classmethod
    def _date(cls, v):
        if not v:
            return None
        try:
            return dt.date.fromisoformat(str(v)[:10])
        except ValueError:
            return None

    @field_validator("unit", "period", mode="before")
    @classmethod
    def _opt_str(cls, v):
        return None if v in (None, "", "null") else str(v)

    @field_validator("chunk_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0


class BodyResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    facts: list[dict[str, Any]] = Field(default_factory=list)
    numbers: list[dict[str, Any]] = Field(default_factory=list)


def _locate(quote: str, idx: int, chunk_norms: list[str]) -> int | None:
    """Индекс чанка с цитатой: сначала указанный, затем остальные (исправление chunk_idx)."""
    q = normalize(quote)
    if not q:
        return None
    if 0 <= idx < len(chunk_norms) and q in chunk_norms[idx]:
        return idx
    for i, c in enumerate(chunk_norms):
        if q in c:
            return i
    return None


def verify(items: list[BaseModel], chunk_norms: list[str]) -> tuple[list[BaseModel], int]:
    kept, misses = [], 0
    for it in items:
        found = _locate(it.quote, it.chunk_idx, chunk_norms)
        if found is None:
            misses += 1
            continue
        it.chunk_idx = found
        kept.append(it)
    return kept, misses


def _parse_items(raw: list[dict], model: type[BaseModel]) -> list[BaseModel]:
    out = []
    for r in raw:
        try:
            out.append(model.model_validate(r))
        except Exception:
            continue          # одна битая запись не должна ронять всю статью
    return out


def extract_body(llm: LlmClient, prompt: Prompt, article: dict, header: dict, chunks: list[Chunk], cfg: BodyCfg,
                 role: str) -> tuple[list[BodyFact], list[BodyNumber], int, int]:
    """→ (факты, числа, всего цитат, промахов)."""
    chunk_norms = [normalize(c.text) for c in chunks]
    facts: list[BodyFact] = []
    numbers: list[BodyNumber] = []
    total = misses = 0
    def call(batch: list[Chunk]) -> list[BodyResult]:
        """Невалидный JSON на большой пачке (модель сбивается на длинном ответе) — делим пачку пополам."""
        try:
            return [llm.structured(
                "body", role, prompt, BodyResult, article_id=article.get("id"),
                title=sanitize(header.get("title") or article.get("title") or ""),
                summary=sanitize(header.get("summary") or ""),
                event_type=header.get("event_type") or "",
                source_name=article.get("source_name") or "",
                source_type=article.get("source_type") or "",
                published_at=str(article.get("published_at") or ""),
                chunks=[{"idx": c.idx, "text": sanitize(c.text)} for c in batch],
            )]
        except LlmError:
            if len(batch) == 1:
                raise
            mid = len(batch) // 2
            log.warning("body batch split", stage="body", article=article.get("id"), size=len(batch))
            return call(batch[:mid]) + call(batch[mid:])

    step = max(1, cfg.max_chunks_per_call)
    results = [r for start in range(0, len(chunks), step) for r in call(chunks[start:start + step])]
    for res in results:
        f = _parse_items(res.facts, BodyFact)
        n = _parse_items(res.numbers, BodyNumber)
        total += len(f) + len(n)
        f, m1 = verify(f, chunk_norms)
        n, m2 = verify(n, chunk_norms)
        misses += m1 + m2
        facts += f
        numbers += n
    if misses:
        log.warning("quote misses", stage="body", article=article.get("id"), misses=misses, total=total)
    return facts, numbers, total, misses
