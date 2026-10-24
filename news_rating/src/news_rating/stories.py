"""Сюжеты (SPEC §6): склейка статей, карточка, обновление."""
from __future__ import annotations

import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel

from .embeddings import Embedder, HashEmbedder, cosine
from .llm import Llm, wrap_data
from .models import Article, Entity, Story, StoryArticle, StoryFact
from .observer import NULL, Observer
from .resources import Resources
from .textnorm import grounded, norm


class MatchItem(BaseModel):
    story_id: str
    level: int
    why: str = ""


class MatchOut(BaseModel):
    matches: list[MatchItem] = []


class CardFact(BaseModel):
    text: str
    quote: str = ""
    article_id: str = ""
    kind: str = "fact"


class CardOut(BaseModel):
    title: str
    lead: str
    event_type: str = "other"
    categories: list[str] = []
    horizon: str = "tactical"
    certainty_level: int = 2
    event_time: str | None = None
    entities: list[dict] = []
    facts: list[CardFact] = []


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def article_brief(a: Article, full: bool = False) -> str:
    lines = [f"[{a.id}] {a.source.name or a.source.id} (trust {a.source.trust}), {a.published_at:%Y-%m-%d %H:%M}", f"Заголовок: {a.title}"]
    if a.summary:
        lines.append(f"Кратко: {a.summary}")
    if a.facts:
        lines.append("Факты: " + " | ".join(f.text for f in a.facts[:6]))
    if full and a.text:
        lines.append("Текст: " + a.text[:2500])
    return "\n".join(lines)


def story_brief(s: Story) -> str:
    return (f"[{s.story_id}] {s.title or '(без карточки)'} (изданий: {s.n_outlets}, тип: {s.event_type}, последнее обновление {s.last_updated:%Y-%m-%d %H:%M})\n"
            f"Кратко: {s.lead}\nФакты: " + " | ".join(f.text for f in s.facts[:5]))


