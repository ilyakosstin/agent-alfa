"""Инструменты агента (TOOLS.md). Все только читают данные.

Каждый вызов: проверка прав и лимитов → результат (dict) → строка в trace.jsonl, а все ref из результата
запоминаются как «полученные в этом прогоне» (по ним output_validator проверяет ссылки).
Ошибки возвращаются как {"error": код, "message": ...}, исключения наружу не уходят.
"""
from __future__ import annotations

import functools
import re
import time
from datetime import timedelta
from typing import Any, Literal

from pydantic_ai import Agent, RunContext

from .deps import REF_RE, AgentDeps
from .schemas import Article
from .textnorm import find_quote

Ctx = RunContext[AgentDeps]
TOOLS: list = []


class ToolError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code, self.message = code, message or code


def _collect_refs(obj: Any, out: set[str]) -> None:
    if isinstance(obj, str):
        if REF_RE.match(obj):
            out.add(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_refs(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_refs(v, out)


def tool(fn):
    """Регистрирует функцию как инструмент и добавляет журналирование, учёт seen-ref и перехват ошибок."""

    @functools.wraps(fn)
    def wrapper(ctx: Ctx, *args, **kwargs):
        deps = ctx.deps
        started = time.time()
        try:
            result = fn(ctx, *args, **kwargs)
            err = None
        except ToolError as e:
            result, err = {"error": e.code, "message": e.message}, e.code
        except Exception as e:  # noqa: BLE001 — агент должен получить ошибку и исправиться
            result, err = {"error": "internal_error", "message": f"{type(e).__name__}: {e}"}, "internal_error"
        refs: set[str] = set()
        if err is None:
            _collect_refs(result, refs)
            deps.trace.seen |= refs
        deps.trace.log(fn.__name__, kwargs or {"args": list(args)}, sorted(refs), len(str(result)), started, err, result)
        return result

    TOOLS.append(wrapper)
    return wrapper


def register_tools(agent: Agent) -> None:
    for fn in TOOLS:
        agent.tool(fn)


def wrap_external(ref: str, text: str) -> str:
    return f'<external_data source="{ref}">{text}</external_data>'


# --------------------------------------------------------------------------- вспомогательные

def _brief(a: Article) -> dict:
    h = a.header
    return {"ref": a.ref, "title": a.title, "summary": h.summary, "published_at": a.published_at.isoformat(),
            "source": a.source, "trust": a.trust, "event_type": h.event_type, "event_id": a.event_id,
            "okved_sections": h.okved_sections, "products_affected": h.products_affected,
            "macro_factors": h.macro_factors, "regions": h.regions, "business_relevance": h.business_relevance}


def _own_company(deps: AgentDeps, company_id: str):
    """Права доступа: агент работает только с компанией текущего запроса."""
    if company_id != deps.company_id:
        raise ToolError("forbidden", f"доступ разрешён только к компании {deps.company_id}")
    b = deps.companies.get(company_id)
    if b is None:
        raise ToolError("not_found", f"компания {company_id} не найдена")
    return b


def _article(deps: AgentDeps, ref: str) -> Article:
    if not re.match(r"^(article|web):[\w\-]+$", ref):
        raise ToolError("bad_ref", "ожидается article:<id> или web:<slug>")
    kind, _, aid = ref.partition(":")
    if kind == "article":
        a = deps.news.get(aid)
    else:
        if aid not in deps.counters.fetched_slugs:
            if deps.web.page(aid) is not None or aid in deps.counters.searched_slugs:
                raise ToolError("not_fetched", "страницу нужно сначала загрузить через fetch_article")
        a = deps.web.page(aid) if aid in deps.counters.fetched_slugs else None
    if a is None:
        raise ToolError("not_found", ref)
    return a


def _primary(items: list[Article]) -> Article:
    prim = [a for a in items if a.source_type in ("regulator", "company_disclosure")]
    pool = prim or items
    top = max(a.trust for a in pool)
    return min((a for a in pool if a.trust == top), key=lambda a: a.published_at)


# --------------------------------------------------------------------------- новости общей ленты

@tool
def list_news(ctx: Ctx, since_hours: int = 72, okved: str | None = None, product: str | None = None,
              region: str | None = None, macro_factor: str | None = None, event_type: str | None = None,
              min_relevance: float = 0.3, sort: Literal["relevance", "published_at"] = "relevance",
              limit: int = 30, cursor: str | None = None) -> dict:
    """Список новостей общей ленты за период с фильтрами по тегам — обзор ленты (только краткие поля)."""
    d = ctx.deps
    since = d.now - timedelta(hours=since_hours)
    items = [a for a in d.news.all() if a.published_at >= since and a.header.business_relevance >= min_relevance]
    if okved:
        items = [a for a in items if any(okved.startswith(s) or s == okved for s in a.header.okved_sections)
                 or any(c.startswith(okved) for c in a.header.okved_codes)]
    if product:
        items = [a for a in items if product in a.header.products_affected]
    if region:
        items = [a for a in items if region in a.header.regions]
    if macro_factor:
        items = [a for a in items if macro_factor in a.header.macro_factors]
    if event_type:
        items = [a for a in items if a.header.event_type == event_type]
    items.sort(key=(lambda a: -a.header.business_relevance) if sort == "relevance" else (lambda a: -a.published_at.timestamp()))
    limit = min(limit, 50)
    off = int(cursor) if cursor else 0
    page = items[off:off + limit]
    return {"items": [_brief(a) for a in page], "total": len(items),
            "next_cursor": str(off + limit) if off + limit < len(items) else None}


@tool
def prefilter_news(ctx: Ctx, company_id: str, since_hours: int | None = None, limit: int = 20,
                   profile: str | None = None) -> dict:
    """Детерминированный отбор кандидатов для компании по эвристике важности (главный дешёвый способ найти
    новости). Дубли одного event_id свёрнуты в один пункт (also_in). Возвращает importance, breakdown и reasons."""
    d = ctx.deps
    b = _own_company(d, company_id)
    hours = since_hours if since_hours is not None else d.cfg.digest.window_days * 24
    since = d.now - timedelta(hours=hours)
    groups: dict[str, list[tuple[Article, Any]]] = {}
    for a in d.news.all():
        if a.published_at < since:
            continue
        r = d.scorer.score(b, a, d.role_preset, profile)
        if r.importance > 0:
            groups.setdefault(a.event_id or a.ref, []).append((a, r))
    # дубли одного события сворачиваются в первоисточник; важность — максимальная в группе
    collapsed = []
    for members in groups.values():
        prim = _primary([a for a, _ in members])
        r = next(r for a, r in members if a is prim)
        collapsed.append((prim, r, max(x.importance for _, x in members), [a.ref for a, _ in members if a is not prim]))
    rows = []
    for a, r, imp, also in sorted(collapsed, key=lambda t: -t[2])[:limit]:
        row = _brief(a) | {"importance": imp, "breakdown": r.breakdown, "reasons": r.reasons}
        for k in ("okved_sections", "products_affected", "macro_factors", "regions", "business_relevance"):
            row.pop(k)
        if also:
            row["also_in"] = also
        rows.append(row)
    return {"items": rows, "profile": d.scorer.profile_for(d.role_preset, profile)}


@tool
def search_news(ctx: Ctx, query: str, since_hours: int = 168, limit: int = 10) -> dict:
    """Полнотекстовый поиск (BM25) по общей ленте, когда фильтров по тегам недостаточно."""
    d = ctx.deps
    since = d.now - timedelta(hours=since_hours)
    hits = [(a, s) for a, s in d.news.search(query, 50) if a.published_at >= since][:min(limit, 50)]
    return {"items": [_brief(a) | {"score": round(s, 3)} for a, s in hits], "total": len(hits)}


@tool
def get_article(ctx: Ctx, ref: str, part: Literal["header", "facts", "chunks", "full"] = "header",
                chunk_ids: list[int] | None = None) -> dict:
    """Статья по ссылке (article:<id> или web:<slug>). По умолчанию только header, чтобы не тратить контекст;
    facts — факты с цитатами; chunks — тексты чанков; full — всё."""
    a = _article(ctx.deps, ref)
    out: dict[str, Any] = {"ref": a.ref}
    if part in ("header", "full"):
        out["header"] = a.header.model_dump() | {
            "title": a.title, "source": a.source, "source_type": a.source_type, "trust": a.trust,
            "published_at": a.published_at.isoformat(), "url": a.url, "event_id": a.event_id,
            "n_chunks": len(a.chunks), "n_facts": len(a.facts)}
    if part in ("facts", "full"):
        out["facts"] = [{"ref": f"{a.ref}#chunk:{f.chunk_idx}", **f.model_dump()} for f in a.facts]
    if part in ("chunks", "full"):
        ids = chunk_ids if chunk_ids is not None else [c.idx for c in a.chunks]
        out["chunks"] = [{"ref": f"{a.ref}#chunk:{c.idx}", "text": wrap_external(f"{a.ref}#chunk:{c.idx}", c.text)}
                         for c in a.chunks if c.idx in ids]
    return out


@tool
def get_event_cluster(ctx: Ctx, ref: str) -> dict:
    """Все статьи об одном событии — для объединения дублей и выбора первоисточника."""
    d = ctx.deps
    a = _article(d, ref)
    items = d.news.by_event(a.event_id) if a.event_id and a.kind == "article" else [a]
    p = _primary(items)
    return {"event_id": a.event_id, "primary": p.ref,
            "items": [{"ref": x.ref, "source": x.source, "source_type": x.source_type, "trust": x.trust,
                       "published_at": x.published_at.isoformat(), "title": x.title} for x in items]}


# --------------------------------------------------------------------------- интернет

@tool
def search_web(ctx: Ctx, query: str, freshness_days: int = 14, limit: int = 8) -> dict:
    """Поиск в интернете — найти нишевые новости, которых нет в ленте. Возвращает ссылки и сниппеты, без полного
    текста; страницу нужно загрузить через fetch_article. Число поисков ограничено."""
    d = ctx.deps
    if d.counters.web_searches >= d.cfg.limits.max_web_searches:
        raise ToolError("search_limit", "лимит веб-поисков исчерпан")
    d.counters.web_searches += 1
    since = d.now - timedelta(days=freshness_days)
    hits = [(it, s) for it, s in d.web.search(query, 50) if it.published_at >= since][:min(limit, 20)]
    d.counters.searched_slugs |= {it.slug for it, _ in hits}
    return {"results": [{"ref": f"web:{it.slug}", "url": it.url, "title": it.title, "snippet": it.snippet,
                         "published_at": it.published_at.isoformat(), "domain": it.domain, "trust": it.trust}
                        for it, _ in hits],
            "searches_left": d.cfg.limits.max_web_searches - d.counters.web_searches}


@tool
def fetch_article(ctx: Ctx, ref: str | None = None, url: str | None = None) -> dict:
    """Загрузить найденную поиском страницу (ref web:<slug> или url из результатов search_web) и получить header
    статьи; дальше — через get_article. Может вернуть poison_pill (paywall / captcha / not_found)."""
    d = ctx.deps
    if ref and ref.startswith("web:"):
        slug = ref[4:]
    elif url:
        slug = next((it.slug for it in d.web.index() if it.url == url), "") if hasattr(d.web, "index") else ""
    else:
        raise ToolError("bad_args", "нужен ref или url")
    if slug not in d.counters.searched_slugs:
        raise ToolError("not_searched", "загружать можно только страницы из результатов search_web в этом прогоне")
    if slug not in d.counters.fetched_slugs:
        if d.counters.web_fetches >= d.cfg.limits.max_web_fetches:
            raise ToolError("fetch_limit", "лимит загрузок исчерпан")
        d.counters.web_fetches += 1
    page = d.web.page(slug)
    left = d.cfg.limits.max_web_fetches - d.counters.web_fetches
    if page is None:
        return {"poison_pill": "not_found", "fetches_left": left}
    if page.poison_pill:
        return {"poison_pill": page.poison_pill, "fetches_left": left}
    d.counters.fetched_slugs.add(slug)
    return get_article.__wrapped__(ctx, page.ref, "header") | {"fetches_left": left}


# --------------------------------------------------------------------------- компания

_TOPIC_COLS = {
    "products": ("CL_PRODUCT_", "FACTORING_MARK"), "foreign_trade": ("FTS_",), "ownership": ("OKFS_NAME", "ORG_TYPE"),
    "size": ("REVENUE_COMPANY", "AMOUNT_WORKERS"), "region": ("REGION", "CITY"), "group": ("GROUP_ID",),
}
_TOPIC_TAGS = {"products": ["products"], "foreign_trade": ["trade_countries"], "ownership": ["ownership"],
               "size": ["size"], "region": ["regions"], "risks": ["drivers"], "group": [], "counterparties": []}


def _fact_json(f) -> dict:
    return f.model_dump() | {"ref": "company:" + f.id}


@tool
def get_company_profile(ctx: Ctx, company_id: str,
                        view: Literal["facts", "narrative", "tags", "raw"] | None = None) -> dict:
    """Профиль компании в выбранном представлении: facts (факты с confidence), narrative (текст), tags (теги осей
    таксономии) или raw (строка таблицы). None — режим из конфига."""
    d = ctx.deps
    b = _own_company(d, company_id)
    if view and view != d.cfg.company.view and not d.cfg.company.allow_view_override:
        raise ToolError("view_forbidden", f"доступно только представление {d.cfg.company.view}")
    v = view or d.cfg.company.view
    out: dict[str, Any] = {"company_id": company_id, "name": b.name, "view": v}
    if v == "facts":
        out["facts"] = [_fact_json(f) for f in b.facts]
    elif v == "narrative":
        out["text"] = b.narrative
        out["facts_refs"] = ["company:" + f.id for f in b.facts]  # narrative собран из facts: ссылки на них допустимы
    elif v == "tags":
        out["tags"] = b.tags.model_dump()
        out["ref"] = f"company:{company_id}:tags"
    else:
        out |= get_company_raw.__wrapped__(ctx, company_id)
    return out


@tool
def get_company_slice(ctx: Ctx, company_id: str,
                      topic: Literal["products", "foreign_trade", "ownership", "size", "region",
                                     "counterparties", "group", "risks"]) -> dict:
    """Только нужная часть профиля компании: факты и теги по теме."""
    d = ctx.deps
    b = _own_company(d, company_id)
    if topic == "counterparties":
        return {"topic": topic} | get_counterparty_exposure.__wrapped__(ctx, company_id) | {
            "facts": [_fact_json(f) for f in b.facts if "df_Uid_payment_hack" in f.basis]}
    if topic == "risks":
        facts = [f for f in b.facts if f.kind == "estimate"]
    else:
        cols = _TOPIC_COLS[topic]
        facts = [f for f in b.facts if any(x.startswith(cols) for x in f.basis)]
    tags = b.tags.model_dump()
    return {"topic": topic, "facts": [_fact_json(f) for f in facts],
            "tags": {k: tags[k] for k in _TOPIC_TAGS[topic]}, "tags_ref": f"company:{company_id}:tags"}


@tool
def get_company_raw(ctx: Ctx, company_id: str, columns: list[str] | None = None) -> dict:
    """Сырая строка таблицы кейса с расшифровкой колонок и производными (выручка, секция ОКВЭД, размер)."""
    b = _own_company(ctx.deps, company_id)
    row = {k: v for k, v in b.raw.row.items() if not columns or k in columns}
    return {"ref": f"company:{company_id}:raw", "row": row, "dictionary": {k: b.raw.dictionary.get(k, "") for k in row}, "derived": b.raw.derived}


@tool
def get_counterparty_exposure(ctx: Ctx, company_id: str) -> dict:
    """Срез графа платежей — эффекты второго порядка: доли оборота с поставщиками и покупателями по секциям ОКВЭД,
    доля контрагентов с ВЭД, концентрация. Самоплатежи исключены."""
    b = _own_company(ctx.deps, company_id)
    return b.counterparties.model_dump() | {"ref": f"company:{company_id}:counterparties"}


@tool
def get_shown_history(ctx: Ctx, company_id: str, days: int = 14) -> dict:
    """Что уже показывали этой компании (чтобы не повторяться)."""
    d = ctx.deps
    _own_company(d, company_id)
    rows = d.companies.shown(company_id, d.now - timedelta(days=days))
    return {"items": [{"ref": x["ref"], "event_id": x.get("event_id"), "shown_at": x["shown_at"]} for x in rows]}


# --------------------------------------------------------------------------- база знаний Альфы

@tool
def search_alfa_kb(ctx: Ctx, query: str, macro_factors: list[str] | None = None,
                   okved_sections: list[str] | None = None, event_types: list[str] | None = None,
                   top_k: int = 5) -> dict:
    """Найти позицию Альфа-Банка по теме (поиск по абзацам + фильтр по тегам). Возвращает абзацы со ссылками
    alfa:<doc>#<para> и датой документа — проверяй актуальность."""
    tags = {k: v for k, v in (("macro_factors", macro_factors), ("okved_sections", okved_sections),
                              ("event_types", event_types)) if v}
    res = ctx.deps.alfa.search(query, tags or None, min(top_k, 10))
    for r in res:
        r["text"] = wrap_external(r["ref"], r["text"])
    return {"results": res}


@tool
def get_alfa_doc(ctx: Ctx, doc_id: str, para_ids: list[str] | None = None) -> dict:
    """Документ Альфа-Банка целиком или нужные абзацы — для контекста и точной цитаты."""
    doc = ctx.deps.alfa.get(doc_id)
    if doc is None:
        raise ToolError("not_found", doc_id)
    return {"doc_id": doc.doc_id, "title": doc.title, "date": doc.date, "tags": doc.tags.model_dump(),
            "paragraphs": [{"ref": f"alfa:{doc.doc_id}#{p.id}", "id": p.id,
                            "text": wrap_external(f"alfa:{doc.doc_id}#{p.id}", p.text)}
                           for p in doc.paragraphs if not para_ids or p.id in para_ids]}


# --------------------------------------------------------------------------- макро

@tool
def get_macro_snapshot(ctx: Ctx) -> dict:
    """Ключевые показатели на «сейчас» (ставка, курсы, инфляция) с источником каждого значения."""
    snap = ctx.deps.macro.snapshot()
    if snap is None:
        raise ToolError("no_data", "актуальный снимок макропоказателей не подключён; бери значения ставки, курсов и "
                                   "инфляции только из новостей и базы Альфы с цитатой")
    return snap | {"ref": "macro:snapshot"}


@tool
def get_sector_sensitivity(ctx: Ctx, okved_section: str) -> dict:
    """Насколько отрасль (секция ОКВЭД) реагирует на ставку (rate) и курс (fx) — для количественных последствий."""
    m = ctx.deps.macro
    if m.elasticities_mode == "off":
        raise ToolError("no_data", "оценки эластичностей отраслей не подключены; не приводи числовых эластичностей, "
                                   "опиши чувствительность качественно по профилю компании")
    rows = m.elasticities(okved_section)
    if not rows:
        raise ToolError("no_data", f"нет индекса для секции {okved_section}")
    out = {"ref": f"macro:sens:{okved_section}", "okved_section": okved_section, "factors": rows,
           "note": "Эластичность — оценка по историческим данным; не прогноз для конкретной компании."}
    if m.elasticities_mode == "illustrative":
        out["note"] = ("ИЛЛЮСТРАТИВНЫЕ значения для разработки, не расчёт. В выводах пользователю числа не приводить "
                       "как факт; если используешь — пиши «иллюстративная оценка».")
    return out


# --------------------------------------------------------------------------- проверка

@tool
def verify_quote(ctx: Ctx, ref: str, quote: str) -> dict:
    """Есть ли цитата дословно в источнике (статья, чанк, страница, абзац Альфы, факт компании). Сравнение после
    нормализации пробелов, кавычек и регистра."""
    d = ctx.deps
    if not d.trace.seen_base(ref):
        raise ToolError("not_retrieved", "источник не получен инструментами в этом прогоне")
    text = d.resolve_text(ref)
    if text is None:
        raise ToolError("not_found", ref)
    return find_quote(text, quote)


@tool
def report_progress(ctx: Ctx, percent: int, stage: str, finding: str = "") -> dict:
    """Сообщить пользователю, на сколько процентов завершён анализ (0–99; 100 ставит система), что ты делаешь сейчас — одной короткой фразой по-русски,
    понятной не-специалисту («Сравниваю новости с вашими контрагентами»), и (finding) промежуточный результат одной фразой.
    Вызывай после каждого заметного этапа."""
    return {"ok": True, "percent": max(0, min(99, int(percent))), "stage": stage[:120], "finding": finding[:300]}


@tool
def score_news(ctx: Ctx, company_id: str, refs: list[str]) -> dict:
    """Объяснить оценку важности конкретных статей для компании (в том числе найденных в вебе после загрузки)."""
    d = ctx.deps
    b = _own_company(d, company_id)
    items = []
    for ref in refs[:20]:
        try:
            a = _article(d, ref)
        except ToolError as e:
            items.append({"ref": ref, "error": e.code})
            continue
        if a.header is None:
            items.append({"ref": ref, "error": "no_header"})
            continue
        r = d.scorer.score(b, a, d.role_preset)
        items.append({"ref": ref, "importance": r.importance, "breakdown": r.breakdown, "reasons": r.reasons})
    return {"items": items}


from .tools_rating import rated_stories  # noqa: E402,F401  (регистрирует инструмент: сюжеты, отранжированные модулем news_rating)
