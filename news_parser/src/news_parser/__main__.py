"""CLI: `python -m news_parser <command>` (SPEC §10.3)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime

import yaml

from . import db
from .logging_setup import get_logger, setup_logging
from .settings import get_settings

log = get_logger("news_parser")


def _pipeline(conn, settings):
    from .pipeline import Pipeline

    return Pipeline(settings, conn)


def cmd_migrate(args, settings, conn):
    applied = db.migrate(conn, settings)
    print(json.dumps({"applied": applied}, ensure_ascii=False))


def cmd_seed_sources(args, settings, conn):
    sources = yaml.safe_load(settings.path("config/sources.yaml").read_text("utf-8")) or []
    for s in sources:
        db.upsert_source(conn, s)
    print(json.dumps({"sources": len(sources)}, ensure_ascii=False))


def cmd_run(args, settings, conn):
    _pipeline(conn, settings).run_forever()


def cmd_run_once(args, settings, conn):
    p = _pipeline(conn, settings)
    alfa = p.ingest_alfa()
    summary = p.tick(force_discovery=True, drain=True)
    print(json.dumps({"alfa": alfa, **summary}, ensure_ascii=False, indent=2))


def cmd_discover(args, settings, conn):
    from .discovery import DiscoveryContext, Source, discover
    from .http import Fetcher

    row = conn.execute("SELECT * FROM sources WHERE id = %s", (args.source,)).fetchone()
    if not row:
        sys.exit(f"unknown source {args.source}")
    src = Source.from_row(row)
    ctx = DiscoveryContext(Fetcher(settings.cfg.http), settings.cfg)
    res = discover(src, ctx)
    print(json.dumps({"method": res.method, "not_modified": res.not_modified, "errors": ctx.errors,
                      "extractor_config": src.extractor_config,
                      "links": [{"url": l.url, "title": l.title, "published_at": l.published_at, "rubric": l.rubric}
                                for l in res.links]}, ensure_ascii=False, indent=2, default=str))


def cmd_ingest_alfa(args, settings, conn):
    from pathlib import Path

    from . import alfa

    paths = [Path(p).resolve() for p in args.paths] if args.paths else None
    print(json.dumps(alfa.ingest(conn, settings, paths, replace=args.replace), ensure_ascii=False))


def cmd_process(args, settings, conn):
    status = _pipeline(conn, settings).process_article(args.article_id, args.from_stage)
    print(json.dumps({"article_id": args.article_id, "status": status}))


def cmd_reprocess(args, settings, conn):
    entry = {"fetch": "discovered", "extract": "fetched", "filter": "extracted", "header": "prefiltered",
             "body": "header_done"}[args.stage]
    # Статьи, которые уже прошли эту стадию (или упали на ней), откатываются в её входной статус
    later = {
        "fetch": ["fetched", "extracted", "prefiltered", "header_done", "body_done", "failed_fetch", "failed_extraction",
                  "failed_header", "failed_body", "filtered_out", "too_old", "duplicate_exact"],
        "extract": ["extracted", "prefiltered", "header_done", "body_done", "failed_extraction", "failed_header",
                    "failed_body", "filtered_out", "too_old", "duplicate_exact"],
        "filter": ["prefiltered", "header_done", "body_done", "filtered_out", "failed_header", "failed_body"],
        "header": ["header_done", "body_done", "failed_header", "failed_body"],
        "body": ["body_done", "failed_body"],
    }[args.stage]
    params: list = [entry, later]
    where = "status = ANY(%s)"
    if args.since:
        where += " AND coalesce(published_at, created_at) >= %s"
        params.append(datetime.fromisoformat(args.since))
    if args.source:
        where += " AND source_id = %s"
        params.append(args.source)
    if args.stage == "fetch":
        # аналитика Альфы не скачивается — для неё fetch/extract не перезапускаются
        where += " AND discovery_method IS DISTINCT FROM 'file'"
    cur = conn.execute(f"UPDATE articles SET status = %s, attempts = 0, error = NULL, updated_at = now() WHERE {where}",
                       params)
    print(json.dumps({"stage": args.stage, "reset": cur.rowcount}))


def cmd_label_relevance(args, settings, conn):
    from .llm import LlmClient, load_prompt
    from .relevance.label import label_articles, sample_articles
    from .relevance.train import load_dataset

    rcfg = settings.cfg.relevance
    out = settings.path(rcfg.dataset_path)
    done = {r["url"] for r in load_dataset(out)} if out.is_file() else set()
    n = args.n or rcfg.label_sample_size
    if not args.no_collect:
        # Набрать статьи без LLM-стадий: discovery + fetch + extract
        p = _pipeline(conn, settings)
        stages = p.cfg.pipeline.stages
        p.cfg.pipeline.stages = [s for s in stages if s in ("fetch", "extract")]
        p.tick(force_discovery=True, drain=True)
        p.cfg.pipeline.stages = stages
    arts = sample_articles(conn, max(0, n - len(done)), rcfg.label_max_source_share, exclude_urls=done)
    llm = LlmClient(settings, conn)
    labeled = label_articles(llm, load_prompt(settings.path("prompts"), "relevance_labeling"), arts,
                             rcfg.label_lead_chars, out)
    print(json.dumps({"already": len(done), "sampled": len(arts), "labeled": labeled, "dataset": str(out)}))


def cmd_train_relevance(args, settings, conn):
    from .embeddings import Embedder
    from .llm import LlmClient
    from .relevance.train import load_dataset, train

    rcfg = settings.cfg.relevance
    rows = load_dataset(settings.path(rcfg.dataset_path))
    embedder = Embedder(settings, LlmClient(settings, conn)) if rcfg.features == "embedding" else None
    clf, metrics = train(rows, rcfg.features, rcfg.target_recall, embedder)
    clf.save(settings.path(rcfg.classifier_path))
    mp = settings.path(rcfg.metrics_path)
    mp.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", "utf-8")
    log.info("relevance classifier trained", stage="train", threshold=metrics["drop_threshold"],
             recall_business=metrics["cv_at_threshold"]["business"]["recall"], size=metrics["dataset_size"])
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


def cmd_models(args, settings, conn):
    """Список моделей на LLM API — чтобы вписать точные id в .env."""
    from openai import OpenAI

    api = OpenAI(base_url=settings.env.llm_api_base_url, api_key=settings.env.llm_api_key)
    for m in api.models.list():
        print(m.id)


def cmd_cluster_events(args, settings, conn):
    from . import events

    fn = events.rebuild if args.rebuild else events.cluster_pending
    print(json.dumps(fn(conn, settings.cfg.events), ensure_ascii=False))


def cmd_stories(args, settings, conn):
    from . import stories
    from .llm import LlmClient

    llm = LlmClient(settings, conn)
    clustered = stories.cluster_pending(conn, settings, llm, args.limit) if settings.cfg.stories.clustering == "llm" else {}
    out = stories.sync_stories(conn, settings, llm, args.limit, force=args.force)
    print(json.dumps({"clustered": clustered, **out, "cost_rub": round(llm.run_cost, 4)}, ensure_ascii=False))


COMMANDS = {
    "migrate": (cmd_migrate, "применить SQL-миграции"),
    "seed-sources": (cmd_seed_sources, "загрузить config/sources.yaml в таблицу sources"),
    "run": (cmd_run, "главный цикл"),
    "run-once": (cmd_run_once, "один проход: аналитика + discovery всех источников + очередь до пустоты"),
    "discover": (cmd_discover, "только discovery для источника"),
    "ingest-alfa": (cmd_ingest_alfa, "загрузить Markdown аналитики Альфа-Банка"),
    "process": (cmd_process, "прогнать одну статью"),
    "reprocess": (cmd_reprocess, "перезапустить стадию для статей"),
    "label-relevance": (cmd_label_relevance, "собрать и разметить датасет релевантности"),
    "train-relevance": (cmd_train_relevance, "обучить классификатор релевантности"),
    "cluster-events": (cmd_cluster_events, "склеить статьи в события (--rebuild — пересобрать все)"),
    "stories": (cmd_stories, "сюжеты: карточка и анализ влияния для новых и изменившихся событий (LLM, ../news_rating)"),
    "models": (cmd_models, "показать id моделей на LLM API"),
}
NO_DB = {"models"}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="news_parser")
    sub = ap.add_subparsers(dest="command", required=True)
    parsers = {name: sub.add_parser(name, help=help_) for name, (_, help_) in COMMANDS.items()}
    parsers["discover"].add_argument("--source", required=True)
    parsers["ingest-alfa"].add_argument("paths", nargs="*", help="файлы .md (по умолчанию — alfa_analytics.dirs)")
    parsers["ingest-alfa"].add_argument("--replace", action="store_true", help="обновить изменившиеся материалы")
    parsers["process"].add_argument("--article-id", type=int, required=True)
    parsers["process"].add_argument("--from-stage", choices=["fetch", "extract", "filter", "header", "body"])
    parsers["reprocess"].add_argument("--stage", required=True, choices=["fetch", "extract", "filter", "header", "body"])
    parsers["reprocess"].add_argument("--since", help="YYYY-MM-DD")
    parsers["reprocess"].add_argument("--source")
    parsers["cluster-events"].add_argument("--rebuild", action="store_true")
    parsers["stories"].add_argument("--limit", type=int, default=200)
    parsers["stories"].add_argument("--force", action="store_true", help="пересобрать карточки и анализ всех событий")
    parsers["label-relevance"].add_argument("--n", type=int)
    parsers["label-relevance"].add_argument("--no-collect", action="store_true", help="не запускать discovery")
    args = ap.parse_args(argv)

    settings = get_settings()
    setup_logging(settings)
    fn = COMMANDS[args.command][0]
    if args.command in NO_DB:
        return fn(args, settings, None)
    with db.connect(settings) as conn:
        fn(args, settings, conn)


if __name__ == "__main__":
    main()
