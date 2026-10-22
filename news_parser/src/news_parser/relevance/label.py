"""Сбор и LLM-разметка датасета релевантности (SPEC §7.2, команда label-relevance)."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..llm import BudgetExhausted, LlmClient, LlmError, Prompt, sanitize
from ..logging_setup import get_logger

log = get_logger(__name__)


class Label(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: Literal["business", "not_business"]
    reason: str = ""


def sample_articles(conn, n: int, max_source_share: float, seed: int = 42, exclude_urls: set[str] | None = None) -> list[dict]:
    """Статьи с текстом из разных источников (не больше max_source_share от одного) и по возможности разных рубрик."""
    rows = conn.execute(
        "SELECT a.id, a.url, a.source_id, a.title, a.rubric, a.text FROM articles a JOIN sources s ON s.id = a.source_id "
        "WHERE a.text IS NOT NULL AND s.type <> 'alfa_analytics' AND a.duplicate_of IS NULL"
    ).fetchall()
    exclude_urls = exclude_urls or set()
    rng = random.Random(seed)
    by_source: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["url"] not in exclude_urls:
            by_source[r["source_id"]].append(r)
    cap = max(1, int(n * max_source_share))
    for items in by_source.values():
        # Перемешать, затем развести по рубрикам, чтобы первыми шли разные
        rng.shuffle(items)
        seen: dict[str | None, int] = defaultdict(int)
        for it in items:
            it["_rank"] = seen[it["rubric"]]
            seen[it["rubric"]] += 1
        items.sort(key=lambda it: it["_rank"])
        del items[cap:]
    out: list[dict] = []
    while len(out) < n and any(by_source.values()):
        for src in list(by_source):
            if by_source[src] and len(out) < n:
                out.append(by_source[src].pop(0))
    return out


def label_articles(llm: LlmClient, prompt: Prompt, articles: list[dict], lead_chars: int, out_path: Path,
                   model_role: str = "fast") -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out_path.open("a", encoding="utf-8") as f:
        for a in articles:
            lead = (a["text"] or "")[:lead_chars]
            try:
                res = llm.structured("label", model_role, prompt, Label, article_id=a["id"],
                                     title=sanitize(a["title"] or ""), lead=sanitize(lead))
            except BudgetExhausted:
                log.warning("llm budget exhausted", stage="label")
                break
            except LlmError as e:
                log.warning("labeling failed", stage="label", article=a["id"], error=str(e)[:200])
                continue
            rec = {"url": a["url"], "source_id": a["source_id"], "title": a["title"], "lead": lead,
                   "label": res.label, "reason": res.reason, "labeled_by": llm.settings.model_id(model_role)}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return n
