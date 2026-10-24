"""Предсказание затронутых факторов риска по тексту сюжета, адресата и инсайтов (SPEC §7)."""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel

from .embeddings import Embedder
from .llm import Llm, wrap_data
from .models import ImpactEntry, Story, StoryInsight
from .observer import NULL, Observer
from .resources import Resources
from .stories import article_brief
from .textnorm import grounded


class FactorOut(BaseModel):
    factor: str
    level: int
    quote: str = ""
    why: str = ""


class InsightOut(BaseModel):
    id: str = ""
    content: str
    kind: str = "opportunity"
    audience: list[list[dict]] = []


class ImpactOut(BaseModel):
    factors: list[FactorOut] = []
    residual_categories: list[FactorOut] = []
    audience_scope: str = "targeted"
    audience: list[list[dict]] = []
    special_audience: list[str] = []
    insights: list[InsightOut] = []
    noise: bool = False


def analysis_hash(s: Story) -> str:
    key = json.dumps([s.title, s.lead, [(f.text, f.quote) for f in s.facts], s.certainty.get("level"), s.event_type, s.card_version],
                     ensure_ascii=False)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


class ImpactAnalyzer:
    def __init__(self, res: Resources, store, embedder: Embedder | None, llm: Llm | None, obs: Observer = NULL):
        self.res, self.store, self.emb, self.llm, self.obs = res, store, embedder, llm, obs

    # --- валидация ответа -------------------------------------------------------------------------------
    def _tag_errors(self, aud: list[list[dict]], where: str) -> list[str]:
        err = []
        for clause in aud:
            for it in clause:
                t = it.get("tag")
                if t not in self.res.tree.parent:
                    err.append(f"{where}: неизвестный тег {t!r}")
        return err

    def _validate(self, o: ImpactOut) -> list[str]:
        sc, err = self.res.scales, []
        for f in o.factors:
            if f.factor not in self.res.factors or self.res.is_category(f.factor):
                err.append(f"factors: {f.factor!r} — нет такого узкого фактора (для остатков используй residual_categories)")
            if not sc.valid("impact_magnitude", f.level):
                err.append(f"factors: {f.factor}: level {f.level!r} вне шкалы impact_magnitude")
        for f in o.residual_categories:
            if f.factor not in self.res.categories:
                err.append(f"residual_categories: {f.factor!r} — не категория STEEPLE")
            if not sc.valid("impact_magnitude", f.level):
                err.append(f"residual_categories: {f.factor}: level {f.level!r} вне шкалы")
        err += self._tag_errors(o.audience, "audience")
        for i in o.insights:
            err += self._tag_errors(i.audience, f"insight {i.id}")
        return err

    def _clean_audience(self, aud: list[list[dict]]) -> list[list[dict]]:
        out = []
        for clause in aud:
            items = []
            for it in clause:
                t = it.get("tag")
                if t not in self.res.tree.parent:
                    continue
                roles = next((f.get("roles", []) for f in self.res.tags_doc["facets"] if f["id"] == self.res.tree.facet[t]), [])
                role = it.get("role") if it.get("role") in roles else None
                items.append({"tag": t, **({"role": role} if role else {})})
            if items:
                out.append(items)
        return out

    # --- основной шаг -----------------------------------------------------------------------------------
    def analyze(self, story_id: str, force: bool = False) -> Story:
        s = self.store.get_story(story_id)
        h = analysis_hash(s)
        if s.analysis_hash == h and not force:
            return s
        arts = [a for a in (self.store.get_article(x.article_id) for x in s.articles) if a]
        corpus = s.corpus() + "\n" + "\n".join(a.corpus() for a in arts)
        sc, max_f = self.res.scales, self.res.scoring["factor_channel"]["max_factors_per_story"]
        s.flags = [f for f in s.flags if f not in ("impact_fallback", "impact_coerced")]
        out: ImpactOut | None = None
        if self.llm is not None and self.llm.enabled:
            hints = [f for f in self.res.hints.get(s.event_type, []) if f in self.res.factors]
            hint_block = (f"ПОДСКАЗКА (может быть неверной): для типа события «{s.event_type}» обычно затрагиваются: {', '.join(hints)}\n" if hints else "")

            def coerce(o: ImpactOut) -> ImpactOut:
                s.flags = sorted(set(s.flags) | {"impact_coerced"})
                for f in o.factors + o.residual_categories:
                    f.level = sc.coerce("impact_magnitude", f.level)[0]
                return o

            try:
                out = self.llm.structured(
                    "story_impact", "story_impact", ImpactOut, tag=f"story_impact:{story_id}", validate=self._validate, coerce=coerce,
                    max_factors=max_f, max_special=self.res.tags_doc["special"]["max_per_story"], special_chars=self.res.tags_doc["special"]["max_chars"],
                    certainty_level=f"{s.certainty.get('level')} ({s.certainty.get('label', '')})", hint_block=hint_block,
                    card=json.dumps({"title": s.title, "lead": s.lead, "event_type": s.event_type, "categories": s.categories,
                                     "facts": [{"text": f.text, "quote": f.quote} for f in s.facts], "entities": [e.name for e in s.entities]},
                                    ensure_ascii=False, indent=1),
                    articles="\n\n".join(wrap_data(f"article:{a.id}", article_brief(a, full=True)) for a in arts))
            except Exception as e:  # noqa: BLE001
                self.obs.emit("warning", f"{story_id}: анализ влияния без LLM ({type(e).__name__}: {e})", level="warning", story=story_id)
        impact: dict[str, ImpactEntry] = {}
        if out is None:   # запасной вариант по подсказкам типа события: слабый (уровень 1), без адресата
            s.flags = sorted(set(s.flags) | {"impact_fallback"})
            for f in self.res.hints.get(s.event_type, [])[:3]:
                if f in self.res.factors:
                    impact[f] = ImpactEntry(level=1, value=sc.value_of("impact_magnitude", 1), why="подсказка по типу события", flags=["fallback"])
            s.audience, s.audience_scope, s.special_audience, s.insights = [], "universal", [], []
        else:
            narrow = sorted([f for f in out.factors if f.factor in self.res.factors and not self.res.is_category(f.factor)], key=lambda f: -f.level)[:max_f]
            for f in narrow:
                lvl, flags = f.level, []
                if not sc.valid("impact_magnitude", lvl):
                    lvl, _ = sc.coerce("impact_magnitude", lvl)
                    flags.append("scale_fallback")
                if lvl >= 2 and not grounded(f.quote, corpus):
                    lvl, flags = 1, flags + ["quote_ungrounded"]
                if lvl > 0:
                    impact[f.factor] = ImpactEntry(level=lvl, value=sc.value_of("impact_magnitude", lvl), quote=f.quote, why=f.why, flags=flags)
            for f in out.residual_categories:
                if f.factor not in self.res.categories or f.level <= 0:
                    continue
                best_narrow = max((n.level for n in narrow if self.res.category_of(n.factor) == f.factor), default=0)   # по уровню, назначенному моделью
                if best_narrow >= f.level:
                    continue
                lvl, flags = f.level, []
                if lvl >= 2 and not grounded(f.quote, corpus):
                    lvl, flags = 1, ["quote_ungrounded"]
                impact[f.factor] = ImpactEntry(level=lvl, value=sc.value_of("impact_magnitude", lvl), quote=f.quote, why=f.why, flags=flags)
            if out.noise:
                impact = {}
                s.flags = sorted(set(s.flags) | {"noise"})
            else:
                s.flags = [x for x in s.flags if x != "noise"]
            s.audience = [] if out.audience_scope == "universal" else self._clean_audience(out.audience)
            s.audience_scope = "universal" if (out.audience_scope == "universal" or not s.audience) else "targeted"
            s.special_audience = [t.strip()[: self.res.tags_doc["special"]["max_chars"]] for t in out.special_audience if t.strip()][: self.res.tags_doc["special"]["max_per_story"]]
            ids, ins = set(), []
            for i, x in enumerate(out.insights[:4], 1):
                iid = x.id if x.id and x.id not in ids else f"i{i}"
                ids.add(iid)
                ins.append(StoryInsight(id=iid, content=x.content.strip(), kind=x.kind, audience=self._clean_audience(x.audience)))
            s.insights = ins
        s.impact = impact
        s.special_embeddings = []
        if s.special_audience and self.emb is not None and self.emb.available:
            vecs = self.emb.embed(s.special_audience)
            if vecs is not None:
                s.special_embeddings = [[round(float(x), 5) for x in v] for v in vecs]
        s.analysis_hash, s.analyzed_version = h, s.card_version
        self.store.save_story(s)
        self.obs.emit("impact", f"{story_id}: факторов {len(impact)}, адресат {s.audience_scope} ({len(s.audience)} клауз), инсайтов {len(s.insights)}",
                      story=story_id, impact={k: v.level for k, v in impact.items()}, audience=s.audience, scope=s.audience_scope,
                      special=s.special_audience, insights=[i.content for i in s.insights], flags=s.flags)
        return s

    def analyze_all(self, force: bool = False, workers: int | None = None) -> list[str]:
        ids = [s.story_id for s in self.store.list_stories() if s.card_version > 0 and (force or s.analysis_hash != analysis_hash(s))]
        with ThreadPoolExecutor(workers or self.res.scoring["llm"].get("max_workers", 4)) as ex:
            list(ex.map(lambda i: self.analyze(i, force), ids))
        return ids
