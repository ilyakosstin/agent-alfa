"""Построение BusinessProfile из ответов анкеты (SPEC §5): правила → SPECIAL/описание (LLM) → зависимость от факторов."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel

from .embeddings import Embedder
from .llm import Llm
from .models import BusinessProfile, CompanyTag, SpecialItem
from .observer import NULL, Observer
from .profile import apply_answers, completeness, describe_answers
from .resources import Resources
from .sens import build_dependency, industry_prior


class SpecialOut(BaseModel):
    description: str = ""
    special: list[dict] = []
    suggested_tags: list[dict] = []


def profile_text(res: Resources, p: BusinessProfile) -> str:
    """Читаемое представление профиля для промптов (без вектора, с id вопросов для basis)."""
    lines = [f"Компания: {p.name or p.company_id}", f"Описание: {p.description or '—'}", "Ответы анкеты:", describe_answers(res, p.answers)]
    if p.special:
        lines.append("Особенности (SPECIAL): " + " | ".join(s.text for s in p.special))
    if p.tags:
        lines.append("Теги: " + ", ".join(t.tag + (f"[{t.role}]" if t.role else "") for t in p.tags))
    return "\n".join(lines)


def build_profile(res: Resources, company_id: str, answers: dict[str, Any], *, name: str = "", llm: Llm | None = None,
                  embedder: Embedder | None = None, prev: BusinessProfile | None = None, obs: Observer = NULL) -> BusinessProfile:
    obs.emit("onboard", f"{company_id}: применяю ответы анкеты ({len(answers)} вопросов)", company=company_id)
    d = apply_answers(res, answers)
    for e in d.errors:
        obs.emit("warning", f"{company_id}: {e}", level="warning", company=company_id)
    compl, missing = completeness(res, d.answered)
    flags: list[str] = []
    tags = list(d.tags.values())
    obs.emit("onboard", f"{company_id}: правила дали {len(tags)} тегов и {len(d.rule_dep)} уровней зависимости",
             company=company_id, tags=[t.tag for t in tags], rule_dependency={f: v["level"] for f, v in d.rule_dep.items()})

    prof = BusinessProfile(company_id=company_id, name=name or (prev.name if prev else ""), answers=answers, completeness=round(compl, 3),
                           missing_blocks=missing, tags=tags, created_at=datetime.now(timezone.utc),
                           profile_version=(prev.profile_version + 1) if prev else 1)

    # SPECIAL + описание + предложения тегов (LLM)
    free = answers.get("Q24") or ""
    max_special = res.tags_doc["special"]["max_per_company"]
    max_chars = res.tags_doc["special"]["max_chars"]
    if llm is not None and llm.enabled:
        try:
            out = llm.structured("special_extract", "special_extract", SpecialOut, tag=f"special_extract:{company_id}",
                                 answers=describe_answers(res, {k: v for k, v in answers.items() if k != "Q24"}), free_text=free or "(пусто)",
                                 max_chars=max_chars, max_special=max_special, tags_brief=res.tags_brief())
            prof.description = out.description.strip()
            for s in out.special[:max_special]:
                txt = str(s.get("text", "")).strip()[:max_chars]
                if txt:
                    prof.special.append(SpecialItem(text=txt, evidence=[f"Q24: {s.get('evidence', '')}"], source="llm"))
            for st in out.suggested_tags:
                t, lvl = st.get("tag"), st.get("level")
                if t in res.tree.parent and res.scales.valid("tag_confidence", lvl):
                    if lvl >= 2:      # предположения (уровень 1) в профиль не попадают
                        conf = res.scales.value_of("tag_confidence", lvl)
                        if not any(x.tag == t for x in prof.tags):
                            prof.tags.append(CompanyTag(tag=t, weight=1.0, confidence=conf, source="llm", evidence=[f"Q24: {st.get('evidence', '')}"]))
                    else:
                        prof.suggested_tags.append(st)
        except Exception as e:  # noqa: BLE001
            flags.append("special_skipped")
            obs.emit("warning", f"{company_id}: SPECIAL/описание не получены ({type(e).__name__}: {e})", level="warning", company=company_id)
    else:
        flags.append("special_skipped")
    if not prof.description:
        ind = [res.tree.tags[t.tag]["name"] for t in prof.tags if res.tree.facet.get(t.tag) == "INDUSTRY"]
        prof.description = f"{prof.name or company_id}: " + (", ".join(ind) if ind else "описание не задано")
    obs.emit("onboard", f"{company_id}: SPECIAL = {len(prof.special)}", company=company_id, special=[s.text for s in prof.special])

    # эмбеддинги SPECIAL и описания (для канала тегов, §9.4)
    if embedder is not None and embedder.available:
        texts = [s.text for s in prof.special] + [prof.description]
        vecs = embedder.embed(texts)
        if vecs is not None:
            for s, v in zip(prof.special, vecs):
                s.embedding = [round(float(x), 5) for x in v]
            prof.description_embedding = [round(float(x), 5) for x in vecs[-1]]
            prof.embedder = embedder.name
    else:
        flags.append("no_embeddings")

    # зависимость от факторов
    prior = industry_prior(res, prof.tags)
    obs.emit("onboard", f"{company_id}: отраслевой приор покрывает {len(prior)} факторов", company=company_id, prior=prior)
    dep, f2 = build_dependency(res, llm, profile_text(res, prof), d.rule_dep, prior, obs)
    prof.dependency = dep
    prof.low_confidence_factors = [f for f, e in dep.items() if e.confidence == "low" and e.level >= 3]
    prof.flags = flags + f2
    top = sorted(dep.items(), key=lambda kv: -kv[1].level)[:8]
    obs.emit("onboard", f"{company_id}: профиль готов, зависимость от {len(dep)} факторов", company=company_id,
             top=[{"factor": f, "level": e.level, "confidence": e.confidence} for f, e in top], flags=prof.flags)
    return prof
