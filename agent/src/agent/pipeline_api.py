"""REST панели для фонового конвейера (/api/pipeline/...): состояние, настройки, ход обработки (SSE), сюжеты по компаниям, уведомления, глубокий анализ."""
from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .config import Config
from .pipeline import STAGES, Pipeline
from .rating_hub import get_hub

from .roles import role_ids

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])
_pl: Pipeline | None = None


def init(cfg: Config, run_agent: Callable[..., dict], start_run: Callable[..., str], db_path=None) -> Pipeline:
    global _pl
    if _pl is not None:
        _pl.stop()
    _pl = Pipeline(cfg, get_hub(cfg), run_agent, start_run, db_path)
    return _pl


def pl() -> Pipeline:
    assert _pl is not None
    return _pl


class CycleIn(BaseModel):
    companies: list[str] | None = None
    stages: list[str] | None = None
    force: bool = False


class DeepIn(BaseModel):
    company_id: str
    item_ids: list[int] | None = None
    stub: bool | None = None
    role: str | None = None               # роль пользователя для промпта глубокого анализа; пусто — «Другая роль» (общий анализ)


class VisitIn(BaseModel):
    company_id: str


class ReadIn(BaseModel):
    ids: list[int] | None = None
    company_id: str | None = None


@router.post("/visit", status_code=202)
def visit(body: VisitIn):
    """Пользователь компании зашёл на сайт: чем больше заходов с момента запуска, тем раньше компания в очереди обработки."""
    return {"visits": pl().visit(body.company_id)}


@router.get("/status")
def status():
    return pl().status()


@router.get("/settings")
def settings():
    p = pl()
    return {"settings": p.settings().model_dump(), "defaults": p.cfg.pipeline.model_dump(), "stages": STAGES,
            "overridden": (p.dir / "settings.json").exists()}


@router.put("/settings")
def put_settings(body: dict[str, Any]):
    try:
        return {"settings": pl().update_settings(body).model_dump()}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001 — ошибки валидации pydantic
        raise HTTPException(422, str(e)) from e


@router.delete("/settings")
def reset_settings():
    return {"settings": pl().reset_settings().model_dump()}


@router.post("/run", status_code=202)
def run(body: CycleIn):
    p = pl()
    bad = [s for s in (body.stages or []) if s not in STAGES]
    if bad:
        raise HTTPException(422, f"неизвестные этапы: {', '.join(bad)}; доступны {', '.join(STAGES)}")
    try:
        return {"cycle_id": p.launch("manual", body.companies, body.stages, body.force)}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/cancel")
def cancel():
    return {"cancelled": pl().cancel()}


@router.post("/reset")
def reset():
    p = pl()
    if p.state == "running":
        raise HTTPException(409, "дождитесь окончания цикла или остановите его")
    p.db.reset()
    return {"ok": True}


@router.get("/cycles")
def cycles(limit: int = 30):
    return pl().cycles(limit)


@router.get("/events")
def events(after: int = 0, cycle: int | None = None, company: str | None = None, level: str | None = None, limit: int = 500, tail: bool = False):
    return pl().events(after, cycle, company, level, min(limit, 2000), tail)


@router.get("/events/stream")
async def events_stream(after: int = 0, level: str | None = None):
    """SSE: накопленные события с id > after и дальше новые (панель держит соединение открытым)."""
    p = pl()

    async def gen():
        i = after
        idle = 0
        while True:
            rows = await asyncio.to_thread(p.events, i, None, None, level, 200)
            for ev in rows:
                i = ev["id"]
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
            idle = 0 if rows else idle + 1
            if idle % 100 == 99:
                yield ": keepalive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/companies")
def companies():
    return pl().company_overview()


@router.get("/items")
def items(company: str | None = None, status: str | None = None, min_s: float = 0.0, limit: int = 200):
    return pl().items(company, status, min_s, min(limit, 500))


@router.get("/items/{item_id}")
def item(item_id: int):
    r = pl().item(item_id)
    if r is None:
        raise HTTPException(404, "сюжет не найден")
    return r


@router.get("/notifications")
def notifications(company: str | None = None, unread: bool = False, limit: int = 100):
    return pl().notifications(company, unread, limit)


@router.post("/notifications/read")
def read(body: ReadIn):
    return {"marked": pl().mark_read(body.ids, body.company_id)}


@router.post("/deep", status_code=202)
def deep(body: DeepIn):
    p = pl()
    if not (body.stub if body.stub is not None else not p.hub.llm_configured()) and not p.hub.llm_configured():
        raise HTTPException(409, "LLM не настроена (.env в корне) — включите режим заглушки")
    if body.role and body.role not in role_ids():
        raise HTTPException(422, "неизвестная роль")
    try:
        return p.deep(body.company_id, body.item_ids, body.stub, role=body.role)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
