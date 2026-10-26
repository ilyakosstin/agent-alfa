"""Профиль компании из данных кейса (../data/*.csv) → mock_data/companies/<id>/.

  uv run python scripts/import_company.py --list                 # компании от 15 млрд ₽ выручки
  uv run python scripts/import_company.py U_57706 [--llm] [--overwrite] [--name "..."]
--llm — описание бизнеса формулирует быстрая модель по фактам (≈1 вызов); без флага — шаблон без LLM.
"""
from __future__ import annotations

import argparse
import json

from agent.company_import import import_company, list_dataset_companies
from agent.store import get_store
from agent.config import load_config


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("company_id", nargs="?")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--min-revenue-bln", type=float, default=15)
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--name")
    a = ap.parse_args()
    cfg = load_config()
    if a.list or not a.company_id:
        for r in list_dataset_companies(cfg.dataset_dir, a.min_revenue_bln * 1e9):
            print(json.dumps(r, ensure_ascii=False))
        return
    st = get_store(cfg)
    cid = import_company(st, cfg.dataset_dir, a.company_id, llm=a.llm, name=a.name, overwrite=a.overwrite)
    print(f"готово: {cid} → база компаний ({st.backend}), логин {st.get(cid)['login']}")


if __name__ == "__main__":
    main()
