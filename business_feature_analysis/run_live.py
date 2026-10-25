"""Реальный прогон tag_agent.assign_tags() по тестовой выборке run_test_sample.COMPANIES через LLM API кейса.
Пишет _live_results.json (сырые ответы) — отдельно от ручного прохода в _build_results.py, чтобы не терять
обе версии. Требует LLM_API_KEY в окружении."""
from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from pathlib import Path

from run_test_sample import COMPANIES
from tag_agent import assign_tags

OUT = Path(__file__).resolve().parent / "_live_results.json"
CALL_TIMEOUT_SEC = 180  # watchdog поверх tag_agent.REQUEST_TIMEOUT_SEC — на случай зависания вне самого HTTP-вызова


def main() -> None:
    assert os.environ.get("LLM_API_KEY"), "нет LLM_API_KEY в окружении"
    results = {}
    if OUT.exists():
        results = json.loads(OUT.read_text("utf-8"))
    for cid, branch, form, _queries in COMPANIES:
        if cid in results and "error" not in results[cid]:
            print(f"skip {cid} (уже посчитан)", flush=True)
            continue
        t0 = time.perf_counter()
        print(f"{cid} ({branch}): запуск...", flush=True)
        try:
            with ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(assign_tags, cid, form)
                out = fut.result(timeout=CALL_TIMEOUT_SEC)
            results[cid] = out.model_dump()
            print(f"{cid} ({branch}): {len(out.fixed)} fixed, {len(out.specials)} special, {time.perf_counter()-t0:.1f}s", flush=True)
        except FutureTimeoutError:
            print(f"{cid}: ТАЙМАУТ после {CALL_TIMEOUT_SEC}s — пропускаю, поток продолжит работу в фоне и будет завершён с процессом", flush=True)
            results[cid] = {"error": f"timeout after {CALL_TIMEOUT_SEC}s"}
        except Exception as e:  # noqa: BLE001
            print(f"{cid}: ОШИБКА {type(e).__name__}: {e}", flush=True)
            results[cid] = {"error": str(e)}
        OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nготово: {len(results)}/{len(COMPANIES)} -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
