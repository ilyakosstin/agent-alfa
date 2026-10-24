"""CLI: python -m news_rating <команда> (SPEC §17)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import DEFAULT_RESOURCES, DEFAULT_VAR, PACKAGE_ROOT
from .observer import Observer
from .resources import Resources
from .service import RatingService, load_articles


def _printer(ev: dict) -> None:
    if ev["kind"] in ("llm",):
        return
    print(f"[{ev['kind']}] {ev['msg']}", file=sys.stderr, flush=True)


def _svc(a, quiet: bool = False) -> RatingService:
    obs = Observer(None if quiet else _printer)
    return RatingService.create(resources=Path(a.resources) if a.resources else None, var=Path(a.var) if a.var else None, llm_mode=a.llm,
                                env_file=Path(a.env) if a.env else PACKAGE_ROOT.parent / "agent" / ".env", embedder=a.embedder, obs=obs,
                                replay_dirs=[PACKAGE_ROOT / "mock" / "llm_stub"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="news_rating")
    ap.add_argument("--resources"), ap.add_argument("--var"), ap.add_argument("--env")
    ap.add_argument("--llm", choices=["live", "replay", "off"], default="off")
    ap.add_argument("--embedder", choices=["hash", "local", "api", "none"], default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate-resources")
    o = sub.add_parser("onboard")
    o.add_argument("--answers", required=True), o.add_argument("--company"), o.add_argument("--name", default="")
    i = sub.add_parser("ingest")
    i.add_argument("--articles", required=True)
    sub.add_parser("analyze-stories").add_argument("--force", action="store_true")
    r = sub.add_parser("rate")
    r.add_argument("--company", required=True), r.add_argument("--force", action="store_true"), r.add_argument("--no-llm", action="store_true")
    e = sub.add_parser("explain")
    e.add_argument("--company", required=True), e.add_argument("--story", required=True)
    sub.add_parser("list-stories")
    ev = sub.add_parser("eval")
    ev.add_argument("--expectations", default=str(PACKAGE_ROOT / "mock" / "expectations.json")), ev.add_argument("--rate", action="store_true")
    ev.add_argument("-k", type=int, default=5)
    sub.add_parser("reset")
    cs = sub.add_parser("calibrate-special")
    cs.add_argument("--pairs", default=str(PACKAGE_ROOT / "mock" / "special_pairs.json")), cs.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "validate-resources":
        res = Resources.load(Path(a.resources) if a.resources else DEFAULT_RESOURCES)
        errs = res.validate()
        print(json.dumps({"ok": not errs, "errors": errs, "factors": len(res.factors), "tags": len(res.tree.parent)}, ensure_ascii=False, indent=1))
        return 1 if errs else 0
    svc = _svc(a)
    if a.cmd == "onboard":
        ans = json.loads(Path(a.answers).read_text("utf-8"))
        cid = a.company or ans.get("company_id") or Path(a.answers).stem
        prof = svc.onboard(cid, ans.get("answers", ans), a.name or ans.get("name", ""))
        print(json.dumps({"company_id": cid, "tags": len(prof.tags), "special": [s.text for s in prof.special], "completeness": prof.completeness,
                          "dependency": {f: e.level for f, e in sorted(prof.dependency.items(), key=lambda kv: -kv[1].level)[:10]}, "flags": prof.flags},
                         ensure_ascii=False, indent=1))
    elif a.cmd == "ingest":
        log = svc.ingest(load_articles(Path(a.articles)))
        print(json.dumps({"articles": len(log), "stories": len(svc.store.stories.list_stories())}, ensure_ascii=False))
    elif a.cmd == "analyze-stories":
        print(json.dumps({"analyzed": svc.analyze(force=a.force)}, ensure_ascii=False))
    elif a.cmd == "rate":
        rs = svc.rate_company(a.company, force=a.force, use_llm=not a.no_llm)
        stories = {s.story_id: s for s in svc.store.stories.list_stories()}
        for x in rs:
            print(f"{x.story_id}  S={x.S:.2f}  {x.tier:11s} {x.direction or '-':11s} F={x.channels['R_factor']:.2f} I={x.channels['R_ins']:.2f} T={x.channels['R_tag']:.2f}  {stories[x.story_id].title[:70]}")
    elif a.cmd == "explain":
        r_ = svc.score_story(a.story, a.company)
        print(r_.model_dump_json(indent=1))
    elif a.cmd == "list-stories":
        for s in svc.store.stories.list_stories():
            print(f"{s.story_id} v{s.card_version} {s.status:10s} изданий={s.n_outlets}  {s.title[:80]}")
    elif a.cmd == "eval":
        from .eval import evaluate
        exp = json.loads(Path(a.expectations).read_text("utf-8"))["labels"]
        smap = {s.story_id: s.articles[0].article_id.split("-")[0] for s in svc.store.stories.list_stories()}
        results = {}
        for cid in exp:
            if svc.store.get_profile(cid) is None:
                continue
            results[cid] = svc.rate_company(cid) if a.rate else svc.store.list_results(cid)
        print(json.dumps(evaluate(results, exp, smap, a.k), ensure_ascii=False, indent=1))
    elif a.cmd == "calibrate-special":
        from .calibrate import calibrate_special
        out = calibrate_special(svc.emb, json.loads(Path(a.pairs).read_text("utf-8")))
        print(json.dumps(out, ensure_ascii=False, indent=1))
        if a.write and "lo" in out:
            f = (Path(a.resources) if a.resources else DEFAULT_RESOURCES) / "scoring.json"
            d = json.loads(f.read_text("utf-8"))
            d["tag_channel"]["special"]["thresholds"][svc.emb.name] = {"lo": out["lo"], "hi": out["hi"]}
            f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
    elif a.cmd == "reset":
        svc.reset()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
