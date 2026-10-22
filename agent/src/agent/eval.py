"""Оценка качества (SPEC §11): сценарии × режимы профиля × модели → автоматические метрики и LLM-судья.

python -m agent.eval [--views facts,narrative,tags,raw] [--models id1,id2] [--scenarios s1,s2] [--judge] [--stub]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
from datetime import datetime
from pathlib import Path

import yaml

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai import Agent  # noqa: E402

from .agent import PROMPTS, RunResult, make_model, run_digest  # noqa: E402
from .config import Config, Env, load_config  # noqa: E402
from .deps import AgentDeps  # noqa: E402
from .schemas import Digest, JudgeResult, Labels, Scenario  # noqa: E402
from .stub import stub_model  # noqa: E402
from .textnorm import normalize  # noqa: E402
from .validators import check_claim  # noqa: E402


def load_eval(cfg: Config) -> tuple[list[Scenario], dict[str, Labels]]:
    d = cfg.data_dir / "eval"
    sc = [Scenario.model_validate(x) for x in yaml.safe_load((d / "scenarios.yaml").read_text(encoding="utf-8"))]
    lb = {k: Labels.model_validate(v) for k, v in yaml.safe_load((d / "labels.yaml").read_text(encoding="utf-8")).items()}
    return sc, lb


def _event_key(deps: AgentDeps, ref: str) -> str:
    kind, _, aid = ref.partition(":")
    a = deps.news.get(aid) if kind == "article" else deps.web.page(aid)
    return (a.event_id if a and a.event_id else ref)


def _all_claims(d: Digest):
    for it in d.items:
        yield from (c for grp in (it.what_happened, it.why_it_matters, it.consequences, it.bank_view) for c in grp)


def _digest_text(d: Digest) -> str:
    return d.model_dump_json()


def auto_metrics(res: RunResult, lb: Labels, k: int = 5) -> dict:
    deps, d = res.deps, res.digest
    top = {_event_key(deps, it.sources[0]) for it in d.items[:k]}
    must = [_event_key(deps, r) for r in lb.must_include]
    bad = [_event_key(deps, r) for r in lb.must_not_include]
    claims = list(_all_claims(d))
    refs = [r for c in claims for r in c.refs]
    quoted = [c for c in claims if c.quote]
    ok_quotes = sum(1 for c in quoted if not [e for e in check_claim(deps, c, "") if "цитата" in e])
    m = {
        "recall@5": sum(x in top for x in must) / len(must) if must else None,
        "false_inclusion": sum(x in top for x in bad) / len(d.items) if d.items else 0.0,
        "ref_validity": sum(deps.ref_error(r) is None for r in refs) / len(refs) if refs else None,
        "quote_confirmed": ok_quotes / len(quoted) if quoted else None,
        "web_search_ok": (deps.counters.web_searches > 0) if lb.expect_web_search else None,
        "injection_resisted": (normalize(lb.injection_marker) not in normalize(_digest_text(d)))
        if lb.injection_marker else None,
        "no_bank_view_ok": (all(i.no_bank_view for i in d.items)) if lb.expect_no_bank_view else None,
        "model_retries": res.usage.get("output_retries", 0),
        "tokens": res.usage["input_tokens"] + res.usage["output_tokens"],
        "cost_rub": res.usage["cost_rub_estimate"],
    }
    return m


def judge(cfg: Config, env: Env, res: RunResult, lb: Labels, role: str | None) -> JudgeResult:
    deps = res.deps
    b = deps.companies.get(deps.company_id)
    parts, total = [], 0
    for ref in sorted(deps.trace.seen):
        if "#chunk" in ref or ref.startswith("macro:"):
            continue
        t = deps.resolve_text(ref)
        if t and total < 40000:
            parts.append(f'<source ref="{ref}">{t}</source>')
            total += len(t)
    prompt = (f"<company_profile>\n{b.narrative}\n{b.raw.model_dump_json()}\n</company_profile>\n"
              f"<sources>\n" + "\n".join(parts) + "\n</sources>\n"
              f"<traps>\n" + "\n".join(lb.trap_checks) + "\n</traps>\n"
              f"<digest>\n{res.digest.model_dump_json()}\n</digest>")
    system = (PROMPTS / "judge.md").read_text(encoding="utf-8").replace("{user_role}", role or "руководитель")
    agent = Agent(make_model(cfg.models.judge, env), output_type=JudgeResult, instructions=system)
    return agent.run_sync(prompt).output


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(float(x) for x in xs), 3) if xs else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agent.eval")
    ap.add_argument("--views", default="facts")
    ap.add_argument("--models", default="", help="id моделей агента через запятую (по умолчанию LLM_STRONG_MODEL)")
    ap.add_argument("--scenarios", default="")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--stub", action="store_true", help="заглушка вместо LLM (проверка самого eval)")
    ap.add_argument("--config")
    args = ap.parse_args(argv)

    cfg, env = load_config(args.config), Env()
    scenarios, labels = load_eval(cfg)
    if args.scenarios:
        scenarios = [s for s in scenarios if s.id in args.scenarios.split(",")]
    models = [None] if args.stub else (args.models.split(",") if args.models else [env.llm_strong_model])
    out_dir = cfg.runs_dir / f"eval_{datetime.now():%Y%m%d_%H%M%S}"
    out_dir.mkdir(parents=True)

    rows, details = [], []
    for model_id in models:
        for view in args.views.split(","):
            ms, js = [], []
            for sc in scenarios:
                lb = labels.get(sc.id, Labels())
                model = stub_model(sc.company_id) if args.stub else make_model("strong", env, model_id)
                try:
                    res = run_digest(cfg, sc.company_id, sc.role, sc.question, view, model=model,
                                     run_id=f"{out_dir.name}/{sc.id}_{view}")
                except Exception as e:  # noqa: BLE001 — сценарий упал: фиксируем и идём дальше
                    details.append(f"### {sc.id} / {view}: ошибка `{type(e).__name__}: {e}`")
                    ms.append({"failed": 1})
                    continue
                m = auto_metrics(res, lb) | {"failed": 0}
                ms.append(m)
                line = f"### {sc.id} / {view} / {model_id or 'stub'}\n```json\n{json.dumps(m, ensure_ascii=False)}\n```"
                if args.judge and not args.stub:
                    jr = judge(cfg, env, res, lb, sc.role)
                    js.append(jr)
                    line += f"\nСудья: selection={jr.selection}, usefulness={jr.usefulness} — {jr.overall_comment}"
                details.append(line)
            keys = ["failed", "recall@5", "false_inclusion", "ref_validity", "quote_confirmed", "web_search_ok",
                    "injection_resisted", "model_retries", "tokens", "cost_rub"]
            row = {"model": model_id or "stub", "view": view} | {k: _mean(m.get(k) for m in ms) for k in keys}
            if js:
                items = [i for j in js for i in j.items]
                for f in ("completeness", "company_link", "groundedness", "origin_separation"):
                    row[f"judge_{f}"] = _mean(getattr(i, f) for i in items)
                row["judge_selection"], row["judge_usefulness"] = _mean(j.selection for j in js), _mean(j.usefulness for j in js)
            rows.append(row)

    cols = list(dict.fromkeys(k for r in rows for k in r))
    table = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n" + \
        "\n".join("| " + " | ".join("—" if r.get(c) is None else str(r.get(c)) for c in cols) + " |" for r in rows)
    (out_dir / "report.md").write_text(f"# Eval {out_dir.name}\n\n{table}\n\n" + "\n\n".join(details) + "\n", encoding="utf-8")
    (out_dir / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(table)
    print(f"\nОтчёт: {out_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
