"""Классы достоверности источников (config/source_classes.yaml) и порог `sources.min_trust`.

Источник в sources.yaml задаёт `class`; достоверность берётся из класса. Источник ниже порога выключается
(не опрашивается, не попадает в выдачу API v1). Взятые источники равноправны: потребителям отдаётся класс, не вес.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import yaml

from .settings import Settings


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return {str(k): v for k, v in (yaml.safe_load(f) or {}).items()}


def classes(settings: Settings) -> dict[str, dict[str, Any]]:
    return _load(str(settings.path(settings.cfg.sources.classes_file)))


def resolve(src: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """Запись из sources.yaml → поля таблицы sources: credibility_class, trust из класса, enabled с учётом порога."""
    cls = str(src.get("class", ""))
    known = classes(settings)
    if cls not in known:
        raise ValueError(f"source {src.get('id')}: unknown class {cls!r}, allowed: {', '.join(known)}")
    trust = float(known[cls]["trust"])
    return {**src, "credibility_class": cls, "trust": trust,
            "enabled": bool(src.get("enabled", True)) and trust >= settings.cfg.sources.min_trust}


def facts_only(cls: str | None, settings: Settings) -> bool:
    """Класс, из которого берутся только факты (оценки и прогнозы рейтинговых агентств и банков — нет)."""
    return bool(classes(settings).get(str(cls), {}).get("facts_only"))
