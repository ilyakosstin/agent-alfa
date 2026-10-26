"""Инструмент агента rated_stories: сюжеты, отранжированные под компанию модулем ../news_rating (теги, векторы факторов риска, инсайты).

Читает готовые оценки из runs/rating/<набор>/ (их строит конвейер в дашборде или CLI news_rating). Если оценок нет, но есть сюжеты и анкета
компании, считает предварительную оценку без LLM (помечает degraded). Числа не придумываются: все значения — из таблиц шкал и формул модуля."""
from __future__ import annotations

from typing import Any

from .rating_hub import get_hub
from .rating_scores import service as _svc_for
from .tools import Ctx, ToolError, _own_company, tool


def _item(svc, s, r) -> dict[str, Any]:
    drivers = [{"factor": d["factor"], "name": d["name"], "shock_level": d["shock_level"], "dep_level": d["dep_level"],
                "applicability": d.get("applicability"), "direction": d.get("direction"),
                "why": d.get("llm_why") or d.get("shock_why") or "", "company_basis": d.get("dep_why", [])[:2], "quote": d.get("shock_quote", "")}
               for d in r.drivers[:3]]
    return {"story_id": s.story_id, "title": s.title, "lead": s.lead, "tier": r.tier, "S": r.S, "S_pre": r.S_pre, "direction": r.direction,
            "direction_note": r.direction_note, "channels": r.channels, "freshness": r.freshness, "rank": r.rank,
            "certainty": s.certainty.get("label"), "n_outlets": s.n_outlets, "event_type": s.event_type,
            "drivers": drivers, "tags_matched": [m["audience"] for m in r.tags.get("matched", []) if m["clause_score"] > 0][:3],
            "insights": [{"content": i["content"], "grade": i.get("grade"), "action": i.get("action", ""), "conditions": i.get("conditions", "")}
                         for i in r.insights if (i.get("grade") or 0) >= 2][:3],
            "article_refs": [f"article:{a.article_id}" for a in s.articles][:6], "last_updated": s.last_updated.isoformat(),
            "flags": r.trace.get("flags", []), "llm_checked": r.llm.get("called", False)}


@tool
def rated_stories(ctx: Ctx, company_id: str, limit: int = 8, tiers: list[str] | None = None) -> dict:
    """Сюжеты (события из нескольких статей), отранжированные под компанию по тегам, векторам факторов риска и инсайтам.

    Главный источник кандидатов для дайджеста. tier: critical (всегда важно) | shown (стоит показать) | below_floor. По умолчанию critical+shown.
    Для каждого сюжета: S (0..1), канал-разложение (R_factor — факторы риска × зависимость компании, R_tag — теги, R_ins — инсайты),
    ведущие факторы с обоснованием по профилю, метка direction (угроза/возможность/смешанно/нейтрально — от ИИ-проверки пары), применимые инсайты
    с действием и ссылки article_refs на статьи сюжета (первая — главная). Статьи читай через get_article по этим ссылкам."""
    d = ctx.deps
    _own_company(d, company_id)
    if not d.cfg.rating.enabled:
        raise ToolError("disabled", "рейтинг сюжетов отключён (config.yaml: rating.enabled)")
    ds, svc = _svc_for(d.cfg)
    prof = svc.store.get_profile(company_id)
    degraded = False
    if prof is None:
        ans = get_hub(d.cfg).answers(ds).get(company_id)
        if ans is None:
            raise ToolError("no_profile", f"для {company_id} нет анкеты рейтинга (заполните анкету компании в панели: Компании → компания → Анкета)")
        prof, degraded = svc.onboard(company_id, ans["answers"], ans["name"]), True
    results = svc.store.list_results(company_id)
    if not results:
        if not [s for s in svc.store.stories.list_stories() if s.analyzed_version]:
            raise ToolError("no_rating_data", f"сюжетов ещё нет (набор «{ds}»): запустите конвейер рейтинга в дашборде (Рейтинг → Конвейер) "
                                              f"или `python -m news_rating`")
        results, degraded = svc.rate_company(company_id, use_llm=False), True
    want = set(tiers or ["critical", "shown"])
    stories = {s.story_id: s for s in svc.store.stories.list_stories()}
    sel = [r for r in sorted(results, key=lambda x: (-x.rank, -x.S)) if r.tier in want and r.story_id in stories][: max(1, min(limit, 20))]
    return {"company_id": company_id, "dataset": ds, "degraded": degraded,
            "note": ("оценка без ИИ-проверки пары (LLM недоступна): S — предварительная, direction не определён" if degraded else
                     "S рассчитана по формуле модуля; direction и применимость инсайтов — ИИ-проверка пары «сюжет × компания»"),
            "thresholds": svc.res.scoring["thresholds"], "total_rated": len(results),
            "tiers": {t: sum(1 for r in results if r.tier == t) for t in ("critical", "shown", "below_floor", "below_pre")},
            "items": [_item(svc, stories[r.story_id], r) for r in sel]}
