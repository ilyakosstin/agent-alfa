"""Оценка важности «компания × статья» (SPEC §7). Компоненты — функции с декоратором @component;
набор, веса и параметры — в scoring.yaml."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from .schemas import Article, CompanyBundle
from .textnorm import tokens

Result = tuple[float, list[str]]
COMPONENTS: dict[str, Callable[["Company", Article, "Ctx"], Result]] = {}


def component(name: str):
    def deco(fn):
        COMPONENTS[name] = fn
        return fn
    return deco


Company = CompanyBundle


@dataclass
class Ctx:
    now: datetime
    user_role: str | None
    params: dict                       # components.<name> из scoring.yaml
    window_days: int
    macro: object                      # MacroRepo
    event_size: int = 1                # число источников в event_id
    shown_event_ids: set[str] = field(default_factory=set)
    current: str = ""                  # имя вычисляемого компонента

    @property
    def p(self) -> dict:
        return self.params.get(self.current, {})


@dataclass
class ScoreResult:
    importance: float
    breakdown: dict[str, float]
    reasons: list[str]
    gated: bool = False


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


# --------------------------------------------------------------------------- компоненты

@component("direct_match")
def direct_match(c: Company, a: Article, ctx: Ctx) -> Result:
    p, h, t = ctx.p, a.header, c.tags
    sc: dict[str, float] = {}
    reasons: list[str] = []

    # отрасль: код по префиксу > секция > ALL
    if h.okved_codes or h.okved_sections:
        code_hit = [x for x in h.okved_codes if any(cc == x or cc.startswith(x) or x.startswith(cc) for cc in t.okved_codes)]
        sec_hit = [s for s in h.okved_sections if s in t.okved_sections]
        if code_hit:
            sc["okved"], _ = 1.0, reasons.append(f"okved_code:{code_hit[0]}")
        elif sec_hit:
            sc["okved"], _ = 0.7, reasons.append(f"okved:{sec_hit[0]}")
        elif "ALL" in h.okved_sections:
            sc["okved"] = p.get("okved_all", 0.3)
            reasons.append("okved:ALL")
        else:
            sc["okved"] = 0.0
    if h.products_affected:
        hit = [x for x in h.products_affected if x in t.products]
        sc["products"] = len(hit) / len(h.products_affected)
        reasons += [f"product:{x}" for x in hit]
    if h.trade_countries:
        hit = [x for x in h.trade_countries if x in t.trade_countries]
        sc["trade_countries"] = len(hit) / len(h.trade_countries)
        reasons += [f"country:{x}" for x in hit]
    if h.regions:
        if any(r in t.regions for r in h.regions):
            sc["regions"] = 1.0
            reasons.append("region:" + next(r for r in h.regions if r in t.regions))
        elif "RU" in h.regions:
            sc["regions"] = p.get("region_ru", 0.5)
        else:
            sc["regions"] = 0.0
    if h.company_size_relevance:
        sc["size"] = 1.0 if t.size in h.company_size_relevance else 0.0
        if sc["size"]:
            reasons.append(f"size:{t.size}")
    if h.ownership_relevance:
        sc["ownership"] = 1.0 if t.ownership in h.ownership_relevance else 0.0
        if sc["ownership"]:
            reasons.append(f"ownership:{t.ownership}")

    w = p.get("axis_weights", {})
    tot = sum(w.get(k, 0) for k in sc)
    if not tot:
        return 0.0, reasons
    return _clamp(sum(w.get(k, 0) * v for k, v in sc.items()) / tot), reasons


@component("indirect_match")
def indirect_match(c: Company, a: Article, ctx: Ctx) -> Result:
    secs = [s for s in a.header.okved_sections if s != "ALL"]
    sup = sum(c.counterparties.suppliers_by_okved.get(s, 0) for s in secs)
    buy = sum(c.counterparties.buyers_by_okved.get(s, 0) for s in secs)
    reasons = [f"suppliers:{s}={c.counterparties.suppliers_by_okved[s]:.2f}" for s in secs
               if c.counterparties.suppliers_by_okved.get(s, 0) >= 0.05]
    reasons += [f"buyers:{s}={c.counterparties.buyers_by_okved[s]:.2f}" for s in secs
                if c.counterparties.buyers_by_okved.get(s, 0) >= 0.05]
    return _clamp(max(sup, buy) * ctx.p.get("scale", 1.5)), reasons


@component("sensitivity")
def sensitivity(c: Company, a: Article, ctx: Ctx) -> Result:
    p = ctx.p
    best, reasons = 0.0, []
    sections = c.tags.okved_sections[:1]
    for f in a.header.macro_factors:
        index = p.get("factor_to_index", {}).get(f)
        if not index:
            continue
        exposed = any(x in c.tags.products for x in p.get("exposure", {}).get(f, []))
        rows = [r for s in sections for r in ctx.macro.elasticities(s) if r["factor"] == index]
        if not rows:
            s = p.get("no_index_score", 0.3) if exposed else 0.0
        else:
            r = rows[0]
            s = min(1.0, abs(r["elasticity"]) / p.get("elasticity_cap", 1.0))
            if not r["significant"]:
                s *= p.get("insignificant_factor", 0.5)
            if not exposed:
                s *= p.get("no_exposure_factor", 0.4)
        if s > best:
            best, reasons = s, [f"sensitivity:{f}={s:.2f}" + (":exposed" if exposed else "")]
    return _clamp(best), reasons


@component("text_similarity")
def text_similarity(c: Company, a: Article, ctx: Ctx) -> Result:
    """Косинус tf-векторов title+summary статьи и narrative компании (позже — эмбеддинги)."""
    va, vb = Counter(tokens(f"{a.title} {a.header.summary}")), Counter(tokens(c.narrative))
    dot = sum(va[k] * vb[k] for k in va)
    na, nb = math.sqrt(sum(v * v for v in va.values())), math.sqrt(sum(v * v for v in vb.values()))
    if not na or not nb:
        return 0.0, []
    cos = dot / (na * nb)
    return _clamp(cos * ctx.p.get("scale", 3.0)), [f"text_sim:{cos:.2f}"] if cos > 0.05 else []


@component("news_strength")
def news_strength(c: Company, a: Article, ctx: Ctx) -> Result:
    p, h = ctx.p, a.header
    v = h.business_relevance * p.get("event_type", {}).get(h.event_type, 1.0) \
        * p.get("direction", {}).get(h.direction, 1.0) * p.get("horizon", {}).get(h.horizon, 1.0)
    return _clamp(v), [f"strength:{h.event_type}/{h.direction}"]


@component("source_quality")
def source_quality(c: Company, a: Article, ctx: Ctx) -> Result:
    p = ctx.p
    v, reasons = a.trust, [f"trust:{a.trust:.2f}"]
    if a.source_type in p.get("primary_types", []):
        v += p.get("primary_bonus", 0.15)
        reasons.append("primary_source")
    extra = min(p.get("max_cluster_bonus", 0.15), (ctx.event_size - 1) * p.get("per_extra_source", 0.05))
    if extra > 0:
        v += extra
        reasons.append(f"cluster:{ctx.event_size}")
    return _clamp(v), reasons


@component("freshness")
def freshness(c: Company, a: Article, ctx: Ctx) -> Result:
    age = max(0.0, (ctx.now - a.published_at).total_seconds() / 86400)
    return 0.5 ** (age / ctx.p.get("half_life_days", 5)), [f"age_days:{age:.1f}"]


@component("role_fit")
def role_fit(c: Company, a: Article, ctx: Ctx) -> Result:
    """Множитель (≥ 1 обычно), а не слагаемое."""
    p = ctx.p
    role = p.get(ctx.user_role or "default", {}) if ctx.user_role else {}
    m = [role.get("event_type", {}).get(a.header.event_type, 1.0)]
    m += [role.get("macro_factors", {}).get(f, 1.0) for f in a.header.macro_factors]
    v = _clamp(max(m), 0.0, p.get("max_multiplier", 1.3))
    return v, [f"role:{ctx.user_role}x{v:.2f}"] if v != 1.0 else []


@component("penalties")
def penalties(c: Company, a: Article, ctx: Ctx) -> Result:
    p, v, reasons = ctx.p, 0.0, []
    if a.event_id and a.event_id in ctx.shown_event_ids:
        v += p.get("shown_penalty", 0.5)
        reasons.append("already_shown")
    if a.facts:
        share = sum(f.kind != "fact" for f in a.facts) / len(a.facts)
        if share > p.get("opinion_threshold", 0.6):
            v += p.get("opinion_penalty", 0.15)
            reasons.append(f"opinions:{share:.2f}")
    if (ctx.now - a.published_at).days > ctx.window_days:
        v += p.get("outside_window_penalty", 0.3)
        reasons.append("outside_window")
    return _clamp(v), reasons


# --------------------------------------------------------------------------- скорер

class Scorer:
    def __init__(self, scoring: dict, news, companies, macro, now: datetime, window_days: int):
        self.cfg, self.news, self.companies, self.macro = scoring, news, companies, macro
        self.now, self.window_days = now, window_days
        for name in scoring["combine"]["weights"]:
            if name not in COMPONENTS:
                raise ValueError(f"scoring.yaml: неизвестный компонент {name}")

    def profile_for(self, role: str | None, profile: str | None = None) -> str:
        profiles = self.cfg.get("profiles", {})
        if profile:
            if profile not in profiles:
                raise ValueError(f"нет профиля скоринга {profile}")
            return profile
        return role if role in profiles else "default"

    def score(self, company: Company, article: Article, role: str | None = None,
              profile: str | None = None) -> ScoreResult:
        comb = dict(self.cfg["combine"])
        weights = {**comb["weights"], **self.cfg.get("profiles", {}).get(self.profile_for(role, profile), {}).get("weights", {})}
        since = self.now - timedelta(days=self.cfg["components"]["penalties"].get("shown_days", 14))
        shown = {x["event_id"] for x in self.companies.shown(company.company_id, since) if x.get("event_id")}
        ctx = Ctx(now=self.now, user_role=role, params=self.cfg["components"], window_days=self.window_days,
                  macro=self.macro, shown_event_ids=shown,
                  event_size=len(self.news.by_event(article.event_id)) if article.event_id and article.kind == "article" else 1)

        def run(name: str) -> Result:
            ctx.current = name
            return COMPONENTS[name](company, article, ctx)

        breakdown: dict[str, float] = {}
        reasons: list[str] = []
        for name in set(weights) | set(comb.get("multipliers", [])) | set(comb.get("subtract", [])) | set(comb["gate"]["components"]):
            s, r = run(name)
            breakdown[name] = round(s, 4)
            reasons += r

        gate = max(breakdown[n] for n in comb["gate"]["components"]) >= comb["gate"]["min_max"]
        total_w = sum(weights.values())
        base = sum(w * breakdown[n] for n, w in weights.items()) / total_w
        for n in comb.get("multipliers", []):
            base *= breakdown[n]
        for n in comb.get("subtract", []):
            base -= breakdown[n]
        imp = _clamp(base) if gate else 0.0
        return ScoreResult(round(imp, 4), breakdown, list(dict.fromkeys(reasons)), gated=not gate)

    def final_importance(self, heuristic: float, rel: float, impact: float, conf: float) -> float:
        f = self.cfg["final"]
        w = f["llm"]
        total = f["heuristic_weight"] + sum(w.values())
        return round((f["heuristic_weight"] * heuristic + w["relevance"] * rel + w["impact"] * impact
                      + w["confidence"] * conf) / total, 4)
