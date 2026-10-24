"""Зависимость компании от факторов (SPEC §8): правила анкеты → отраслевой приор → LLM; слияние на дискретной шкале."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from .llm import Llm
from .models import DependencyEntry
from .observer import NULL, Observer
from .resources import Resources


class SensFactor(BaseModel):
    factor: str
    level: int
    why: str = ""
    basis: list[str] = []


class SensOut(BaseModel):
    factors: list[SensFactor] = []


def industry_prior(res: Resources, tags: list[Any]) -> dict[str, int]:
    """Приор по отраслевым тегам компании: наследуется вниз по дереву, при нескольких направлениях — взвешенная сумма значений
    шкалы, округляется к ближайшему уровню."""
    ind = [t for t in tags if res.tree.facet.get(t.tag) == "INDUSTRY"]
    if not ind:
        return {}
    tot_w = sum(t.weight for t in ind) or 1.0
    acc: dict[str, float] = {}
    for t in ind:
        eff: dict[str, int] = {}
        for anc in reversed([t.tag, *res.tree.ancestors(t.tag)]):       # от корня к тегу: дочерний переопределяет родителя
            eff.update(res.priors.get(anc, {}))
        for f, lvl in eff.items():
            acc[f] = acc.get(f, 0.0) + (t.weight / tot_w) * res.scales.value_of("dependency_level", lvl)
    out = {f: res.scales.level_for_value("dependency_level", v) for f, v in acc.items() if v > 0}
    return {f: l for f, l in out.items() if l > 0}


def _cap_level(res: Resources, level: int, cap_value: float) -> int:
    while level > 0 and res.scales.value_of("dependency_level", level) > cap_value:
        level = res.scales.step("dependency_level", level, -1)
    return level


def merge_dependency(res: Resources, rule: dict[str, dict], prior: dict[str, int], llm_out: SensOut | None) -> dict[str, DependencyEntry]:
    sc = res.scales
    cap = res.scoring["factor_channel"]["category_sens_cap"]
    llm_map = {f.factor: f for f in (llm_out.factors if llm_out else []) if f.factor in res.factors}
    out: dict[str, DependencyEntry] = {}
    for fid in res.factors:
        r = rule.get(fid, {}).get("level")
        p = prior.get(fid)
        base = max([x for x in (r, p) if x is not None], default=None)
        lf = llm_map.get(fid)
        sources, why = [], list(rule.get(fid, {}).get("why", []))
        if r is not None:
            sources.append("rule")
        if p is not None:
            sources.append("prior")
            why.append(f"отраслевой приор → {p}")
        lvl = base
        conf = "high" if r is not None else "medium" if p is not None else "low"
        if lf is not None:
            llm_l = lf.level if sc.valid("dependency_level", lf.level) else sc.default("dependency_level")
            if base is None:
                lvl = llm_l if lf.basis else sc.step("dependency_level", llm_l, -1)     # без основания — на шаг ниже
            else:
                lvl = max(sc.step("dependency_level", base, -1), min(sc.step("dependency_level", base, 1), llm_l))
                if r is not None and lvl < r:
                    lvl = r
            sources.append("llm")
            if lf.why:
                why.append(f"ИИ: {lf.why}")
        if lvl is None or lvl <= 0:
            continue
        if res.is_category(fid):
            lvl = _cap_level(res, lvl, cap)
            if lvl <= 0:
                continue
        out[fid] = DependencyEntry(level=lvl, value=sc.value_of("dependency_level", lvl), confidence=conf, source=sources, why=why[:6],
                                   rule_level=r, prior_level=p, llm_level=lf.level if lf else None)
    return out


def build_dependency(res: Resources, llm: Llm | None, profile_text: str, rule: dict[str, dict], prior: dict[str, int],
                     obs: Observer = NULL) -> tuple[dict[str, DependencyEntry], list[str]]:
    flags: list[str] = []
    llm_out: SensOut | None = None
    if llm is not None and llm.enabled:
        baseline = {f: {"rule": rule.get(f, {}).get("level"), "prior": prior.get(f)} for f in sorted(set(rule) | set(prior))}
        sc = res.scales

        def validate(o: SensOut) -> list[str]:
            return [f"{x.factor}: неизвестный фактор" for x in o.factors if x.factor not in res.factors] + \
                   [f"{x.factor}: level {x.level} вне шкалы" for x in o.factors if not sc.valid("dependency_level", x.level)]

        def coerce(o: SensOut) -> SensOut:
            flags.append("scale_fallback")
            return SensOut(factors=[SensFactor(factor=x.factor, level=sc.coerce("dependency_level", x.level)[0], why=x.why, basis=x.basis)
                                    for x in o.factors if x.factor in res.factors])

        try:
            llm_out = llm.structured("company_sens", "company_sens", SensOut, tag="company_sens", validate=validate, coerce=coerce,
                                     profile=profile_text, baseline=baseline)
        except Exception as e:  # noqa: BLE001 — профиль строится и без LLM
            flags.append("llm_skipped")
            obs.emit("warning", f"зависимость от факторов: LLM-шаг пропущен ({type(e).__name__}: {e})", level="warning")
    else:
        flags.append("llm_skipped")
    dep = merge_dependency(res, rule, prior, llm_out)
    return dep, flags
