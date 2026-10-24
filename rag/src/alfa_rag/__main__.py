"""CLI: python -m alfa_rag build | search | ask | eval-gen | eval"""
from __future__ import annotations

import argparse
import json
import sys

from .answer import answer
from .index import Index, build
from .llm import Llm
from .search import Filters, Searcher
from .settings import Settings


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="alfa_rag")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="чанки + LLM-разметка (кэшируется) + индекс")
    b.add_argument("--no-llm", action="store_true", help="без разметки (только то, что есть в кэше)")
    s = sub.add_parser("search", help="поиск фрагментов")
    s.add_argument("query")
    s.add_argument("-k", type=int, default=None)
    s.add_argument("--no-rewrite", action="store_true")
    s.add_argument("--no-rerank", action="store_true")
    s.add_argument("--no-dense", action="store_true", help="без векторного поиска (только BM25)")
    s.add_argument("--date-from")
    s.add_argument("--date-to")
    a = sub.add_parser("ask", help="ответ с проверенными цитатами")
    a.add_argument("question")
    g = sub.add_parser("eval-gen", help="сгенерировать вопросы для оценки")
    g.add_argument("-n", type=int, default=40)
    e = sub.add_parser("eval", help="метрики поиска (и ответов)")
    e.add_argument("--modes", default="bm25,dense,hybrid,hybrid+rewrite,hybrid+rewrite+rerank")
    e.add_argument("--answers", type=int, default=0, help="сколько вопросов прогнать через ask + LLM-судью")
    x = sub.add_parser("export-kb", help="выгрузить корпус в формат alfa_kb агента")
    x.add_argument("--out", default="export/alfa_kb")
    args = ap.parse_args(argv)

    st = Settings.load()
    if args.cmd == "build":
        llm = None if args.no_llm else Llm(st)
        _print(build(st, llm))
        return
    index = Index.load(st)
    if args.cmd == "export-kb":
        from .kb import export

        _print({"documents": export(index, st.path(args.out)), "out": str(st.path(args.out))})
        return
    llm = Llm(st)
    searcher = Searcher(index, st, llm)
    eval_path = st.path("eval/questions.jsonl")
    if args.cmd == "search":
        f = Filters(date_from=args.date_from, date_to=args.date_to) if (args.date_from or args.date_to) else None
        hits, trace = searcher.search(args.query, k=args.k, filters=f, use_rewrite=not args.no_rewrite,
                                      use_rerank=not args.no_rerank, use_dense=False if args.no_dense else None)
        _print({"trace": trace.__dict__, "hits": [h.to_dict() for h in hits], "cost_rub": round(llm.cost_rub, 4)})
    elif args.cmd == "ask":
        res = answer(searcher, llm, args.question).to_dict()
        res["cost_rub"] = round(llm.cost_rub, 4)
        _print(res)
    elif args.cmd == "eval-gen":
        from .eval import generate

        _print({"questions": generate(index, llm, args.n, eval_path), "file": str(eval_path),
                "cost_rub": round(llm.cost_rub, 3)})
    elif args.cmd == "eval":
        from .eval import run, run_answers

        if not eval_path.is_file():
            sys.exit("нет eval/questions.jsonl: сначала eval-gen")
        qs = [json.loads(l) for l in eval_path.read_text("utf-8").splitlines() if l.strip()]
        res = {"retrieval": run(index, searcher, qs, args.modes.split(","))}
        if args.answers:
            res["answers"] = run_answers(searcher, llm, qs[: args.answers])
        res["cost_rub_total"] = round(llm.cost_rub, 3)
        st.path("eval/results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), "utf-8")
        _print({k: v for k, v in res.items() if k != "answers"} | (
            {"answers": {k: v for k, v in res["answers"].items() if k != "examples"}} if "answers" in res else {}))


if __name__ == "__main__":
    main()
