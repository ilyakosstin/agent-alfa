"""CLI: python -m agent.run --company U_5658 [--role cfo] [--question "..."] [--view tags] [--chat] [--stub]"""
from __future__ import annotations

import argparse
import os
import sys

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from .agent import ask_followup, run_digest  # noqa: E402
from .config import load_config  # noqa: E402
from .log import setup_console  # noqa: E402
from .formatting import format_answer, format_digest  # noqa: E402
from .stub import stub_model  # noqa: E402

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agent.run")
    ap.add_argument("--company", required=True)
    ap.add_argument("--role", choices=["owner", "ceo", "cfo", "treasurer", "accountant", "other"])
    ap.add_argument("--question")
    ap.add_argument("--view", choices=["facts", "narrative", "tags", "raw"])
    ap.add_argument("--config")
    ap.add_argument("--chat", action="store_true", help="после дайджеста принимать уточняющие вопросы")
    ap.add_argument("--stub", action="store_true", help="детерминированная заглушка вместо LLM (без ключа)")
    ap.add_argument("--json", action="store_true", help="вывести Digest как JSON")
    ap.add_argument("-v", "--verbose", action="count", default=0, help="DEBUG-журнал в stderr (тексты и аргументы модели)")
    ap.add_argument("-q", "--quiet", action="store_true", help="не печатать журнал в stderr (agent.log пишется всегда)")
    args = ap.parse_args(argv)
    if not args.quiet:
        setup_console(args.verbose)

    cfg = load_config(args.config)
    model = stub_model(args.company) if args.stub else None
    res = run_digest(cfg, args.company, args.role, args.question, args.view, model=model)
    print(res.digest.model_dump_json(indent=2) if args.json else format_digest(res.digest))
    print(f"\n[run {res.run_id}: {res.usage}]", file=sys.stderr)
    if args.chat:
        cmodel = stub_model(args.company, chat=True) if args.stub else None
        while True:
            try:
                q = input("\nВопрос (пустая строка — выход): ").strip()
            except EOFError:
                break
            if not q:
                break
            print(format_answer(ask_followup(cfg, res, q, cmodel)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
