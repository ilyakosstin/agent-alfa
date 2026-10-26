"""Зависимости агента, трасса вызовов и разрешение ссылок (ref → текст)."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import Config
from .log import log
from .repos.base import AlfaKB, CompanyRepo, MacroRepo, NewsRepo, WebSearch
from .scoring import Scorer

REF_RE = re.compile(r"^(article|web):[\w\-]+(#chunk:\d+)?$|^alfa:[\w\-]+#p\w+$|^company:[\w\-]+:[\w\-]+$|^macro:[\w:\-]+$")


_TEXT_KEYS = ("title", "text", "statement", "quote", "snippet", "summary")


def _snippets(obj: Any, out: list[str], n: int = 4) -> None:
    """Короткие тексты из результата инструмента — «с чем сейчас работает агент»."""
    if len(out) >= n:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _TEXT_KEYS and isinstance(v, str) and v.strip():
                t = re.sub(r"<[^>]+>", "", v).strip()
                if t and t not in out:
                    out.append(t[:160])
            else:
                _snippets(v, out, n)
    elif isinstance(obj, list):
        for v in obj:
            _snippets(v, out, n)


def _view(result: Any) -> dict:
    """Для ленты на сайте: snippets (кратко) и preview (полный текст результата, обрезан). В trace.jsonl не пишется."""
    if result is None:
        return {}
    sn: list[str] = []
    _snippets(result, sn)
    return {"snippets": sn, "preview": json.dumps(result, ensure_ascii=False, default=str)[:8000]}


class Trace:
    """trace.jsonl: каждый вызов инструмента; seen — все ref, которые инструменты отдали в этом прогоне."""

    def __init__(self, run_dir: Path | None):
        self.dir = run_dir
        self.seen: set[str] = set()
        self.records: list[dict] = []
        if run_dir:
            run_dir.mkdir(parents=True, exist_ok=True)

    def log(self, tool: str, args: dict, result_ids: list[str], size: int, started: float, error: str | None = None,
            result: Any = None):
        rec = {"ts": datetime.now().isoformat(timespec="seconds"), "tool": tool, "args": args,
               "duration_ms": int((time.time() - started) * 1000), "result_ids": result_ids, "result_size": size}
        if error:
            rec["error"] = error
        self.records.append(rec)
        log.info("tool %s %s → %d ref, %d симв., %d мс%s", tool, json.dumps(args, ensure_ascii=False, default=str)[:200],
                 len(result_ids), size, rec["duration_ms"], f" ОШИБКА {error}" if error else "",
                 extra={"kind": "tool", "data": rec | _view(result)})
        if self.dir:
            with (self.dir / "trace.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def seen_base(self, ref: str) -> bool:
        return ref in self.seen or ref.split("#")[0] in self.seen


@dataclass
class Counters:
    web_searches: int = 0
    web_fetches: int = 0
    fetched_slugs: set[str] = field(default_factory=set)      # загружено fetch_article
    searched_slugs: set[str] = field(default_factory=set)     # выдано search_web (можно загружать только их)
    output_retries: int = 0
    last_draft: Any = None                                    # последний ответ модели, дошедший до валидатора
    last_errors: list[str] = field(default_factory=list)      # чем он не прошёл проверку
    last_raw: str | None = None                               # сырые аргументы последнего final_result (даже битые)


@dataclass
class AgentDeps:
    news: NewsRepo
    web: WebSearch
    companies: CompanyRepo
    alfa: AlfaKB
    macro: MacroRepo
    scorer: Scorer
    cfg: Config
    now: datetime
    trace: Trace
    counters: Counters
    company_id: str
    user_role: str | None = None
    company_view: str = "facts"
    question: str | None = None
    role_preset: str | None = None    # пресет роли (профиль скоринга scoring.yaml), роль — ключ из базы компаний
    role_text: str = ""               # «название — чем занимается и что важно»: в промпт агента
    mode: str = "full"                # full — полный дайджест; quick — быстрый анализ фонового пайплайна (без возможностей и связей); deep — глубокий дайджест (с совокупным анализом overall)

    # ------------------------------------------------------------------ ссылки
    def article_by_ref(self, ref: str):
        kind, _, rest = ref.partition(":")
        aid = rest.split("#")[0]
        if kind == "article":
            return self.news.get(aid)
        if kind == "web":
            return self.web.page(aid) if aid in self.counters.fetched_slugs else None
        return None

    def resolve_text(self, ref: str) -> str | None:
        """Текст, на который указывает ref, для проверки цитат. None — ссылка не существует."""
        kind = ref.split(":")[0]
        if kind in ("article", "web"):
            a = self.article_by_ref(ref)
            if a is None:
                return None
            m = re.search(r"#chunk:(\d+)$", ref)
            if m:
                i = int(m.group(1))
                return a.chunks[i].text if i < len(a.chunks) else None
            return f"{a.title}\n{a.text}"
        if kind == "alfa":
            doc_id, _, pid = ref[5:].partition("#")
            d = self.alfa.get(doc_id)
            return next((p.text for p in d.paragraphs if p.id == pid), None) if d else None
        if kind == "company":
            _, cid, fid = ref.split(":", 2)
            b = self.companies.get(cid)
            if b and fid in ("tags", "raw", "counterparties"):
                part = {"tags": b.tags, "counterparties": b.counterparties, "raw": b.raw}[fid]
                return part.model_dump_json()
            f = next((x for x in b.facts if x.id == f"{cid}:{fid}" or x.id == fid), None) if b else None
            if f is None:
                return None
            return f"{f.statement} {f.value if f.value is not None else ''} {f.unit or ''}".strip()
        if kind == "macro":
            return json.dumps(self.macro.snapshot(), ensure_ascii=False)
        return None

    def ref_error(self, ref: str) -> str | None:
        """Почему ref недопустим, или None."""
        if not REF_RE.match(ref):
            return f"'{ref}': неверный формат ссылки"
        if ref.startswith("macro:"):
            return None if ref in self.trace.seen else f"'{ref}': инструмент макро-данных не вызывался"
        if ref.startswith(("alfa:", "company:")):
            if ref not in self.trace.seen:
                return f"'{ref}': не был получен инструментами в этом прогоне"
        elif not self.trace.seen_base(ref):
            return f"'{ref}': не был получен инструментами в этом прогоне"
        if self.resolve_text(ref) is None:
            return f"'{ref}': ссылка не существует"
        if ref.startswith("company:") and ref.split(":")[1] != self.company_id:
            return f"'{ref}': чужая компания"
        return None
