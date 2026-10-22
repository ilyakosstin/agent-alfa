"""Постобработка после валидатора: важность считает код, не модель (SPEC §7, §8)."""
from __future__ import annotations

from .deps import AgentDeps
from .schemas import Digest, SkippedItem


def finalize_digest(deps: AgentDeps, d: Digest) -> Digest:
    b = deps.companies.get(deps.company_id)
    d.company_id, d.user_role, d.question, d.generated_at = deps.company_id, deps.user_role, deps.question, deps.now
    kept, skipped = [], list(d.considered_but_skipped)
    for it in d.items:
        used = {r for grp in (it.what_happened, it.why_it_matters, it.consequences, it.bank_view) for c in grp for r in c.refs}
        it.basis = list(dict.fromkeys(it.basis + sorted(used)))
        a = deps.article_by_ref(it.sources[0])
        heur = deps.scorer.score(b, a, deps.user_role) if a and a.header and b else None
        h = heur.importance if heur else 0.0
        it.importance = deps.scorer.final_importance(h, it.llm_relevance, it.llm_impact, it.llm_confidence)
        it.importance_breakdown = (heur.breakdown if heur else {}) | {
            "heuristic": h, "llm_relevance": it.llm_relevance, "llm_impact": it.llm_impact,
            "llm_confidence": it.llm_confidence}
        if it.importance < deps.cfg.digest.min_importance:
            skipped.append(SkippedItem(source=it.sources[0], reason=f"importance {it.importance:.2f} < "
                                                                   f"{deps.cfg.digest.min_importance}"))
        else:
            kept.append(it)
    kept.sort(key=lambda x: -x.importance)
    d.items, d.considered_but_skipped = kept[:deps.cfg.digest.max_items], skipped
    return d
