"""Полная релевантность сюжета для компании (SPEC §9–§12): каналы тегов, факторов, инсайтов; S_pre → LLM-анализ пары → S."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

from pydantic import BaseModel

from .embeddings import Embedder
from .llm import Llm
from .models import BusinessProfile, RelevanceResult, Story
from .observer import NULL, Observer
from .onboard import profile_text
from .resources import Resources
from .tags import Idf
from .tags_spec.bridge import bridge_company_tags
from .tags_spec.news import build_news_tags
from .tags_spec_runtime import TagsSpecUnavailable, _flatten_old_audience


def decay_nor(values: list[float], beta: float) -> float:
    """1 − Π(1 − β^(j−1)·r_j) по убыванию значений; один фактор 0.65 → 0.65, три по 0.6 → 0.76."""
    prod = 1.0
    for j, r in enumerate(sorted((v for v in values if v > 0), reverse=True)):
        prod *= 1.0 - (beta ** j) * min(1.0, r)
    return 1.0 - prod


def aggregate(values: list[float], mode: str, beta: float) -> float:
    vals = [v for v in values if v > 0]
    if not vals:
        return 0.0
    return max(vals) if mode == "max" else decay_nor(vals, beta)


def combine(w: dict[str, float], r_factor: float, r_ins: float, r_tag: float) -> float:
    return 1.0 - (1.0 - w["w_factor"] * r_factor) * (1.0 - w["w_insight"] * r_ins) * (1.0 - w["w_tag"] * r_tag)


# --- ответ LLM по паре ----------------------------------------------------------------------------------

class PFactor(BaseModel):
    factor: str
    applicability: int
    direction: str = "neutral"
    why: str = ""
    basis: list[str] = []


class PInsight(BaseModel):
    id: str
    grade: int
    conditions: str = ""
    action: str = ""
    basis: list[str] = []


class POverall(BaseModel):
    direction: str = "neutral"
    note: str = ""


class PairOut(BaseModel):
    factors: list[PFactor] = []
    insights: list[PInsight] = []
    overall: POverall = POverall()


class PairItem(PairOut):
    story_id: str


class BatchOut(BaseModel):
    pairs: list[PairItem] = []


TAGS_ENGINE = "tags_spec/1"      # версия канала тегов: оценки, посчитанные старым деревом тегов, пересчитываются


class Rater:
    def __init__(self, res: Resources, store, llm: Llm | None, embedder: Embedder | None, obs: Observer = NULL, now: datetime | None = None):
        self.res, self.store, self.llm, self.emb, self.obs = res, store, llm, embedder, obs
        self.now = now
        self.sc = res.scoring
        self.fc = self.sc["factor_channel"]
        self.w = self.sc["channels"]
        self.th = self.sc["thresholds"]
        # способ отправки пар в LLM (пачками или по одной) не меняет смысл оценки — в ключ кэша результатов не входит
        keyed = {**self.sc, "llm": {**self.sc["llm"], "roles": {k: v for k, v in self.sc["llm"]["roles"].items() if k != "pair_analysis_batch"}}}
        keyed["llm"].pop("pair_batch_size", None)
        self.scoring_hash = hashlib.sha256((json.dumps(keyed, sort_keys=True) + json.dumps(res.scales.data, sort_keys=True)).encode()).hexdigest()[:12]

    # --- канал факторов ---------------------------------------------------------------------------------
    def factor_channel(self, story: Story, profile: BusinessProfile, applicability: dict[str, float] | None = None) -> tuple[float, list[dict]]:
        drivers = []
        for fid, imp in story.impact.items():
            dep = profile.dependency.get(fid)
            shock, d = imp.value, (dep.value if dep else 0.0)
            m = math.sqrt(shock * d) if self.fc["pair"] == "geometric" else shock * d
            mult = 1.0 if applicability is None else applicability.get(fid, 1.0)
            drivers.append({"factor": fid, "name": self.res.factors[fid]["name"], "shock_level": imp.level, "shock": shock, "dep_level": dep.level if dep else 0,
                            "dep": d, "dep_confidence": dep.confidence if dep else None, "m": round(m, 4), "m_final": round(m * mult, 4),
                            "applicability_mult": mult, "shock_quote": imp.quote, "shock_why": imp.why, "dep_why": dep.why if dep else [],
                            "flags": imp.flags})
        drivers.sort(key=lambda x: -x["m_final"])
        r = aggregate([x["m_final"] for x in drivers], self.fc["aggregation"], self.fc["beta"])
        return r, drivers

    # --- канал тегов (SPEC_tags.md: словарь + SPECIAL, эмбеддинги + NLI, без LLM) -----------------------
    def tag_channel(self, story: Story, profile: BusinessProfile, idf: Idf) -> tuple[float, dict]:
        """R_tag считает модуль tags_spec (SPEC_tags.md) — см. tags_spec_runtime.TagsSpecEngine.rate().
        `idf` здесь — старый индекс (news_rating.tags.Idf), больше не используется: у нового модуля свой idf
        по fixed_closed компаний (SPEC §7.3), параметр сохранён только для обратной совместимости сигнатуры."""
        try:
            engine = self.res.tags_spec()
        except TagsSpecUnavailable as e:
            self.obs.emit("warning", f"{profile.company_id} × {story.story_id}: модуль тегов не готов ({e})", level="warning")
            return 0.0, {"matched": [], "special": [], "audience_scope": story.audience_scope, "flag": "tags_spec_unavailable"}
        out = engine.rate(story, profile)
        if out is None:
            return 0.0, {"matched": [], "special": [], "audience_scope": story.audience_scope, "flag": "tags_spec_profile_invalid"}
        matched = [{"audience": [m.news_tag], "clause_score": round(m.m, 3),
                   "items": [{"news_tag": m.news_tag, "kind": m.kind, "basis": m.basis.kind, "detail": m.basis.detail,
                             **({"premise": m.basis.premise} if m.basis.premise else {})}]}
                  for m in out.matches]
        tag_info = {"matched": matched, "special": [], "audience_scope": story.audience_scope,
                   "rejected_specials": out.rejected_specials, "engine": "tags_spec"}
        return out.R, tag_info

    # --- канал инсайтов ---------------------------------------------------------------------------------
    def insight_candidates(self, story: Story, profile: BusinessProfile, idf: Idf) -> list[dict]:
        """Адресат инсайта — та же механика тегов, что и у сюжета (SPEC_tags.md), только на уровне одного инсайта."""
        ic = self.sc["insight_channel"]
        try:
            engine = self.res.tags_spec()
        except TagsSpecUnavailable:
            return []
        try:
            cp = engine.company_profile(profile)
        except Exception:  # noqa: BLE001 — профиль не прошёл валидацию (exclusive_group) — без кандидатов инсайтов
            return []
        out = []
        for ins in story.insights:
            if not ins.audience:        # без адресата — для всех: нейтральная релевантность
                rel = 0.5
            else:
                old_ids = _flatten_old_audience(ins.audience)
                fixed, specials = bridge_company_tags(old_ids, engine.tagdict)
                nt = build_news_tags(engine.specials, news_id=f"{story.story_id}:{ins.id}", fixed=fixed, special_texts=specials).tags
                rel = engine.comparator.compute_R(nt, cp, engine.idf(), company_id=profile.company_id).R
            if rel >= ic["candidate_min_tag_rel"]:
                out.append({"id": ins.id, "content": ins.content, "tag_rel": round(rel, 3)})
        out.sort(key=lambda x: -x["tag_rel"])
        return out[: ic["max_candidates"]]

    # --- свежесть ---------------------------------------------------------------------------------------
    def freshness(self, story: Story) -> float:
        fr = self.sc["freshness"]
        hl = fr["half_life_hours"].get(story.horizon, fr["half_life_hours"][fr["default_horizon"]])
        now = self.now or datetime.now(timezone.utc)
        lu = story.last_updated if story.last_updated.tzinfo else story.last_updated.replace(tzinfo=timezone.utc)
        hours = max(0.0, (now - lu).total_seconds() / 3600)
        return 0.5 ** (hours / hl)

    def _tier(self, s_pre: float, s: float) -> str:
        if s_pre < self.th["t_pre"] and s == s_pre:
            return "below_pre"
        return "critical" if s >= self.th["t_crit"] else "shown" if s >= self.th["t_floor"] else "below_floor"

    # --- основной расчёт --------------------------------------------------------------------------------
    def rate(self, story: Story, profile: BusinessProfile, idf: Idf, *, use_llm: bool = True, force: bool = False) -> RelevanceResult:
        """Одна пара «сюжет × компания»: своим вызовом LLM. Для массива сюжетов одной компании — rate_many (вызовы агрегируются)."""
        done, ctx = self._prepare(story, profile, idf, use_llm, force)
        if done is not None:
            return done
        out, err, info = None, None, None
        if ctx["wants_llm"]:
            n0 = len(self.llm.calls)
            try:
                out = self._pair_analysis(story, profile, ctx["drivers"], ctx["cands"])
                info = self._llm_info(self.llm.calls[n0:], 1)
            except Exception as e:  # noqa: BLE001 — бюджет, нет записи в replay, ошибка модели
                err = e
        return self._finish(ctx, out, err, info)

    def rate_many(self, stories: list[Story], profile: BusinessProfile, idf: Idf, *, use_llm: bool = True, force: bool = False,
                  workers: int = 1) -> list[RelevanceResult]:
        """Массив сюжетов одной компании. Без LLM считается как rate; пары, которым нужен анализ ИИ (S_pre ≥ t_pre), отправляются
        в LLM пачками по `llm.pair_batch_size` сюжетов в одном запросе: профиль компании и правила передаются один раз на пачку,
        а не на каждый сюжет. Пара, которую модель в ответе пропустила или оформила неверно, добирается обычным одиночным вызовом."""
        from concurrent.futures import ThreadPoolExecutor
        size = int(self.sc["llm"].get("pair_batch_size", 1))
        prepared = [self._prepare(s, profile, idf, use_llm, force) for s in stories]
        results: dict[str, RelevanceResult] = {}
        todo = []
        for story, (done, ctx) in zip(stories, prepared):
            if done is not None:
                results[story.story_id] = done
            elif ctx["wants_llm"] and size > 1:
                todo.append(ctx)
            else:
                results[story.story_id] = self.rate(story, profile, idf, use_llm=use_llm, force=force) if ctx["wants_llm"] else self._finish(ctx, None, None, None)
        batches = [todo[i:i + size] for i in range(0, len(todo), size)]

        def run(batch: list[dict]) -> list[RelevanceResult]:
            return self._rate_batch(batch, profile)
        with ThreadPoolExecutor(max(1, workers)) as ex:
            for part in ex.map(run, batches):
                for r in part:
                    results[r.story_id] = r
        return [results[s.story_id] for s in stories]

    def _prepare(self, story: Story, profile: BusinessProfile, idf: Idf, use_llm: bool, force: bool) -> tuple[RelevanceResult | None, dict | None]:
        """Всё, что считается без LLM: кэш, каналы, S_pre. Возвращает (готовый результат, None) либо (None, контекст для _finish)."""
        key = {"card_version": story.card_version, "analyzed_version": story.analyzed_version, "profile_version": profile.profile_version,
               "scoring": self.scoring_hash, "llm": bool(use_llm), "tags": TAGS_ENGINE}
        if not force:
            old = self.store.get_result(profile.company_id, story.story_id)
            if old and old.trace.get("key") == key and not (use_llm and "llm_skipped" in old.trace.get("flags", [])):
                return old, None
        cert = self.res.scales.value_of("certainty", story.certainty.get("level", self.res.scales.default("certainty")))
        r_fac0, drivers = self.factor_channel(story, profile)
        r_tag, tag_info = self.tag_channel(story, profile, idf)
        cands = self.insight_candidates(story, profile, idf)
        r_ins_pre = self.sc["insight_channel"]["pre_factor"] * max((c["tag_rel"] for c in cands), default=0.0)
        r_fac_pre = r_fac0 * cert
        s_pre = combine(self.w, r_fac_pre, r_ins_pre * cert, r_tag)
        self.obs.emit("rate", f"{profile.company_id} × {story.story_id}: R_factor={r_fac_pre:.2f} R_tag={r_tag:.2f} R_ins_pre={r_ins_pre:.2f} → S_pre={s_pre:.2f}",
                      company=profile.company_id, story=story.story_id, s_pre=round(s_pre, 3), r_factor=round(r_fac_pre, 3), r_tag=round(r_tag, 3),
                      r_ins_pre=round(r_ins_pre, 3))
        needs_llm = s_pre >= self.th["t_pre"]
        return None, {"story": story, "profile": profile, "key": key, "cert": cert, "drivers": drivers, "tag_info": tag_info, "cands": cands,
                      "r_tag": r_tag, "r_ins_pre": r_ins_pre, "r_fac_pre": r_fac_pre, "s_pre": s_pre, "needs_llm": needs_llm,
                      "wants_llm": needs_llm and use_llm and self.llm is not None and self.llm.enabled}

    @staticmethod
    def _llm_info(calls: list[dict], share: int) -> dict:
        """Расход LLM на пару; в пачке из `share` пар общий вызов делится между ними поровну."""
        return {"called": True, "calls": len(calls), "tokens": round(sum(c["tokens_in"] + c["tokens_out"] for c in calls) / share),
                "cost_rub": round(sum(c["cost_rub"] for c in calls) / share, 4), "cached": all(c["cached"] for c in calls) if calls else False,
                **({"batch": share} if share > 1 else {})}

    def _finish(self, ctx: dict, out: PairOut | None, err: Exception | None, info: dict | None) -> RelevanceResult:
        """Итог пары: применяет ответ LLM (если он есть) и сохраняет результат."""
        story, profile, key, cert = ctx["story"], ctx["profile"], ctx["key"], ctx["cert"]
        drivers, cands, r_tag, s_pre = ctx["drivers"], ctx["cands"], ctx["r_tag"], ctx["s_pre"]
        r_ins_pre, r_fac_pre = ctx["r_ins_pre"], ctx["r_fac_pre"]
        flags: list[str] = list(story.flags)
        llm_info = {"called": False, "calls": 0, "tokens": 0, "cost_rub": 0.0}
        direction, note, needs_review = None, "", False
        r_fac, r_ins = r_fac_pre, r_ins_pre * cert
        insights_out: list[dict] = [{"id": c["id"], "content": c["content"], "tag_rel": c["tag_rel"], "grade": None} for c in cands]
        s = s_pre
        if ctx["needs_llm"]:
            if out is not None:
                sc = self.res.scales
                app = {}
                for f in out.factors:
                    if f.factor in {d["factor"] for d in drivers}:
                        app[f.factor] = sc.value_of("factor_applicability", f.applicability)
                r_fac_v, drivers = self.factor_channel(story, profile, {d["factor"]: app.get(d["factor"], sc.value_of("factor_applicability", sc.default("factor_applicability")))
                                                                       for d in drivers})
                by_f = {f.factor: f for f in out.factors}
                for d in drivers:
                    pf = by_f.get(d["factor"])
                    d.update({"applicability": pf.applicability if pf else None, "direction": pf.direction if pf else None,
                              "llm_why": pf.why if pf else "", "llm_basis": pf.basis if pf else []})
                grades = []
                by_i = {i.id: i for i in out.insights}
                for it in insights_out:
                    pi = by_i.get(it["id"])
                    g = sc.value_of("insight_grade", pi.grade) if pi else 0.0
                    grades.append(g)
                    it.update({"grade": pi.grade if pi else 0, "grade_value": g, "conditions": pi.conditions if pi else "",
                               "action": pi.action if pi else "", "basis": pi.basis if pi else []})
                r_fac = r_fac_v * cert
                r_ins = aggregate(grades, self.sc["insight_channel"]["aggregation"], self.sc["insight_channel"]["beta"]) * cert
                s = combine(self.w, r_fac, r_ins, r_tag)
                direction, note = out.overall.direction, out.overall.note
                if direction == "neutral" and out.factors and all(f.applicability == 0 for f in out.factors) and s_pre >= self.th["t_floor"]:
                    needs_review = True
                llm_info = info or llm_info | {"called": True}
            else:
                flags.append("llm_skipped")
                if err is not None:
                    self.obs.emit("warning", f"{profile.company_id} × {story.story_id}: LLM-анализ пропущен ({type(err).__name__}: {err})", level="warning",
                                  company=profile.company_id, story=story.story_id)
        pre_only = not llm_info["called"]
        tier = self._tier(s_pre, s)
        fresh = self.freshness(story)
        res = RelevanceResult(
            story_id=story.story_id, company_id=profile.company_id, card_version=story.card_version, profile_version=profile.profile_version,
            S_pre=round(s_pre, 4), S=round(s, 4), tier=tier, needs_review=needs_review,
            channels={"R_factor": round(r_fac, 4), "R_ins": round(r_ins, 4), "R_tag": round(r_tag, 4), "R_ins_pre": round(r_ins_pre * cert, 4)},
            weights=self.w, certainty_mult=cert, drivers=drivers, tags=ctx["tag_info"], insights=insights_out,
            direction=direction, direction_note=note, llm=llm_info, importance_prior=story.importance_prior, freshness=round(fresh, 4),
            rank=round(s * fresh, 4), computed_at=datetime.now(timezone.utc),
            trace={"key": key, "flags": flags, "story_articles": [a.article_id for a in story.articles],
                   "evidence_quotes": [d["shock_quote"] for d in drivers if d["shock_quote"]][:6],
                   "profile_evidence": sorted({w for d in drivers for w in d.get("dep_why", [])})[:8], "pre_only": pre_only})
        self.store.save_result(res)
        self.obs.emit("rate", f"{profile.company_id} × {story.story_id}: S={s:.2f} ({tier})" + (f", {direction}" if direction else ""),
                      company=profile.company_id, story=story.story_id, s=round(s, 3), tier=tier, direction=direction, llm=llm_info["called"])
        return res

    def _rate_batch(self, batch: list[dict], profile: BusinessProfile) -> list[RelevanceResult]:
        """Пачка пар одной компании — один запрос к LLM; ответы, не прошедшие проверку, добираются одиночными вызовами."""
        outs: dict[str, PairOut] = {}
        info = None
        n0 = len(self.llm.calls)
        try:
            outs = self._pair_analysis_batch(batch, profile)
            tag = f"pairs:{profile.company_id}:"
            info = self._llm_info([c for c in self.llm.calls[n0:] if c["tag"].startswith(tag)], len(batch))
        except Exception as e:  # noqa: BLE001 — пачка не получилась целиком (нет записи в replay, бюджет, ошибка модели)
            self.obs.emit("warning", f"{profile.company_id}: пакетный анализ {len(batch)} сюжетов не удался ({type(e).__name__}: {str(e)[:160]}) — по одному",
                          level="warning", company=profile.company_id)
        res = []
        for ctx in batch:
            sid = ctx["story"].story_id
            if sid in outs:
                res.append(self._finish(ctx, outs[sid], None, info))
                continue
            n1 = len(self.llm.calls)
            try:
                out = self._pair_analysis(ctx["story"], profile, ctx["drivers"], ctx["cands"])
                res.append(self._finish(ctx, out, None, self._llm_info(self.llm.calls[n1:], 1)))
            except Exception as e:  # noqa: BLE001
                res.append(self._finish(ctx, None, e, None))
        return res

    def _pair_checks(self):
        """Проверка ответа по шкалам и безопасная подстановка (общие для одиночного и пакетного анализа пары)."""
        sc = self.res.scales

        def validate(o: PairOut) -> list[str]:
            e = []
            for f in o.factors:
                if not sc.valid("factor_applicability", f.applicability):
                    e.append(f"{f.factor}: applicability {f.applicability!r} вне шкалы")
                if not sc.valid("direction", f.direction):
                    e.append(f"{f.factor}: direction {f.direction!r} вне шкалы")
            for i in o.insights:
                if not sc.valid("insight_grade", i.grade):
                    e.append(f"{i.id}: grade {i.grade!r} вне шкалы")
            if not sc.valid("direction", o.overall.direction):
                e.append(f"overall.direction {o.overall.direction!r} вне шкалы")
            return e

        def coerce(o: PairOut) -> PairOut:
            for f in o.factors:
                f.applicability = sc.coerce("factor_applicability", f.applicability)[0]
                f.direction = sc.coerce("direction", f.direction)[0]
            for i in o.insights:
                i.grade = sc.coerce("insight_grade", i.grade)[0]
            o.overall.direction = sc.coerce("direction", o.overall.direction)[0]
            return o
        return validate, coerce

    def _pair_payload(self, story: Story, drivers: list[dict], cands: list[dict]) -> tuple[dict, list[dict]]:
        sdesc = {"title": story.title, "lead": story.lead, "certainty": story.certainty.get("label"), "event_type": story.event_type,
                 "facts": [{"text": f.text, "quote": f.quote} for f in story.facts[:8]]}
        drv = [{"factor": d["factor"], "name": d["name"], "сила влияния сюжета": f"{d['shock_level']} ({d['shock']})",
                "зависимость компании": f"{d['dep_level']} ({d['dep']}, {d['dep_confidence']})", "основания зависимости": d["dep_why"][:3],
                "цитата": d["shock_quote"]} for d in drivers[: self.fc["max_factors_per_story"]]]
        return sdesc, drv

    def _pair_cleanup(self, out: PairOut, drivers: list[dict], cands: list[dict]) -> PairOut:
        sc = self.res.scales
        for f in out.factors:       # applicability ≥ 2 без основания — на шаг ниже
            if f.applicability >= 2 and not f.basis:
                f.applicability = sc.step("factor_applicability", f.applicability, -1)
        for i in out.insights:
            if i.grade >= 2 and not i.basis:
                i.grade = sc.step("insight_grade", i.grade, -1)
        dr_ids, ins_ids = {d["factor"] for d in drivers}, {c["id"] for c in cands}
        out.factors = [f for f in out.factors if f.factor in dr_ids]
        out.insights = [i for i in out.insights if i.id in ins_ids]
        return out

    def _pair_analysis(self, story: Story, profile: BusinessProfile, drivers: list[dict], cands: list[dict]) -> PairOut:
        validate, coerce = self._pair_checks()
        sdesc, drv = self._pair_payload(story, drivers, cands)
        out = self.llm.structured("pair_analysis", "pair_analysis", PairOut, tag=f"pair:{profile.company_id}:{story.story_id}", validate=validate, coerce=coerce,
                                  profile=profile_text(self.res, profile), story=sdesc, drivers=drv or "(факторов нет)", insights=cands or "(нет)")
        return self._pair_cleanup(out, drivers, cands)

    def _pair_analysis_batch(self, batch: list[dict], profile: BusinessProfile) -> dict[str, PairOut]:
        """Несколько сюжетов одной компании — одним запросом. Возвращает только пары, чей ответ прошёл проверку по шкалам."""
        validate, _ = self._pair_checks()
        pairs = []
        for ctx in batch:
            sdesc, drv = self._pair_payload(ctx["story"], ctx["drivers"], ctx["cands"])
            pairs.append({"story_id": ctx["story"].story_id, "story": sdesc, "drivers": drv or "(факторов нет)", "insights": ctx["cands"] or "(нет)"})
        by_ctx = {c["story"].story_id: c for c in batch}

        def validate_all(o: BatchOut) -> list[str]:
            errs = [f"story_id {p.story_id!r} нет в запросе" for p in o.pairs if p.story_id not in by_ctx]
            for p in o.pairs:
                errs += [f"{p.story_id}: {e}" for e in validate(PairOut(factors=p.factors, insights=p.insights, overall=p.overall))]
            return errs

        def keep_valid(o: BatchOut) -> BatchOut:
            o.pairs = [p for p in o.pairs if p.story_id in by_ctx and not validate(PairOut(factors=p.factors, insights=p.insights, overall=p.overall))]
            return o
        out = self.llm.structured("pair_analysis_batch", "pair_analysis_batch", BatchOut, tag=f"pairs:{profile.company_id}:{len(batch)}:{batch[0]['story'].story_id}",
                                  validate=validate_all, coerce=keep_valid, profile=profile_text(self.res, profile), pairs=pairs)
        res: dict[str, PairOut] = {}
        for p in out.pairs:
            ctx = by_ctx.get(p.story_id)
            if ctx is not None and p.story_id not in res:
                res[p.story_id] = self._pair_cleanup(PairOut(factors=p.factors, insights=p.insights, overall=p.overall), ctx["drivers"], ctx["cands"])
        return res
