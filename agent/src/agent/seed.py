"""Готовые данные для демо: теги компаний по новой системе, оценки и первичный анализ новостей, посчитанные заранее.

`agent/seed/seed.tar.gz` лежит в репозитории; при первом запуске (нет runs/pipeline/pipeline.db) распаковывается в runs/, поэтому
пользователь сразу видит готовую аналитику мок-компаний, не дожидаясь первого цикла обработки. Свежий цикл дополняет её новыми сюжетами.

Подготовка (в работающем контейнере, после цикла обработки):  python -m agent.seed export  →  runs/seed.tar.gz → agent/seed/seed.tar.gz
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tarfile
from pathlib import Path

from .config import ROOT, Config, load_config
from .log import log

SEED = ROOT / "seed" / "seed.tar.gz"
SOURCES = "seed_sources.json"
RATING_KEEP = ("profiles", "results", "llm_cache")        # профили компаний (из них считаются теги новой системы), оценки пар, кэш ответов LLM


def apply(cfg: Config) -> bool:
    """Распаковать заготовку, если фоновая обработка ещё ничего не считала. Возвращает True, если распаковала."""
    runs = cfg.runs_dir
    if (runs / "pipeline" / "pipeline.db").exists() or not SEED.exists():
        return False
    runs.mkdir(parents=True, exist_ok=True)
    with tarfile.open(SEED) as tar:
        tar.extractall(runs, filter="data")
    log.info("распакована заготовка готовой аналитики: %s", SEED)
    return True


def sources(cfg: Config) -> dict:
    p = cfg.runs_dir / SOURCES
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def export(cfg: Config, out: Path) -> dict:
    from .agent import make_news, now_for
    runs = cfg.runs_dir
    db = sqlite3.connect(runs / "pipeline" / "pipeline.db")
    db.row_factory = sqlite3.Row
    items = db.execute("SELECT quick_run_id q, deep_run_id d, quick, deep FROM items WHERE quick IS NOT NULL").fetchall()
    run_ids = sorted({r[k] for r in items for k in ("q", "d") if r[k]})
    refs: set[str] = set()
    for r in items:
        for blob in (r["quick"], r["deep"]):
            if blob:
                refs |= {s for s in json.loads(blob).get("sources", [])}
    news = make_news(cfg, now_for(cfg))
    found = {}
    for ref in sorted(refs):
        kind, _, rid = ref.partition(":")
        a = news.get(rid) if kind == "article" else None
        if a:
            found[ref] = {"ref": ref, "title": a.title, "source": a.source, "source_type": a.source_type, "url": a.url,
                          "published_at": a.published_at.isoformat()}
    (runs / SOURCES).write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    with tarfile.open(out, "w:gz") as tar:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        tar.add(runs / "pipeline" / "pipeline.db", "pipeline/pipeline.db")
        for name in RATING_KEEP:
            p = runs / "rating" / "parser" / name
            if p.exists():
                tar.add(p, f"rating/parser/{name}")
        for run in run_ids:
            if (runs / run).is_dir():
                tar.add(runs / run, run)
        tar.add(runs / SOURCES, SOURCES)
    return {"runs": len(run_ids), "sources": len(found), "items": len(items), "file": str(out), "mb": round(out.stat().st_size / 1e6, 1)}


def recards(cfg: Config) -> dict:
    """Пересчитать карточки (иконка, тезис, подсказка) у готовых анализов дешёвой моделью: по одному вызову на компанию."""
    from .agent import make_model
    from .cardmeta import make_cards
    from .schemas import Insight
    db = sqlite3.connect(cfg.runs_dir / "pipeline" / "pipeline.db", timeout=60)
    db.row_factory = sqlite3.Row
    helper = make_model(cfg.models.helper)
    done = 0
    for cid in [r[0] for r in db.execute("SELECT DISTINCT company_id FROM items")]:
        rows = db.execute("SELECT id, quick, deep FROM items WHERE company_id=? AND quick IS NOT NULL", (cid,)).fetchall()
        for col in ("quick", "deep"):
            batch = [(r["id"], Insight.model_validate_json(r[col])) for r in rows if r[col]]
            for i in range(0, len(batch), 6):
                part = batch[i:i + 6]
                cards, usage = make_cards([x[1] for x in part], helper)
                for (iid, ins), card in zip(part, cards):
                    ins.card = card
                    db.execute(f"UPDATE items SET {col}=? WHERE id=?", (ins.model_dump_json(), iid))
                    done += 1
        db.commit()
    return {"cards": done}


if __name__ == "__main__":
    if sys.argv[1:2] == ["export"]:
        c = load_config()
        print(json.dumps(export(c, c.runs_dir / "seed.tar.gz"), ensure_ascii=False))
    elif sys.argv[1:2] == ["cards"]:
        print(json.dumps(recards(load_config()), ensure_ascii=False))
    else:
        print(__doc__)
