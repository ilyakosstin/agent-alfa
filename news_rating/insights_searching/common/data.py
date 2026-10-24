"""Загрузка моков и общие форматтеры для промптов."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT / "mock_data"
RESULTS = ROOT / "results"
NOW = "2026-10-24"


def load_businesses() -> list[dict]:
    return yaml.safe_load((MOCK / "businesses.yaml").read_text("utf-8"))


def load_stories() -> list[dict]:
    return yaml.safe_load((MOCK / "stories.yaml").read_text("utf-8"))


def load_truth() -> dict:
    return yaml.safe_load((MOCK / "ground_truth.yaml").read_text("utf-8"))


def load_enriched() -> dict[str, dict]:
    """story_id → {'shock': {factor: {...}}} (результат common/enrich.py)."""
    f = MOCK / "stories_enriched.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else {}


def profile_text(b: dict, with_sens: bool = False) -> str:
    q = "\n".join(f"- {k.split('_', 1)[1]}: {v}" for k, v in b["questionnaire"].items())
    s = f"Компания: {b['name']} ({b['region']}, ОКВЭД {b['okved']})\n{b['description']}\n{q}"
    if with_sens:
        s += "\nВектор уязвимости к факторам риска (− вредит рост фактора, + помогает; модуль 0.25 косвенно … 1.0 экзистенциально):\n"
        s += "\n".join(f"  {k}: {v['value']:+.2f} ({v['why']})" for k, v in b["sens"].items())
    return s


def story_line(s: dict, full: bool = False) -> str:
    head = f"[{s['id']}] ({s['date']}, изданий: {s['n_outlets']}) {s['title']}"
    if not full:
        return f"{head}\n    {' '.join(s['summary'].split())}"
    arts = "\n".join(f"    - {a['outlet']}: {a['text']}" for a in s["articles"])
    return f"{head}\n    Суть: {' '.join(s['summary'].split())}\n    Статьи:\n{arts}"


def story_corpus(s: dict) -> str:
    """Весь текст сюжета, из которого допустимы цитаты."""
    return " ".join([s["title"], s["summary"], *[a["text"] for a in s["articles"]]])
