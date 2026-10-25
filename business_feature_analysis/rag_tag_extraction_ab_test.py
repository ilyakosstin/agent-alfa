"""Сравнение извлечения тегов для бизнеса: агент с RAG (search_economic_knowledge) vs без него.
Сравниваются не только количество/полнота тегов, но и реальная стоимость вызова (₽, из usage.cost шлюза
кейса — перехватывается напрямую через httpx-хук в tag_agent._build_agent, см. cost_sink).

9 тестовых компаний (run_test_sample.COMPANIES), модель z-ai/glm-5.3-flash (та же, что в основном result.md).
Запуск: .venv/bin/python rag_tag_extraction_ab_test.py
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from run_test_sample import COMPANIES
from tag_agent import assign_tags_with_meta

OUT = Path(__file__).resolve().parent / "rag_tag_extraction_ab_results.json"
MODEL = "z-ai/glm-5.3-flash"


def main() -> None:
    assert os.environ.get("LLM_API_KEY"), "нет LLM_API_KEY в окружении"
    results = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    for cid, branch, form, _queries in COMPANIES:
        for with_rag in (True, False):
            key = f"{cid}::{'rag' if with_rag else 'norag'}"
            if key in results and "error" not in results[key]:
                print(f"skip {key}")
                continue
            print(f"run {key} ({branch}) ...", flush=True)
            t0 = time.perf_counter()
            try:
                out, meta = assign_tags_with_meta(cid, form, model_name=MODEL, with_rag=with_rag)
                results[key] = {
                    "cid": cid, "branch": branch, "with_rag": with_rag,
                    "n_fixed": len(out.fixed), "n_special": len(out.specials),
                    "fixed_codes": [t.code for t in out.fixed], "special_texts": [s.text for s in out.specials],
                    **meta, "elapsed_sec": round(time.perf_counter() - t0, 1),
                }
                print(f"  -> {meta['n_fixed'] if False else len(out.fixed)} fixed, {len(out.specials)} special, "
                     f"{meta['total_tokens']} tok, {meta['cost_rub']:.4f}₽, {time.perf_counter()-t0:.1f}s", flush=True)
            except Exception as e:  # noqa: BLE001
                results[key] = {"cid": cid, "branch": branch, "with_rag": with_rag, "error": f"{type(e).__name__}: {e}",
                                "elapsed_sec": round(time.perf_counter() - t0, 1)}
                print(f"  -> ОШИБКА: {e}", flush=True)
            OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nготово: {len(results)} прогонов -> {OUT}")


if __name__ == "__main__":
    main()
