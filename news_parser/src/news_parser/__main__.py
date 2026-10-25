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
    from .source_classes import resolve

    sources = [resolve(s, settings) for s in yaml.safe_load(settings.path("config/sources.yaml").read_text("utf-8")) or []]
    for s in sources:
        db.upsert_source(conn, s)
    off = [s["id"] for s in sources if not s["enabled"]]
    print(json.dumps({"sources": len(sources), "disabled": off}, ensure_ascii=False))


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


def cmd_embed(args, settings, conn):
    """Досчитать эмбеддинги статей (заголовок + summary) и чанков, где их нет (после смены модели — `--all`)."""
    from .embeddings import Embedder

    emb = Embedder(settings)
    if not emb.enabled:
        sys.exit(f"embeddings disabled: {emb.disabled_reason}")
    cond = "" if args.all else " AND embedding IS NULL"
    arts = conn.execute("SELECT id, title, header_json->>'summary' AS summary FROM articles "
                        f"WHERE header_json IS NOT NULL{cond} ORDER BY id").fetchall()
    chunks = conn.execute(f"SELECT id, text FROM chunks WHERE true{cond} ORDER BY id").fetchall()
    bs = 256
    for rows, table, text_of in ((arts, "articles", lambda r: f"{r['title'] or ''}\n{r['summary'] or ''}"),
                                 (chunks, "chunks", lambda r: r["text"])):
        for i in range(0, len(rows), bs):
            batch = rows[i:i + bs]
            vecs = emb.embed([text_of(r) for r in batch], stage="embed")
            if vecs is None:
                sys.exit(f"embeddings failed: {emb.disabled_reason}")
            with conn.transaction():
                for r, v in zip(batch, vecs):
                    conn.execute(f"UPDATE {table} SET embedding = %s::vector WHERE id = %s", (db.to_vector(v), r["id"]))
    print(json.dumps({"model": emb.model_name, "articles": len(arts), "chunks": len(chunks)}))


def cmd_score_relevance(args, settings, conn):
    """Прогнать классификатор по статьям, отфильтрованным без него (rubric-only): записать prefilter_score;
    с `--apply` — отсеять ещё не размеченные LLM статьи (`prefiltered`) ниже порога, чтобы не тратить на них бюджет."""
    from .embeddings import Embedder
    from .pipeline import ALWAYS_BUSINESS
    from .relevance.classifier import RelevanceClassifier, clf_text
    from .relevance.rubrics import Rubrics, rubric_candidates

    clf = RelevanceClassifier.load(settings.path(settings.cfg.relevance.classifier_path))
    if clf is None:
        sys.exit("classifier not found: run train-relevance")
    rubrics = Rubrics.load(settings.path(settings.cfg.relevance.rubrics_file))
    emb = Embedder(settings) if clf.features == "embedding" else None
    rows = conn.execute(
        "SELECT a.id, a.title, a.text, a.status, a.url, a.rubric, a.meta_json, a.priority, s.type AS source_type "
        "FROM articles a "
        "JOIN sources s ON s.id = a.source_id WHERE a.text IS NOT NULL AND a.duplicate_of IS NULL "
        "AND a.status IN ('prefiltered', 'header_done', 'body_done', 'failed_header', 'failed_body')").fetchall()
    lead_chars = settings.cfg.relevance.label_lead_chars
    stats = {"scored": 0, "below_threshold": 0, "dropped": 0, "rubric_allow": 0}
    for r in rows:
        if r["source_type"] in ALWAYS_BUSINESS or (r["priority"] or 0) > 0:
            continue
        score = clf.p_business(clf_text(r["title"], (r["text"] or "")[:lead_chars]), emb)
        if score is None:
            continue
        stats["scored"] += 1
        allow = rubrics.check(rubric_candidates(r))[0] == "allow"
        stats["rubric_allow"] += allow
        fields = {"prefilter_score": score}
        if score < clf.threshold:
            stats["below_threshold"] += 1
            if args.apply and r["status"] == "prefiltered" and not allow:
                fields.update(status="filtered_out", filter_reason=f"classifier:{score:.3f}")
                stats["dropped"] += 1
        db.update_article(conn, r["id"], **fields)
    print(json.dumps({"threshold": clf.threshold, "features": clf.features, **stats}))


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
    "embed": (cmd_embed, "досчитать эмбеддинги статей и чанков"),
    "score-relevance": (cmd_score_relevance, "прогнать классификатор релевантности по уже отфильтрованным статьям"),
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
    parsers["embed"].add_argument("--all", action="store_true", help="пересчитать все (после смены модели)")
    parsers["score-relevance"].add_argument("--apply", action="store_true",
                                            help="отсеять prefiltered ниже порога (кроме деловых рубрик)")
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
