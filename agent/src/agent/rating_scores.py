"""Чтение готовых оценок рейтинга (без инструментов агента): оценка сюжета для пункта дайджеста."""
from __future__ import annotations

from .config import Config
from .rating_hub import get_hub


def service(cfg: Config):
    ds = cfg.rating.tool_dataset
    return ds, get_hub(cfg).service(ds, llm="off")


def story_score_for_article(cfg: Config, company_id: str, article_id: str) -> tuple[float, str] | None:
    """Оценка S сюжета, в который входит статья (для итоговой важности пункта дайджеста). None — оценок нет."""
    if not cfg.rating.enabled:
        return None
    try:
        _, svc = service(cfg)
        sid = svc.store.stories.story_of_article(str(article_id))
        r = svc.store.get_result(company_id, sid) if sid else None
        return (r.S, sid) if r else None
    except Exception:  # noqa: BLE001 — рейтинг опционален
        return None
