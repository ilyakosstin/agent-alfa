"""Оценка качества на эталонной разметке (mock/expectations.json): Precision@K, nDCG@10, Recall критичных, шум, стабильность."""
from __future__ import annotations

import math
from typing import Any

from .models import RelevanceResult


def ndcg(ranked_labels: list[int], all_labels: list[int], k: int = 10) -> float:
    dcg = sum((2 ** l - 1) / math.log2(i + 2) for i, l in enumerate(ranked_labels[:k]))
    ideal = sorted(all_labels, reverse=True)[:k]
    idcg = sum((2 ** l - 1) / math.log2(i + 2) for i, l in enumerate(ideal))
    return dcg / idcg if idcg else 1.0


def evaluate(results: dict[str, list[RelevanceResult]], expectations: dict[str, Any], story_map: dict[str, str], k: int = 5) -> dict:
    """results: company → результаты; expectations: {company: {mock_story_key: label}}; story_map: story_id → ключ мок-сюжета."""
    per, tot = {}, {"hit3": 0, "n3": 0, "noise_leaks": 0, "noise_n": 0}
    for cid, rs in results.items():
        labels = expectations.get(cid, {})
        lab = lambda r: int(labels.get(story_map.get(r.story_id, ""), 0))  # noqa: E731
        ranked = sorted(rs, key=lambda r: (-r.S, -r.rank))
        shown = [r for r in ranked if r.tier in ("critical", "shown")]
        top = shown[:k]
        p_at_k = (sum(1 for r in top if lab(r) >= 2) / len(top)) if top else 0.0
        crit_labeled = [r for r in rs if lab(r) == 3]
        recall3 = (sum(1 for r in crit_labeled if r.tier in ("critical", "shown")) / len(crit_labeled)) if crit_labeled else None
        noise = [r for r in rs if lab(r) == 0]
        leaks = sum(1 for r in noise if r.tier in ("critical", "shown"))
        per[cid] = {"precision_at_k": round(p_at_k, 3), "ndcg_10": round(ndcg([lab(r) for r in ranked], [lab(r) for r in rs]), 3),
                    "recall_label3": None if recall3 is None else round(recall3, 3), "noise_leaks": leaks, "noise_total": len(noise),
                    "n_shown": len(shown), "n_critical": sum(r.tier == "critical" for r in rs)}
        if crit_labeled:
            tot["hit3"] += sum(1 for r in crit_labeled if r.tier in ("critical", "shown"))
            tot["n3"] += len(crit_labeled)
        tot["noise_leaks"] += leaks
        tot["noise_n"] += len(noise)
    ps = [v["precision_at_k"] for v in per.values()]
    nd = [v["ndcg_10"] for v in per.values()]
    return {"per_company": per, "mean_precision_at_k": round(sum(ps) / len(ps), 3) if ps else 0, "mean_ndcg_10": round(sum(nd) / len(nd), 3) if nd else 0,
            "recall_label3": round(tot["hit3"] / tot["n3"], 3) if tot["n3"] else None, "noise_leaks": tot["noise_leaks"], "noise_total": tot["noise_n"],
            "llm_pairs_share": round(sum(1 for rs in results.values() for r in rs if r.llm["called"]) / max(1, sum(len(rs) for rs in results.values())), 3)}