class StoryBuilder:
    def __init__(self, res: Resources, store, embedder: Embedder, llm: Llm | None, obs: Observer = NULL):
        self.res, self.store, self.emb, self.llm, self.obs = res, store, embedder, llm, obs
        self.cfg = res.scoring["stories"]
        self._lex = HashEmbedder(getattr(embedder, "dim", 0) or 384)

    # --- эмбеддинг статьи/сюжета (с лексическим запасным вариантом) -----------------------------------
    def _embed(self, text: str) -> tuple[list[float], str]:
        for e in (self.emb, self._lex):
            if e is not None and e.available:
                v = e.embed([text])
                if v is not None:
                    return [round(float(x), 5) for x in v[0]], e.name
        return [], "none"

    # --- кандидаты ------------------------------------------------------------------------------------
    def _entity_idf(self, stories: list[Story]):
        df: dict[str, int] = {}
        for s in stories:
            for n in {norm(e.name) for e in s.entities}:
                df[n] = df.get(n, 0) + 1
        N = len(stories)
        return lambda n: math.log((N + 1) / (df.get(n, 0) + 1)) + 1.0

    def candidate_score(self, a: Article, a_vec: list[float], a_emb: str, s: Story, idf) -> dict:
        w = self.cfg["candidate_weights"]
        cos = max(0.0, cosine(a_vec, s.embedding)) if a_vec and s.embedding and s.embedder == a_emb else 0.0
        ea = {norm(e.name) for e in a.entities}
        es = {norm(e.name) for e in s.entities}
        inter, union = ea & es, ea | es
        jac = (sum(idf(n) for n in inter) / sum(idf(n) for n in union)) if union else 0.0
        et = 1.0 if a.event_type and a.event_type == s.event_type else 0.0
        total = w["embedding"] * cos + w["entities"] * jac + w["event_type"] * et
        return {"story_id": s.story_id, "cand": round(total, 3), "cos": round(cos, 3), "jaccard": round(jac, 3), "event_type": et}

    @staticmethod
    def _numbers_compatible(a: Article, s: Story) -> bool:
        sn = {n.get("metric", "").lower(): n.get("value") for n in s.numbers}
        for n in a.numbers:
            v = sn.get(n.metric.lower())
            if v is not None and abs(float(v) - n.value) > 0.01 * max(abs(float(v)), 1e-9):
                return False
        return True

    @staticmethod
    def _new_facts(a: Article, s: Story) -> int:
        es = {norm(e.name) for e in s.entities}
        ns = {(n.get("metric", "").lower(), n.get("value")) for n in s.numbers}
        return sum(1 for e in a.entities if norm(e.name) not in es) + sum(1 for n in a.numbers if (n.metric.lower(), n.value) not in ns)

    # --- присоединение ---------------------------------------------------------------------------------
    def ingest(self, articles: list[Article], build_cards: bool = True) -> list[dict]:
        log: list[dict] = []
        for a in sorted(articles, key=lambda x: _aware(x.published_at)):
            self.store.save_article(a)
            log.append(self._assign(a))
        if build_cards:
            self.build_dirty_cards()
        return log

    def _recent(self, now: datetime) -> list[Story]:
        """Сюжеты, которые ещё могут принять статью (окно + срок закрытия). БД-хранилище умеет отдавать их выборкой."""
        since = now - timedelta(hours=self.cfg["close_after_hours"] + self.cfg["window_hours"])
        fn = getattr(self.store, "list_recent", None)
        return fn(since) if fn else self.store.list_stories()

    def _close_stale(self, now: datetime) -> None:
        for s in self._recent(now):
            if s.status != "closed" and (now - _aware(s.last_updated)) > timedelta(hours=self.cfg["close_after_hours"]):
                s.status = "closed"
                self.store.save_story(s)
                self.obs.emit("story", f"{s.story_id}: закрыт (нет обновлений)", story=s.story_id)

    def _assign(self, a: Article) -> dict:
        done = self.store.story_of_article(a.id)
        if done:
            self.obs.emit("story", f"статья {a.id}: уже в сюжете {done}", article=a.id, story=done)
            return {"article": a.id, "decision": "already", "story": done}
        now = _aware(a.published_at)
        self._close_stale(now)
        a_vec, a_emb = self._embed(f"{a.title}. {a.summary or a.description or ''}")
        stories = self._recent(now)
        idf = self._entity_idf(stories)
        window = timedelta(hours=self.cfg["window_hours"])
        cands = [self.candidate_score(a, a_vec, a_emb, s, idf) for s in stories
                 if s.status != "closed" and abs(now - _aware(s.last_updated)) <= window]
        cands = sorted([c for c in cands if c["cand"] >= self.cfg["candidate_min"]], key=lambda c: -c["cand"])
        info: dict[str, Any] = {"article": a.id, "title": a.title, "candidates": cands[:5], "embedder": a_emb}
        if not cands:
            return self._new_story(a, a_vec, a_emb, info, "новых кандидатов нет")
        best = cands[0]
        s = self.store.get_story(best["story_id"])
        if best["cand"] >= self.cfg["auto_join_min"] and self._numbers_compatible(a, s):
            level = 2 if self._new_facts(a, s) else 3
            return self._join(a, s, level, a_vec, a_emb, info, f"авто: близость {best['cand']} ≥ {self.cfg['auto_join_min']}")
        if self.llm is not None and self.llm.enabled:
            top = cands[: self.cfg["max_llm_candidates"]]
            try:
                out = self.llm.structured(
                    "story_match", "story_match", MatchOut, tag=f"story_match:{a.id}",
                    validate=lambda o: [f"{m.story_id}: level {m.level} вне шкалы" for m in o.matches if not self.res.scales.valid("same_event", m.level)],
                    coerce=lambda o: MatchOut(matches=[MatchItem(story_id=m.story_id, level=self.res.scales.coerce("same_event", m.level)[0], why=m.why)
                                                       for m in o.matches]),
                    article=wrap_data(f"article:{a.id}", article_brief(a, full=True)),
                    candidates="\n\n".join(story_brief(self.store.get_story(c["story_id"])) for c in top))
                lv = {m.story_id: m for m in out.matches}
                info["llm"] = [{"story_id": k, "level": m.level, "why": m.why} for k, m in lv.items()]
                ranked = sorted([(lv[c["story_id"]].level, c["cand"], c["story_id"]) for c in top if c["story_id"] in lv], reverse=True)
                if ranked and ranked[0][0] >= self.cfg["join_min_level"]:
                    st = self.store.get_story(ranked[0][2])
                    return self._join(a, st, ranked[0][0], a_vec, a_emb, info, f"LLM: уровень {ranked[0][0]} ({lv[ranked[0][2]].why})")
                prev = next((sid for lvl, _, sid in ranked if lvl == 1), None)
                return self._new_story(a, a_vec, a_emb, info, "LLM: это другое событие", previous=prev)
            except Exception as e:  # noqa: BLE001
                info["llm_error"] = f"{type(e).__name__}: {e}"
                self.obs.emit("warning", f"статья {a.id}: судья недоступен ({type(e).__name__}); решаю по близости", level="warning", article=a.id)
        thr = (self.cfg["candidate_min"] + self.cfg["auto_join_min"]) / 2
        if best["cand"] >= thr and self._numbers_compatible(a, s):
            return self._join(a, s, 3 if not self._new_facts(a, s) else 2, a_vec, a_emb, info, f"без LLM: близость {best['cand']} ≥ {thr:.2f}")
        return self._new_story(a, a_vec, a_emb, info, f"без LLM: близость {best['cand']} < {thr:.2f}")

    def _roles(self, s: Story) -> None:
        s.articles.sort(key=lambda x: _aware(x.published_at))
        main = max(s.articles, key=lambda x: (x.trust, -_aware(x.published_at).timestamp()))
        seen_sources, reps = set(), 0
        for sa in s.articles:
            if sa is main:
                sa.role = "main"
                seen_sources.add(sa.source)
            elif sa.role not in ("update", "repeat"):
                if sa.source not in seen_sources and reps < self.cfg["representatives"]:
                    sa.role, reps = "representative", reps + 1
                seen_sources.add(sa.source)

    def _refresh_stats(self, s: Story) -> None:
        s.n_outlets = len({x.source for x in s.articles})
        s.max_trust = max((x.trust for x in s.articles), default=0.5)
        s.single_source = s.n_outlets <= 1
        n_max = self.res.scoring.get("importance", {}).get("n_max", 6)
        s.importance_prior = round(min(1.0, s.max_trust * (1 + math.log(max(1, s.n_outlets))) / (1 + math.log(n_max))), 3)
        s.last_updated = max(_aware(x.published_at) for x in s.articles)
        s.status = "developing" if len(s.articles) > 1 else "new"
        self._roles(s)

    def _new_story(self, a: Article, vec: list[float], emb: str, info: dict, why: str, previous: str | None = None) -> dict:
        sid = self.store.next_story_id()
        s = Story(story_id=sid, first_seen=_aware(a.published_at), last_updated=_aware(a.published_at), title=a.title, lead=a.summary or a.description or "",
                  event_type=a.event_type or "other", horizon=a.horizon or "tactical", entities=list(a.entities),
                  numbers=[n.model_dump() for n in a.numbers], previous_story_id=previous, embedding=vec or None, embedder=emb if vec else None,
                  facts=[StoryFact(text=f.text, quote=f.quote, article_id=a.id, kind=f.kind) for f in a.facts],
                  articles=[StoryArticle(article_id=a.id, source=a.source.id, source_name=a.source.name, trust=a.source.trust,
                                         published_at=_aware(a.published_at), title=a.title, role="main")], dirty=True)
        self._refresh_stats(s)
        self.store.save_story(s)
        self.store.link_article(a.id, sid)
        self.obs.emit("story", f"статья {a.id} → НОВЫЙ сюжет {sid}: {why}", article=a.id, story=sid, decision="new", why=why, **{k: info[k] for k in ("candidates",) if k in info})
        return {**info, "decision": "new", "story": sid, "why": why}

    def _join(self, a: Article, s: Story, level: int, vec: list[float], emb: str, info: dict, why: str) -> dict:
        new_facts = self._new_facts(a, s)
        s.articles.append(StoryArticle(article_id=a.id, source=a.source.id, source_name=a.source.name, trust=a.source.trust,
                                       published_at=_aware(a.published_at), title=a.title, same_event_level=level,
                                       role="update" if (level == 2 or new_facts) else "repeat"))
        known = {norm(e.name) for e in s.entities}
        s.entities += [e for e in a.entities if norm(e.name) not in known]
        ns = {(n.get("metric", "").lower(), n.get("value")) for n in s.numbers}
        s.numbers += [n.model_dump() for n in a.numbers if (n.metric.lower(), n.value) not in ns]
        s.facts += [StoryFact(text=f.text, quote=f.quote, article_id=a.id, kind=f.kind) for f in a.facts]
        if new_facts >= self.cfg["resynth_min_new_facts"] or level == 2:
            s.dirty = True
        self._refresh_stats(s)
        self.store.save_story(s)
        self.store.link_article(a.id, s.story_id)
        self.obs.emit("story", f"статья {a.id} → сюжет {s.story_id} (уровень {level}, новых фактов {new_facts}): {why}", article=a.id, story=s.story_id,
                      decision="join", level=level, new_facts=new_facts, why=why)
        return {**info, "decision": "join", "story": s.story_id, "level": level, "new_facts": new_facts, "why": why}

    def from_group(self, story_id: str, articles: list[Article], *, previous: Story | None = None) -> Story:
        """Сюжет из группы статей, склеенных снаружи (событие news_parser). Сохраняет карточку и анализ, если состав не изменился."""
        arts = sorted(articles, key=lambda a: _aware(a.published_at))
        for a in arts:
            self.store.save_article(a)
        first = arts[0]
        s = previous or Story(story_id=story_id, first_seen=_aware(first.published_at), last_updated=_aware(first.published_at))
        known = {x.article_id for x in s.articles}
        by_id = {x.article_id: x for x in s.articles}
        s.articles = [by_id.get(a.id) or StoryArticle(article_id=a.id, source=a.source.id, source_name=a.source.name, trust=a.source.trust,
                                                      published_at=_aware(a.published_at), title=a.title,
                                                      role="update" if known and a.id not in known else "representative") for a in arts]
        es = {norm(e.name) for e in s.entities}
        ns = {(n.get("metric", "").lower(), n.get("value")) for n in s.numbers}
        grew = (not previous) or any(a.id not in known for a in arts)
        for a in arts:
            s.entities += [e for e in a.entities if norm(e.name) not in es and not es.add(norm(e.name))]
            s.numbers += [n.model_dump() for n in a.numbers if (n.metric.lower(), n.value) not in ns and not ns.add((n.metric.lower(), n.value))]
            if a.id not in known:
                s.facts += [StoryFact(text=f.text, quote=f.quote, article_id=a.id, kind=f.kind) for f in a.facts]
        if not previous:
            s.title, s.lead, s.event_type = first.title, first.summary or first.description or "", first.event_type or "other"
            s.horizon = first.horizon or "tactical"
        self._refresh_stats(s)
        if grew:
            s.dirty = True
        for x in s.articles:
            self.store.link_article(x.article_id, story_id)
        self.store.save_story(s)
        self.obs.emit("story", f"{story_id}: состав события — {len(s.articles)} статей из {s.n_outlets} изданий" + (" (изменился)" if grew else ""),
                      story=story_id, articles=[x.article_id for x in s.articles], changed=grew)
        return s

    # --- карточка --------------------------------------------------------------------------------------
    def build_dirty_cards(self, force: bool = False, workers: int | None = None) -> list[str]:
        todo = [s.story_id for s in self.store.list_stories() if s.dirty or force]
        if not todo:
            return []
        with ThreadPoolExecutor(workers or self.res.scoring["llm"].get("max_workers", 4)) as ex:
            list(ex.map(self.build_card, todo))
        return todo

    def _fallback_card(self, s: Story, arts: list[Article]) -> None:
        main = next((a for a in arts if a.id == next((x.article_id for x in s.articles if x.role == "main"), None)), arts[0])
        s.title, s.lead = main.title, main.summary or main.description or s.lead
        cats = {self.res.category_of(f) for f in self.res.hints.get(s.event_type, []) if f in self.res.factors} or {"ECON"}
        s.categories = sorted(cats)
        s.flags = sorted(set(s.flags) | {"card_fallback"})

    def build_card(self, story_id: str) -> Story:
        s = self.store.get_story(story_id)
        arts = [a for a in (self.store.get_article(x.article_id) for x in s.articles) if a]
        if not arts:
            return s
        if self.llm is None or not self.llm.enabled:
            self._fallback_card(s, arts)
        else:
            corpus = "\n".join(a.corpus() for a in arts)
            ets = list(self.res.hints)
            cats = list(self.res.categories)
            sc = self.res.scales

            def validate(o: CardOut) -> list[str]:
                e = []
                if o.event_type not in ets:
                    e.append(f"event_type {o.event_type!r} не из списка")
                e += [f"категория {c!r} не из списка" for c in o.categories if c not in cats]
                if not sc.valid("certainty", o.certainty_level):
                    e.append(f"certainty_level {o.certainty_level!r} вне шкалы")
                if o.horizon not in ("operative", "tactical", "strategic"):
                    e.append(f"horizon {o.horizon!r} недопустим")
                return e

            def coerce(o: CardOut) -> CardOut:
                o.event_type = o.event_type if o.event_type in ets else "other"
                o.categories = [c for c in o.categories if c in cats] or ["ECON"]
                o.certainty_level = sc.coerce("certainty", o.certainty_level)[0]
                o.horizon = o.horizon if o.horizon in ("operative", "tactical", "strategic") else "tactical"
                s.flags = sorted(set(s.flags) | {"scale_fallback"})
                return o

            try:
                out = self.llm.structured("story_card", "story_card", CardOut, tag=f"story_card:{story_id}", validate=validate, coerce=coerce,
                                          event_types=", ".join(ets), categories=", ".join(cats),
                                          articles="\n\n".join(wrap_data(f"article:{a.id}", article_brief(a, full=True)) for a in arts))
                facts = []
                dropped = 0
                for f in out.facts:
                    if f.quote and grounded(f.quote, corpus):
                        facts.append(StoryFact(text=f.text, quote=f.quote, article_id=f.article_id, kind=f.kind if f.kind in ("fact", "forecast", "opinion") else "fact"))
                    else:
                        dropped += 1
                if out.facts and dropped / len(out.facts) > 0.3:
                    s.flags = sorted(set(s.flags) | {"many_ungrounded_facts"})
                s.title, s.lead = out.title.strip() or s.title, out.lead.strip() or s.lead
                s.event_type = out.event_type if out.event_type in ets else s.event_type
                s.categories, s.horizon = out.categories or ["ECON"], out.horizon
                s.certainty = {"level": out.certainty_level, "label": sc.label_of("certainty", out.certainty_level)}
                if facts:
                    s.facts = facts
                if out.entities:
                    s.entities = [Entity(name=str(e.get("name", "")).strip(), type=str(e.get("type", "other"))) for e in out.entities if e.get("name")]
                try:
                    s.event_time = _aware(datetime.fromisoformat(out.event_time)) if out.event_time else None
                except ValueError:
                    s.event_time = None
                s.flags = [f for f in s.flags if f != "card_fallback"]
            except Exception as e:  # noqa: BLE001
                self.obs.emit("warning", f"{story_id}: карточка без LLM ({type(e).__name__}: {e})", level="warning", story=story_id)
                self._fallback_card(s, arts)
        vec, emb = self._embed(f"{s.title}. {s.lead}")
        s.embedding, s.embedder = (vec or None), (emb if vec else None)
        s.card_version += 1
        s.dirty = False
        self.store.save_story(s)
        self.obs.emit("story", f"{story_id}: карточка v{s.card_version} — «{s.title}»", story=story_id, version=s.card_version,
                      event_type=s.event_type, categories=s.categories, facts=len(s.facts), flags=s.flags)
        return s
