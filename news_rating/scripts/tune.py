"""Подбор порогов и весов на мок-разметке (офлайн: ответы LLM берутся из кэша; промахи кэша дозапрашиваются у модели).
python scripts/tune.py [--live]  → печатает лучшие конфигурации по F0.5 при ограничении на утечки шума."""
import copy
import itertools
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from news_rating.eval import evaluate  # noqa: E402
from news_rating.relevance import Rater  # noqa: E402
from news_rating.service import RatingService  # noqa: E402
from news_rating.store import Store  # noqa: E402

live = "--live" in sys.argv
svc = RatingService.create(var=ROOT / "var", llm_mode="live" if live else "replay", env_file=ROOT.parent / "agent" / ".env")
res0 = svc.res
exp = json.loads((ROOT / "mock" / "expectations.json").read_text())["labels"]
stories = [s for s in svc.store.stories.list_stories() if s.analyzed_version]
smap = {s.story_id: s.articles[0].article_id.split("-")[0] for s in stories}
profiles = {c: svc.store.get_profile(c) for c in exp}
idf = svc.idf()


def run(weak, notable, prop_only, w_tag, t_pre, t_floor, t_crit, w_ins=0.7):
    r = copy.deepcopy(res0)
    for lv in r.scales.scales["factor_applicability"]["levels"]:
        if lv["level"] == 1:
            lv["value"] = weak
        if lv["level"] == 2:
            lv["value"] = notable
    r.scoring["tag_channel"]["property_only_clause_factor"] = prop_only
    r.scoring["channels"].update(w_tag=w_tag, w_insight=w_ins)
    r.scoring["thresholds"].update(t_pre=t_pre, t_floor=t_floor, t_crit=t_crit)
    tmp = Store(Path(tempfile.mkdtemp()))
    rater = Rater(r, tmp, svc.llm, svc.emb, now=svc.now)
    out = {c: [rater.rate(s, p, idf, use_llm=True, force=True) for s in stories] for c, p in profiles.items() if p}
    m = evaluate(out, exp, smap, 5)
    tp = fp = fn = 0
    for c, rs in out.items():
        for x in rs:
            lab = int(exp[c].get(smap[x.story_id], 0))
            pos, pred = lab >= 2, x.tier in ("critical", "shown")
            tp += pos and pred
            fp += (not pos) and pred
            fn += pos and not pred
    prec, rec = tp / max(1, tp + fp), tp / max(1, tp + fn)
    f05 = 1.25 * prec * rec / max(1e-9, 0.25 * prec + rec)
    return {"f05": round(f05, 3), "prec": round(prec, 3), "rec": round(rec, 3), "leak": round(m["noise_leaks"] / max(1, m["noise_total"]), 3),
            "p5": m["mean_precision_at_k"], "ndcg": m["mean_ndcg_10"], "crit_rec": m["recall_label3"]}


grid = itertools.product([0.15, 0.3, 0.45], [0.8, 0.9], [0.5, 1.0], [0.25, 0.4], [0.30, 0.40], [0.45, 0.55, 0.65], [0.75, 0.85])
rows = []
for g in grid:
    if g[6] <= g[5]:
        continue
    m = run(*g)
    rows.append((m, g))
rows.sort(key=lambda x: (-x[0]["f05"], x[0]["leak"]))
for m, g in rows[:12]:
    print(dict(zip(["weak", "notable", "prop_only", "w_tag", "t_pre", "t_floor", "t_crit"], g)), m)
print("текущие:", run(0.3, 0.85, 0.5, 0.4, 0.30, 0.45, 0.75))
