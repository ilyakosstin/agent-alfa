"""Собирает results/SAMPLES.md: все выданные пары каждого метода с разметкой и текстом инсайта (для ручного чтения)."""
import json

import yaml

from common.data import MOCK, RESULTS, load_businesses, load_stories, load_truth

M = ["m1_llm_generator", "m2_pairwise_judge", "m3_business_parts", "m4_risk_vectors", "m5_hypotheses",
     "m6_consequence_chains", "m7_hybrid_vector_llm"]
truth, labels = load_truth(), yaml.safe_load((MOCK / "manual_labels.yaml").read_text("utf-8"))
titles = {s["id"]: s["title"] for s in load_stories()}
names = {b["id"]: b["name"] for b in load_businesses()}


def label(b, pair):
    k = "-".join(sorted(pair))
    if sorted(pair) in [sorted(x["pair"]) for x in truth[b]["primary"]]:
        return "PRIMARY"
    if sorted(pair) in [sorted(x["pair"]) for x in truth[b]["acceptable"]]:
        return "acceptable"
    return "plausible" if k in labels["plausible"].get(b, []) else "OFF-TARGET" if k in labels["off_target"].get(b, []) else "stretch"


out = ["# Выход методов: все пары\n", "Разметка: PRIMARY/acceptable — из ground_truth.yaml; plausible/stretch/OFF-TARGET — ручная (manual_labels.yaml). "
       "Оценки судьи — validity/synergy/specificity/actionability (1–5).\n"]
for m in M:
    d = json.loads((RESULTS / m / "pairs_judged.json").read_text("utf-8"))
    out.append(f"\n## {m}\n")
    for b, ps in d.items():
        out.append(f"\n### {b} — {names[b]}\n")
        for p in ps:
            a, c = p["pair"]
            j = p["judge"]
            out.append(f"**{a} + {c}** · `{label(b, p['pair'])}` · {p['link_type']} · conf {p['confidence']} · судья {j['validity']:.0f}/{j['synergy']:.0f}/{j['specificity']:.0f}/{j['actionability']:.0f}  \n"
                       f"_{titles[a]}_ + _{titles[c]}_  \n"
                       f"Механизм: {p['mechanism']}  \nВывод: {p['insight']}  \n"
                       + "".join(f"> [{e['story_id']}{'' if e['grounded'] else ' ⚠ цитата не найдена'}] {e['quote']}  \n" for e in p["evidence"]) + "\n")
(RESULTS / "SAMPLES.md").write_text("\n".join(out), "utf-8")
print(len("\n".join(out)))
