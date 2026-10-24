"""Запуск метода на всех бизнесах: results/<method>/{pairs.json,trace.json,cost.json}."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from .data import RESULTS, load_businesses, load_enriched, load_stories
from .llm import Llm


def main(name: str, find_pairs, only: list[str] | None = None, use_cache: bool = True) -> dict:
    only = only or [a for a in sys.argv[1:] if not a.startswith("--")]
    businesses = [b for b in load_businesses() if not only or b["id"] in only]
    stories = load_stories()
    enriched = load_enriched()
    llm = Llm(name, use_cache="--nocache" not in sys.argv and use_cache)
    out, trace = {}, {}
    t0 = time.monotonic()
    for b in businesses:
        tr: dict = {}
        n0 = len(llm.calls)
        out[b["id"]] = find_pairs(llm, b, stories, enriched, tr)
        tr["_llm_calls"] = len(llm.calls) - n0
        trace[b["id"]] = tr
        print(f"[{name}] {b['id']}: {len(out[b['id']])} пар", [p['pair'] for p in out[b['id']]], flush=True)
    d = Path(RESULTS / name)
    d.mkdir(parents=True, exist_ok=True)
    if only:   # частичный запуск не затирает остальные бизнесы
        for fn, new in (("pairs.json", out), ("trace.json", trace)):
            f = d / fn
            old = json.loads(f.read_text("utf-8")) if f.exists() else {}
            old.update(new)
            f.write_text(json.dumps(old, ensure_ascii=False, indent=1), "utf-8")
    else:
        (d / "pairs.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
        (d / "trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1), "utf-8")
    cost = {**llm.summary(), "wall_s": round(time.monotonic() - t0, 1),
            "by_role": {r: sum(1 for c in llm.calls if c["role"] == r) for r in ("fast", "strong", "judge")}}
    (d / "cost.json").write_text(json.dumps(cost, ensure_ascii=False, indent=1), "utf-8")
    print(f"[{name}] {cost}")
    return out
