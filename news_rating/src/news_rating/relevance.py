"""Полная релевантность сюжета для компании (SPEC §9–§12): каналы тегов, факторов, инсайтов; S_pre → LLM-анализ пары → S."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

from pydantic import BaseModel

from .embeddings import Embedder, cosine
from .llm import Llm
from .models import BusinessProfile, RelevanceResult, Story
from .observer import NULL, Observer
from .onboard import profile_text
from .resources import Resources
from .tags import Idf, clause_score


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


class Rater:
    def __init__(self, res: Resources, store, llm: Llm | None, embedder: Embedder | None, obs: Observer = NULL, now: datetime | None = None):
        self.res, self.store, self.llm, self.emb, self.obs = res, store, llm, embedder, obs
        self.now = now
        self.sc = res.scoring
        self.fc = self.sc["factor_channel"]
        self.w = self.sc["channels"]
        self.th = self.sc["thresholds"]
        self.scoring_hash = hashlib.sha256((json.dumps(self.sc, sort_keys=True) + json.dumps(res.scales.data, sort_keys=True)).encode()).hexdigest()[:12]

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

    # --- канал тегов ------------------------------------------------------------------------------------
    def _special_thr(self) -> dict | None:
        sp = self.sc["tag_channel"]["special"]
        if sp.get("mode") != "embedding" or self.emb is None or not self.emb.available:
            return None
        return sp["thresholds"].get(self.emb.name)

    @staticmethod
    def _step(cos: float, thr: dict) -> float:
        return 1.0 if cos >= thr["hi"] else 0.5 if cos >= thr["lo"] else 0.0

    def tag_channel(self, story: Story, profile: BusinessProfile, idf: Idf) -> tuple[float, dict]:
        tc = self.sc["tag_channel"]
        ctags = [t.model_dump() for t in profile.tags]
        clauses, matched = [], []
        for clause in story.audience:
            sc_, items = clause_score(self.res.tree, clause, ctags, idf, tc["role_mismatch_factor"])
            if clause and all(self.res.tree.facet.get(it["tag"]) == "PROPERTY" for it in clause):
                sc_ *= tc.get("property_only_clause_factor", 1.0)         # «все компании с общим свойством» — слабая адресация
            matched.append({"audience": [it["tag"] for it in clause], "clause_score": round(sc_, 3), "items": items})
            clauses.append(sc_)
        special = []
        thr = self._special_thr()
        flag = None
        if thr and (story.special_embeddings or profile.special or story.embedding):
            if profile.embedder and profile.embedder != self.emb.name:
                flag = "special_embedder_mismatch"
            else:
                for txt, vec in zip(story.special_audience, story.special_embeddings):
                    best, why = 0.0, ""
                    for sp in profile.special:
                        if sp.embedding:
                            c = cosine(vec, sp.embedding)
                            sc_ = self._step(c, thr)
                            if sc_ > best or not why:
                                best, why = max(best, sc_), f"SPECIAL компании «{sp.text[:60]}» cos={c:.2f}"
                    if profile.description_embedding:
                        c = cosine(vec, profile.description_embedding)
                        sc_ = self._step(c, thr) * tc["special"]["description_factor"]
                        if sc_ > best:
                            best, why = sc_, f"описание компании cos={c:.2f}"
                    special.append({"kind": "story_special", "text": txt, "score": best, "why": why})
                    clauses.append(best)
                if story.embedding and story.embedder == self.emb.name:
                    for sp in profile.special:
                        if sp.embedding:
                            c = cosine(story.embedding, sp.embedding)
                            sc_ = self._step(c, thr) * tc["special"]["weight"]
                            special.append({"kind": "company_special", "text": sp.text, "cos": round(c, 3), "score": sc_})
                            clauses.append(sc_)
        r = max(clauses, default=0.0)
        return r, {"matched": matched, "special": special, "audience_scope": story.audience_scope, **({"flag": flag} if flag else {})}

    # --- канал инсайтов ---------------------------------------------------------------------------------
    def insight_candidates(self, story: Story, profile: BusinessProfile, idf: Idf) -> list[dict]:
        ic = self.sc["insight_channel"]
        ctags = [t.model_dump() for t in profile.tags]
        out = []
        for ins in story.insights:
            if not ins.audience:        # без адресата — для всех: нейтральная релевантность
                rel = 0.5
            else:
                rel = max(clause_score(self.res.tree, cl, ctags, idf, self.sc["tag_channel"]["role_mismatch_factor"])[0] for cl in ins.audience)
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
        key = {"card_version": story.card_version, "analyzed_version": story.analyzed_version, "profile_version": profile.profile_version,
               "scoring": self.scoring_hash, "llm": bool(use_llm)}
        if not force:
            old = self.store.get_result(profile.company_id, story.story_id)
            if old and old.trace.get("key") == key and not (use_llm and "llm_skipped" in old.trace.get("flags", [])):
                return old
        cert = self.res.scales.value_of("certainty", story.certainty.get("level", self.res.scales.default("certainty")))
        r_fac0, drivers = self.factor_channel(story, profile)
        r_tag, tag_info = self.tag_channel(story, profile, idf)
        cands = self.insight_candidates(story, profile, idf)
        r_ins_pre = self.sc["insight_channel"]["pre_factor"] * max((c["tag_rel"] for c in cands), default=0.0)
        r_fac_pre = r_fac0 * cert
        s_pre = combine(self.w, r_fac_pre, r_ins_pre * cert, r_tag)
        flags: list[str] = list(story.flags)
        llm_info = {"called": False, "calls": 0, "tokens": 0, "cost_rub": 0.0}
        direction, note, needs_review = None, "", False
        r_fac, r_ins = r_fac_pre, r_ins_pre * cert
        insights_out: list[dict] = [{"id": c["id"], "content": c["content"], "tag_rel": c["tag_rel"], "grade": None} for c in cands]
        s = s_pre
        self.obs.emit("rate", f"{profile.company_id} × {story.story_id}: R_factor={r_fac_pre:.2f} R_tag={r_tag:.2f} R_ins_pre={r_ins_pre:.2f} → S_pre={s_pre:.2f}",
                      company=profile.company_id, story=story.story_id, s_pre=round(s_pre, 3), r_factor=round(r_fac_pre, 3), r_tag=round(r_tag, 3),
                      r_ins_pre=round(r_ins_pre, 3))
        if s_pre >= self.th["t_pre"]:
            if use_llm and self.llm is not None and self.llm.enabled:
                n0 = len(self.llm.calls)
                try:
                    out = self._pair_analysis(story, profile, drivers, cands)
                    app = {}
                    sc = self.res.scales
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
                    ll = self.llm.calls[n0:]
                    llm_info = {"called": True, "calls": len(ll), "tokens": sum(c["tokens_in"] + c["tokens_out"] for c in ll),
                                "cost_rub": round(sum(c["cost_rub"] for c in ll), 4), "cached": all(c["cached"] for c in ll) if ll else False}
                except Exception as e:  # noqa: BLE001 — бюджет, нет записи в replay, ошибка модели
                    flags.append("llm_skipped")
                    self.obs.emit("warning", f"{profile.company_id} × {story.story_id}: LLM-анализ пропущен ({type(e).__name__}: {e})", level="warning",
                                  company=profile.company_id, story=story.story_id)
            else:
                flags.append("llm_skipped")
        pre_only = not llm_info["called"]
        tier = self._tier(s_pre, s)
        fresh = self.freshness(story)
        res = RelevanceResult(
            story_id=story.story_id, company_id=profile.company_id, card_version=story.card_version, profile_version=profile.profile_version,
            S_pre=round(s_pre, 4), S=round(s, 4), tier=tier, needs_review=needs_review,
            channels={"R_factor": round(r_fac, 4), "R_ins": round(r_ins, 4), "R_tag": round(r_tag, 4), "R_ins_pre": round(r_ins_pre * cert, 4)},
            weights=self.w, certainty_mult=cert, drivers=drivers, tags=tag_info, insights=insights_out,
            direction=direction, direction_note=note, llm=llm_info, importance_prior=story.importance_prior, freshness=round(fresh, 4),
            rank=round(s * fresh, 4), computed_at=datetime.now(timezone.utc),
            trace={"key": key, "flags": flags, "story_articles": [a.article_id for a in story.articles],
                   "evidence_quotes": [d["shock_quote"] for d in drivers if d["shock_quote"]][:6],
                   "profile_evidence": sorted({w for d in drivers for w in d.get("dep_why", [])})[:8], "pre_only": pre_only})
        self.store.save_result(res)
        self.obs.emit("rate", f"{profile.company_id} × {story.story_id}: S={s:.2f} ({tier})" + (f", {direction}" if direction else ""),
                      company=profile.company_id, story=story.story_id, s=round(s, 3), tier=tier, direction=direction, llm=llm_info["called"])
        return res

    def _pair_analysis(self, story: Story, profile: BusinessProfile, drivers: list[dict], cands: list[dict]) -> PairOut:
        sc = self.res.scales
        dr_ids = {d["factor"] for d in drivers}
        ins_ids = {c["id"] for c in cands}
        flags = []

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
            flags.append("scale_fallback")
            return o

        sdesc = {"title": story.title, "lead": story.lead, "certainty": story.certainty.get("label"), "event_type": story.event_type,
                 "facts": [{"text": f.text, "quote": f.quote} for f in story.facts[:8]]}
        drv = [{"factor": d["factor"], "name": d["name"], "сила влияния сюжета": f"{d['shock_level']} ({d['shock']})",
                "зависимость компании": f"{d['dep_level']} ({d['dep']}, {d['dep_confidence']})", "основания зависимости": d["dep_why"][:3],
                "цитата": d["shock_quote"]} for d in drivers[: self.fc["max_factors_per_story"]]]
        out = self.llm.structured("pair_analysis", "pair_analysis", PairOut, tag=f"pair:{profile.company_id}:{story.story_id}", validate=validate, coerce=coerce,
                                  profile=profile_text(self.res, profile), story=sdesc, drivers=drv or "(факторов нет)", insights=cands or "(нет)")
        for f in out.factors:       # applicability ≥ 2 без основания — на шаг ниже
            if f.applicability >= 2 and not f.basis:
                f.applicability = sc.step("factor_applicability", f.applicability, -1)
        for i in out.insights:
            if i.grade >= 2 and not i.basis:
                i.grade = sc.step("insight_grade", i.grade, -1)
        out.factors = [f for f in out.factors if f.factor in dr_ids]
        out.insights = [i for i in out.insights if i.id in ins_ids]
        return out
