"""Оценка методов. Автоматические метрики по скрытой разметке (mock_data/ground_truth.yaml) + LLM-судья (qwen, не генератор)
по каждой выданной паре. Результат: results/metrics.json и results/metrics.md."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from statistics import mean

import yaml
from common.data import MOCK, RESULTS, load_businesses, load_enriched, load_stories, load_truth, profile_text, story_line
from common.llm import Llm

METHODS = ["m1_llm_generator", "m2_pairwise_judge", "m3_business_parts", "m4_risk_vectors", "m5_hypotheses",
           "m6_consequence_chains", "m7_hybrid_vector_llm"]

JUDGE_SYSTEM = """Ты независимый эксперт-аналитик. Оцени инсайт, предложенный системой для компании на основе пары новостных сюжетов.
Шкала 1-5 по каждому критерию:
- validity: рассуждение логично и опирается на факты профиля и сюжетов, без выдумок (1 — выдумка/неверно, 5 — полностью обосновано);
- synergy: вывод действительно требует ОБОИХ сюжетов, а не следует из одного и не является «давлением по одному фактору» (1 — один сюжет/тема, 5 — только вместе);
- specificity: вывод специфичен для ЭТОЙ компании, её доли/планы/каналы, а не общий для любой компании (1 — общие слова, 5 — привязан к её фактам);
- actionability: руководитель понимает, что делать/на что обратить внимание, и это не тривиально (1 — бесполезно, 5 — конкретное действие).
Верни JSON {"validity": n, "synergy": n, "specificity": n, "actionability": n, "comment": "одна фраза"}."""


def judge_pair(llm, b, by_id, p):
    a, c = p["pair"]
    user = (f"ПРОФИЛЬ КОМПАНИИ\n{profile_text(b)}\n\nСЮЖЕТ A\n{story_line(by_id[a], True)}\n\nСЮЖЕТ B\n{story_line(by_id[c], True)}\n\n"
            f"ИНСАЙТ СИСТЕМЫ\nТип: {p['link_type']}\nМеханизм: {p['mechanism']}\nВывод: {p['insight']}")
    return llm.json("judge", JUDGE_SYSTEM, user, tag="judge")


def main():
    businesses = {b["id"]: b for b in load_businesses()}
    by_id = {s["id"]: s for s in load_stories()}
    truth = load_truth()
    enriched = load_enriched()
    labels = yaml.safe_load((MOCK / "manual_labels.yaml").read_text("utf-8"))

    def label(bid, pair):
        k = "-".join(sorted(pair))
        t = truth[bid]
        if sorted(pair) in [sorted(x["pair"]) for x in t["primary"]]:
            return "primary"
        if sorted(pair) in [sorted(x["pair"]) for x in t["acceptable"]]:
            return "acceptable"
        if k in labels["plausible"].get(bid, []):
            return "plausible"
        if k in labels["off_target"].get(bid, []):
            return "off"
        return "stretch"

    def dominant(sid):
        sh = enriched.get(sid, {}).get("shock", {})
        return max(sh, key=lambda f: abs(sh[f]["shock"])) if sh else None

    llm = Llm("eval")
    tasks, results = [], {}
    for m in METHODS:
        f = RESULTS / m / "pairs.json"
        if not f.exists():
            continue
        results[m] = json.loads(f.read_text("utf-8"))
        for bid, ps in results[m].items():
            tasks += [(m, bid, p) for p in ps]
    with ThreadPoolExecutor(6) as ex:
        scores = list(ex.map(lambda t: judge_pair(llm, businesses[t[1]], by_id, t[2]), tasks))
    for (m, bid, p), sc in zip(tasks, scores):
        p["judge"] = {k: float(sc.get(k, 0) or 0) for k in ("validity", "synergy", "specificity", "actionability")}
        p["judge"]["comment"] = sc.get("comment", "")

    metrics = {}
    for m, res in results.items():
        cost = json.loads((RESULTS / m / "cost.json").read_text("utf-8"))
        prim_hit = prim_hit3 = acc_hit = n_out = decoys = 0
        lab_count = {"primary": 0, "acceptable": 0, "plausible": 0, "stretch": 0, "off": 0}
        same_factor = 0
        ev_total = ev_ok = pairs_fully = 0
        judge_all, useful = [], 0
        per_biz = {}
        for bid, ps in res.items():
            t = truth[bid]
            prim = [frozenset(x["pair"]) for x in t["primary"]]
            acc = [frozenset(x["pair"]) for x in t["acceptable"]]
            dec = [frozenset(x) for x in t["pressure_decoys"]]
            found = [frozenset(p["pair"]) for p in ps]
            h = sum(1 for x in prim if x in found)
            h3 = sum(1 for x in prim if x in found[:3])
            prim_hit += h; prim_hit3 += h3
            acc_hit += sum(1 for f_ in found if f_ in acc)
            decoys += sum(1 for f_ in found if f_ in dec)
            n_out += len(ps)
            per_biz[bid] = {"primary_found": h, "primary_total": len(prim), "n_pairs": len(ps),
                            "pairs": [sorted(f_) for f_ in found]}
            for p in ps:
                lab_count[label(bid, p["pair"])] += 1
                same_factor += int(dominant(p["pair"][0]) is not None and dominant(p["pair"][0]) == dominant(p["pair"][1]))
                ev_total += len(p["evidence"]); ev_ok += sum(e["grounded"] for e in p["evidence"])
                pairs_fully += int(len(p["evidence"]) >= 2 and all(e["grounded"] for e in p["evidence"]))
                j = p["judge"]
                avg = mean([j["validity"], j["synergy"], j["specificity"], j["actionability"]])
                judge_all.append(avg)
                useful += int(j["validity"] >= 4 and j["synergy"] >= 4 and j["specificity"] >= 4)
        n_prim = sum(len(truth[b]["primary"]) for b in res)
        metrics[m] = {
            "businesses": len(res), "pairs_out": n_out,
            "recall_primary": round(prim_hit / n_prim, 3), "recall_primary_top3": round(prim_hit3 / n_prim, 3),
            "precision_gt(primary+acceptable)": round((prim_hit + acc_hit) / max(1, n_out), 3),
            "decoy_rate": round(decoys / max(1, n_out), 3),
            "same_factor_rate": round(same_factor / max(1, n_out), 3),
            "manual_good_rate(P+a+plausible)": round((lab_count["primary"] + lab_count["acceptable"] + lab_count["plausible"]) / max(1, n_out), 3),
            "off_target_rate": round(lab_count["off"] / max(1, n_out), 3),
            "labels": lab_count,
            "evidence_grounded": round(ev_ok / max(1, ev_total), 3),
            "pairs_fully_grounded": round(pairs_fully / max(1, n_out), 3),
            "judge_mean(1-5)": round(mean(judge_all), 2) if judge_all else 0,
            "useful_share(val,syn,spec>=4)": round(useful / max(1, n_out), 3),
            "useful_pairs": useful,
            "cost_rub": cost["cost_rub_uncached"], "llm_calls": cost["calls"], "wall_s": cost["wall_s"],
            "rub_per_primary_hit": round(cost["cost_rub_uncached"] / prim_hit, 3) if prim_hit else None,
            "per_business": per_biz,
        }
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), "utf-8")
    for m, res in results.items():   # пары с оценками судьи — для ручного разбора
        (RESULTS / m / "pairs_judged.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    cols = ["recall_primary", "recall_primary_top3", "precision_gt(primary+acceptable)", "manual_good_rate(P+a+plausible)", "off_target_rate", "same_factor_rate", "evidence_grounded",
            "pairs_fully_grounded", "judge_mean(1-5)", "pairs_out", "cost_rub",
            "llm_calls", "wall_s", "rub_per_primary_hit"]
    lines = ["| метод | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for m, v in metrics.items():
        lines.append(f"| {m} | " + " | ".join(str(v[c]) for c in cols) + " |")
    (RESULTS / "metrics.md").write_text("\n".join(lines), "utf-8")
    print("\n".join(lines))
    print(llm.summary())


if __name__ == "__main__":
    main()
