"""Оркестрация стадий и главный цикл (SPEC §4.6, §12.2). Однопоточно: один цикл, один запрос за раз."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from lxml import html as lhtml
from pydantic import BaseModel, Field

from . import alfa, db, events
from .body import Chunk, extract_body, make_chunks
from .discovery import DiscoveryContext, Source, discover
from .embeddings import Embedder
from .extraction import (choose_published_at, clean_html_for_llm, extract_metadata, extract_text, fallback_overlap,
                         is_junk, page_text_norm)
from .header import extract_header
from .http import FetchError, Fetcher, RobotsDisallowed, decode
from .llm import BudgetExhausted, LlmClient, LlmError, load_prompt, sanitize
from .logging_setup import get_logger
from .relevance import RelevanceClassifier, Rubrics, clf_text, rubric_candidates
from .settings import Settings
from .taxonomy import Taxonomy
from .textnorm import content_hash
from .urls import absolute, canonicalize, same_site

log = get_logger(__name__)

# Статусы заявки API, которые ещё можно продвинуть дальше
REQUEST_ACTIVE = ["discovered", "fetched", "extracted", "prefiltered", "header_done",
                  "failed_fetch", "failed_extraction", "failed_header", "failed_body"]

# Источники, которые не проходят фильтр «не про бизнес» (SPEC §7.3)
ALWAYS_BUSINESS = {"regulator", "company_disclosure", "alfa_analytics"}


class FallbackResult(BaseModel):
    title: str | None = None
    paragraphs: list[str] = Field(default_factory=list)


def filter_decision(art: dict, rubrics: Rubrics, classifier: RelevanceClassifier | None, embedder,
                    lead_chars: int) -> tuple[str, str | None, float | None]:
    """Правило фильтра (SPEC §7.3) → ("pass" | "drop", причина, p(business))."""
    if art["source_type"] in ALWAYS_BUSINESS or (art.get("priority") or 0) > 0:   # заявки через API не фильтруем
        return "pass", None, None
    kind, rubric = rubrics.check(rubric_candidates(art))
    if kind == "stop":
        return "drop", f"stop_rubric:{rubric}", None
    if kind == "allow" or classifier is None:
        return "pass", None, None
    lead = (art.get("text") or "")[:lead_chars]
    score = classifier.p_business(clf_text(art.get("title"), lead), embedder)
    if score is not None and score < classifier.threshold:
        return "drop", f"classifier:{score:.3f}", score
    return "pass", None, score


class Pipeline:
    def __init__(self, settings: Settings, conn, fetcher: Fetcher | None = None, llm: LlmClient | None = None):
        self.s = settings
        self.cfg = settings.cfg
        self.conn = conn
        self.fetcher = fetcher or Fetcher(self.cfg.http)
        self.llm = llm or LlmClient(settings, conn)
        self.embedder = Embedder(settings, self.llm)
        self.taxonomy = Taxonomy.load(settings.path(self.cfg.header.taxonomy_file))
        self.rubrics = Rubrics.load(settings.path(self.cfg.relevance.rubrics_file))
        self.classifier = RelevanceClassifier.load(settings.path(self.cfg.relevance.classifier_path))
        if self.classifier is None:
            log.warning("relevance classifier not found, rubric-only mode", stage="filter")
        prompts = settings.path("prompts")
        self.prompts = {n: load_prompt(prompts, n) for n in
                        ("text_extraction_fallback", "header_extraction", "body_extraction")}
        self._budget_warned = False

    # --- discovery -----------------------------------------------------------

    def due_sources(self, force: bool = False) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM sources WHERE enabled AND type NOT IN ('alfa_analytics', 'external') "
                                 "ORDER BY id").fetchall()
        now = datetime.now(timezone.utc)
        return [r for r in rows if force or r["last_polled_at"] is None
                or now - r["last_polled_at"] >= timedelta(minutes=r["poll_interval_min"])]

    def discover_source(self, row: dict) -> dict[str, Any]:
        t0 = time.monotonic()
        src = Source.from_row(row)
        ctx = DiscoveryContext(self.fetcher, self.cfg)
        result = discover(src, ctx)
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.cfg.pipeline.max_article_age_days)
        new = 0
        for link in result.links:
            if link.published_at and link.published_at < cutoff:
                continue
            if db.insert_discovered(self.conn, src.id, link.url, link.url, result.method, link.title,
                                    link.published_at, link.rubric):
                new += 1
        ok = result.method != "none"
        fields: dict[str, Any] = {"extractor_config": src.extractor_config, "http_cache": src.http_cache,
                                  "last_polled_at": datetime.now(timezone.utc)}
        if ok:
            fields.update(last_ok_at=datetime.now(timezone.utc), last_error=None)
        else:
            fields["last_error"] = ("discovery failed tried=[" + ",".join(t for t in ctx.tried if t != "fallback") + "] "
                                    + "; ".join(ctx.errors[-3:]))[:2000]
        db.update_source(self.conn, src.id, **fields)
        log.info("discovered", stage="discovery", source=src.id, dur_ms=int((time.monotonic() - t0) * 1000),
                 method=result.method, links=len(result.links), new=new, not_modified=result.not_modified)
        return {"source": src.id, "method": result.method, "links": len(result.links), "new": new}

    # --- стадии --------------------------------------------------------------

    def _fail(self, art: dict, status: str, error: str, stage: str) -> None:
        db.update_article(self.conn, art["id"], status=status, error=error[:2000], attempts=art["attempts"] + 1)
        log.warning("stage failed", stage=stage, source=art["source_id"], article=art["id"], status=status,
                    error=error[:300])

    def stage_fetch(self, art: dict) -> None:
        try:
            resp = self.fetcher.get(art["url"])
        except RobotsDisallowed:
            return self._fail(art, "failed_fetch", "disallowed by robots.txt", "fetch")
        except FetchError as e:
            return self._fail(art, "failed_fetch", str(e), "fetch")
        ctype = resp.headers.get("content-type", "")
        if resp.status_code != 200:
            return self._fail(art, "failed_fetch", f"http {resp.status_code}", "fetch")
        if ctype and "html" not in ctype and "xml" not in ctype:
            return self._fail(art, "failed_fetch", f"unsupported content-type {ctype}", "fetch")
        raw_id = db.save_raw_page(self.conn, resp.url, resp.status_code, resp.headers, resp.content)
        fields: dict[str, Any] = {"raw_page_id": raw_id, "fetched_at": datetime.now(timezone.utc), "status": "fetched",
                                  "error": None}
        canonical = self._page_canonical(resp.text, resp.url)
        if canonical and canonical != art["url_canonical"]:
            dup = self.conn.execute("SELECT id FROM articles WHERE url_canonical = %s AND id <> %s",
                                    (canonical, art["id"])).fetchone()
            if dup:
                fields.update(status="duplicate_url", duplicate_of=dup["id"])
            else:
                fields["url_canonical"] = canonical
        db.update_article(self.conn, art["id"], **fields)

    def _page_canonical(self, page_html: str, url: str) -> str | None:
        try:
            hrefs = lhtml.fromstring(page_html).xpath("//link[@rel='canonical']/@href")
        except Exception:
            return None
        u = absolute(hrefs[0], url) if hrefs else None
        return canonicalize(u, self.cfg.urls.strip_params) if u and same_site(u, url) else None

    def stage_extract(self, art: dict) -> None:
        loaded = db.load_raw_page(self.conn, art["raw_page_id"]) if art["raw_page_id"] else None
        if not loaded:
            return self._fail(art, "failed_extraction", "raw page missing", "extract")
        headers = (self.conn.execute("SELECT headers FROM raw_pages WHERE id = %s", (art["raw_page_id"],))
                   .fetchone() or {}).get("headers") or {}
        page_html = decode(loaded[0], headers.get("content-type"))
        md = extract_metadata(page_html, art["url"])
        ex = extract_text(page_html, art["url"])
        paragraphs, method, title = ex.paragraphs, "trafilatura", md.title or ex.title or art["feed_title"]
        ecfg = self.cfg.extraction
        if is_junk(paragraphs, ecfg) and ecfg.llm_fallback:
            try:
                fb = self.llm.structured("extract", "fast", self.prompts["text_extraction_fallback"], FallbackResult,
                                         article_id=art["id"],
                                         html=sanitize(clean_html_for_llm(page_html, ecfg.llm_fallback_max_chars)))
                overlap = fallback_overlap(fb.paragraphs, page_text_norm(page_html))
                if overlap >= ecfg.llm_fallback_min_overlap and fb.paragraphs:
                    paragraphs, method = [p.strip() for p in fb.paragraphs if p.strip()], "llm_fallback"
                    title = title or fb.title
                else:
                    log.warning("llm fallback rejected", stage="extract", article=art["id"], overlap=round(overlap, 3))
                    return self._fail(art, "failed_extraction", f"llm fallback rejected: overlap {overlap:.2f}", "extract")
            except BudgetExhausted:
                log.warning("llm budget exhausted", stage="extract", article=art["id"])
            except LlmError as e:
                log.warning("llm fallback failed", stage="extract", article=art["id"], error=str(e)[:300])
        if not paragraphs:
            return self._fail(art, "failed_extraction", "no text extracted", "extract")

        text = "\n\n".join(paragraphs)
        published, pub_src = choose_published_at(md, ex.trafilatura_date, art["published_at"])
        fields: dict[str, Any] = {
            "title": title, "description": md.description, "text": text, "paragraphs": paragraphs,
            "extraction_method": method, "error": None,
            "meta_json": {"section": md.section, "keywords": md.keywords, "authors": md.authors,
                          "date_modified": md.date_modified.isoformat() if md.date_modified else None,
                          "canonical": md.canonical, "structured": md.raw},
        }
        if published is None:
            published = art["fetched_at"] or datetime.now(timezone.utc)
            log.warning("no publication date", stage="extract", article=art["id"])
        fields.update(published_at=published, published_at_source=pub_src)
        h = content_hash(text)
        fields["content_hash"] = h
        if md.section and not art["rubric"]:
            fields["rubric"] = md.section
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.cfg.pipeline.max_article_age_days)
        dup = self.conn.execute("SELECT id FROM articles WHERE content_hash = %s AND id <> %s ORDER BY id LIMIT 1",
                                (h, art["id"])).fetchone()
        if dup:
            fields.update(status="duplicate_exact", duplicate_of=dup["id"])
        elif pub_src != "unknown" and published < cutoff and not art.get("priority"):
            fields["status"] = "too_old"
        else:
            fields["status"] = "extracted"
        db.update_article(self.conn, art["id"], **fields)
        log.info("extracted", stage="extract", source=art["source_id"], article=art["id"], chars=len(text),
                 method=method, status=fields["status"], published_at_source=pub_src)

    def stage_filter(self, art: dict) -> None:
        decision, reason, score = filter_decision(art, self.rubrics, self.classifier, self.embedder,
                                                  self.cfg.relevance.label_lead_chars)
        if decision == "drop":
            db.update_article(self.conn, art["id"], status="filtered_out", filter_reason=reason, prefilter_score=score)
            log.info("filtered out", stage="filter", source=art["source_id"], article=art["id"], reason=reason)
            return
        self._save_chunks(art)
        db.update_article(self.conn, art["id"], status="prefiltered", prefilter_score=score, filter_reason=None)

    def _save_chunks(self, art: dict) -> None:
        """Чанки не требуют LLM: строятся сразу после фильтра и работают даже при исчерпанном бюджете."""
        chunks = make_chunks(list(art["paragraphs"] or []), self.cfg.body)
        vecs = self.embedder.embed([c.text for c in chunks], stage="chunks", article_id=art["id"]) if chunks else None
        with self.conn.transaction():
            self.conn.execute("DELETE FROM chunks WHERE article_id = %s", (art["id"],))
            for i, c in enumerate(chunks):
                self.conn.execute(
                    "INSERT INTO chunks (article_id, idx, text, n_tokens, embedding) VALUES (%s, %s, %s, %s, %s::vector)",
                    (art["id"], c.idx, c.text, c.n_tokens, db.to_vector(vecs[i]) if vecs else None),
                )

    def stage_header(self, art: dict) -> None:
        try:
            h, total, misses = extract_header(self.llm, self.prompts["header_extraction"], self.taxonomy, art,
                                              art["text"] or "", self.cfg.header.max_input_chars,
                                              self.cfg.header.max_facts, self.cfg.header.model)
        except LlmError as e:
            return self._fail(art, "failed_header", str(e), "header")
        data = h.model_dump(mode="json")
        emb = self.embedder.embed_one(f"{h.title or ''}\n{h.summary}", stage="header", article_id=art["id"])
        fields: dict[str, Any] = {"header_json": data, "business_relevance": h.business_relevance,
                                  "event_type": h.event_type, "header_quotes_total": total,
                                  "header_quote_misses": misses, "status": "header_done", "error": None}
        if art["source_type"] == "alfa_analytics" and h.title:
            fields["title"] = h.title
        if emb is not None:
            fields["embedding"] = emb
        db.update_article(self.conn, art["id"], **fields)
        log.info("header done", stage="header", source=art["source_id"], article=art["id"], event_type=h.event_type,
                 relevance=h.business_relevance, quote_misses=misses)

    def stage_body(self, art: dict) -> None:
        rows = self.conn.execute("SELECT id, idx, text, n_tokens FROM chunks WHERE article_id = %s ORDER BY idx",
                                 (art["id"],)).fetchall()
        if not rows:
            self._save_chunks(art)
            rows = self.conn.execute("SELECT id, idx, text, n_tokens FROM chunks WHERE article_id = %s ORDER BY idx",
                                     (art["id"],)).fetchall()
        chunks = [Chunk(r["idx"], r["text"], r["n_tokens"]) for r in rows]
        chunk_ids = {r["idx"]: r["id"] for r in rows}
        try:
            facts, numbers, total, misses = extract_body(self.llm, self.prompts["body_extraction"], art,
                                                         art["header_json"] or {}, chunks, self.cfg.body,
                                                         self.cfg.body.model)
        except LlmError as e:
            return self._fail(art, "failed_body", str(e), "body")
        with self.conn.transaction():
            self.conn.execute("DELETE FROM facts WHERE article_id = %s", (art["id"],))
            self.conn.execute("DELETE FROM numbers WHERE article_id = %s", (art["id"],))
            for f in facts:
                self.conn.execute(
                    "INSERT INTO facts (article_id, chunk_id, text, quote, kind, confidence) VALUES (%s, %s, %s, %s, %s, %s)",
                    (art["id"], chunk_ids.get(f.chunk_idx), f.text, f.quote, f.kind, f.confidence))
            for n in numbers:
                self.conn.execute(
                    "INSERT INTO numbers (article_id, chunk_id, metric, value, unit, date, period, quote) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (art["id"], chunk_ids.get(n.chunk_idx), n.metric, n.value, n.unit, n.date, n.period, n.quote))
            db.update_article(self.conn, art["id"], status="body_done", body_quotes_total=total,
                              body_quote_misses=misses, error=None)
        log.info("body done", stage="body", source=art["source_id"], article=art["id"], facts=len(facts),
                 numbers=len(numbers), quote_misses=misses)

    # --- очередь -------------------------------------------------------------

    STAGES: dict[str, tuple[list[str], str]] = {
        # стадия: (входные статусы, имя метода)
        "fetch": (["discovered", "failed_fetch"], "stage_fetch"),
        "extract": (["fetched", "failed_extraction"], "stage_extract"),
        "filter": (["extracted"], "stage_filter"),
        "header": (["prefiltered", "failed_header"], "stage_header"),
        "body": (["header_done", "failed_body"], "stage_body"),
    }
    LLM_STAGES = {"header", "body"}

    def _batch(self, stage: str, limit: int) -> list[dict]:
        statuses, _ = self.STAGES[stage]
        # body — только для достаточно релевантных; остальные остаются header_done с чанками
        min_rel = self.cfg.body.min_business_relevance if stage == "body" else None
        return db.queue(self.conn, statuses, limit, self.cfg.pipeline.max_attempts, min_rel)

    def run_stage(self, stage: str, limit: int) -> int:
        if stage in self.LLM_STAGES and self.llm.budget.exhausted():
            if not self._budget_warned:
                log.warning("llm budget exhausted", stage=stage, daily_budget_rub=self.cfg.llm.daily_budget_rub)
                self._budget_warned = True
            return 0
        fn: Callable[[dict], None] = getattr(self, self.STAGES[stage][1])
        done = 0
        for art in self._batch(stage, limit):
            t0 = time.monotonic()
            try:
                fn(art)
            except BudgetExhausted:
                log.warning("llm budget exhausted", stage=stage, article=art["id"])
                break
            except Exception as e:  # одна статья не должна останавливать цикл
                log.exception("stage crashed", stage=stage, article=art["id"])
                self._fail(art, f"failed_{'extraction' if stage == 'extract' else stage}", f"{type(e).__name__}: {e}",
                           stage)
            done += 1
            log.debug("stage step", stage=stage, article=art["id"], dur_ms=int((time.monotonic() - t0) * 1000))
        return done

    def process_queue(self, limit: int | None = None) -> dict[str, int]:
        limit = limit or self.cfg.pipeline.batch_size
        return {st: self.run_stage(st, limit) for st in self.cfg.pipeline.stages if st in self.STAGES}

    def process_article(self, article_id: int, from_stage: str | None = None) -> str:
        """Прогнать одну статью по стадиям (для отладки). from_stage — принудительно начать с неё."""
        order = list(self.STAGES)
        if from_stage:
            entry = {"fetch": "discovered", "extract": "fetched", "filter": "extracted", "header": "prefiltered",
                     "body": "header_done"}[from_stage]
            db.update_article(self.conn, article_id, status=entry, attempts=0)
        for stage in order:
            art = self._load(article_id)
            if art["status"] in self.STAGES[stage][0]:
                getattr(self, self.STAGES[stage][1])(art)
        return self._load(article_id)["status"]

    def _load(self, article_id: int) -> dict:
        return self.conn.execute("SELECT a.*, s.type AS source_type, s.name AS source_name FROM articles a "
                                 "JOIN sources s ON s.id = a.source_id WHERE a.id = %s", (article_id,)).fetchone()

    # --- циклы ---------------------------------------------------------------

    def pending_requests(self) -> list[int]:
        rows = self.conn.execute(
            "SELECT id FROM articles WHERE priority > 0 AND status = ANY(%s) "
            "AND (status NOT LIKE 'failed_%%' OR attempts < %s) ORDER BY requested_at",
            (REQUEST_ACTIVE, self.cfg.pipeline.max_attempts)).fetchall()
        return [r["id"] for r in rows]

    def process_requests(self) -> int:
        """Заявки POST /api/v1/parse: каждая проходит все стадии сразу, вне очереди."""
        done = 0
        for article_id in self.pending_requests():
            t0 = time.monotonic()
            try:
                status = self.process_article(article_id)
            except BudgetExhausted:
                log.warning("llm budget exhausted", stage="request", article=article_id)
                break
            except Exception as e:
                log.exception("request crashed", stage="request", article=article_id)
                art = self._load(article_id)
                stage = {"discovered": "fetch", "fetched": "extraction"}.get(art["status"], "header")
                self._fail(art, f"failed_{stage}", f"{type(e).__name__}: {e}", "request")
                status = "failed"
            done += 1
            log.info("request processed", stage="request", article=article_id, status=status,
                     dur_ms=int((time.monotonic() - t0) * 1000))
        return done

    def ingest_alfa(self) -> dict[str, int]:
        return alfa.ingest(self.conn, self.s)

    def tick(self, force_discovery: bool = False, drain: bool = False) -> dict[str, Any]:
        t0 = time.monotonic()
        tokens0, cost0 = self.llm.run_tokens, self.llm.run_cost
        self._budget_warned = False
        polled = [self.discover_source(r) for r in self.due_sources(force_discovery)]
        processed: dict[str, int] = {}
        while True:
            step = self.process_queue()
            for k, v in step.items():
                processed[k] = processed.get(k, 0) + v
            if not drain or not any(step.values()):
                break
        if self.cfg.stories.enabled and self.cfg.stories.clustering == "llm" and not self.llm.budget.exhausted():
            try:
                from . import stories
                processed["story_articles"] = stories.cluster_pending(self.conn, self.s, self.llm, self.cfg.events.batch_size)["articles"]
            except Exception:
                log.exception("story clustering crashed", stage="stories")
        if self.cfg.events.enabled:
            try:
                processed["events"] = sum(events.cluster_pending(self.conn, self.cfg.events,
                                                                 self.cfg.events.batch_size).values())
            except Exception:
                log.exception("events crashed", stage="events")
        if self.cfg.stories.enabled and not self.llm.budget.exhausted():
            try:
                from . import stories
                processed["stories"] = stories.sync_stories(self.conn, self.s, self.llm, self.cfg.stories.batch_size)["synced"]
            except Exception:
                log.exception("stories crashed", stage="stories")
        summary = {
            "sources_polled": len(polled), "links_new": sum(p["new"] for p in polled), "processed": processed,
            "tokens": self.llm.run_tokens - tokens0, "cost_rub": round(self.llm.run_cost - cost0, 4),
            "spent_today_rub": round(self.llm.budget.spent_today(), 4),
        }
        log.info("tick done", stage="loop", dur_ms=int((time.monotonic() - t0) * 1000), sources=len(polled),
                 links_new=summary["links_new"], **{f"n_{k}": v for k, v in processed.items()},
                 tokens=summary["tokens"], cost_rub=summary["cost_rub"], spent_today_rub=summary["spent_today_rub"])
        return summary

    def run_forever(self) -> None:
        self.ingest_alfa()
        while True:
            try:
                self.process_requests()
                self.tick()
            except Exception:
                log.exception("tick crashed", stage="loop")
            # Между проходами опрашиваем заявки API часто, чтобы разбор URL не ждал tick_sec
            deadline = time.monotonic() + self.cfg.pipeline.tick_sec
            while time.monotonic() < deadline:
                time.sleep(self.cfg.pipeline.request_poll_sec)
                try:
                    self.process_requests()
                except Exception:
                    log.exception("requests crashed", stage="request")
