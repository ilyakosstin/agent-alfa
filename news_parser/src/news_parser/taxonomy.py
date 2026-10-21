"""Загрузка config/taxonomy.yaml: допустимые коды по полям и компактный текст для промпта."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

OKVED_CODE = re.compile(r"^\d{2}(\.\d{1,2}){0,2}$")

# Поля header, значения которых проверяются по таксономии
ENUM_FIELDS = ("event_type", "okved_sections", "products_affected", "macro_factors", "regions",
               "company_size_relevance", "ownership_relevance", "direction", "horizon")


@dataclass
class Taxonomy:
    data: dict[str, Any]

    @classmethod
    def load(cls, path: Path) -> "Taxonomy":
        return cls(yaml.safe_load(path.read_text("utf-8")))

    def codes(self, field: str) -> set[str]:
        values = (self.data.get(field) or {}).get("values") or []
        return {v["code"] if isinstance(v, dict) else str(v) for v in values}

    def allows_other(self, field: str) -> bool:
        return bool((self.data.get(field) or {}).get("allow_other"))

    def prompt_text(self) -> str:
        """Таксономия в компактном виде: `code — описание`, длинные списки — одной строкой."""
        lines = []
        for field, spec in self.data.items():
            if not isinstance(spec, dict):
                continue
            multi = spec.get("multi")
            head = f"## {field}" + ("" if multi is None else (" (список)" if multi else " (одно значение)"))
            lines.append(head)
            if spec.get("description"):
                lines.append(" ".join(str(spec["description"]).split()))
            values = spec.get("values") or []
            if values and all(not isinstance(v, dict) for v in values):
                lines.append("Значения: " + "; ".join(str(v) for v in values))
                if spec.get("allow_other"):
                    lines.append("Другие значения допустимы в том же формате.")
            else:
                for v in values:
                    lines.append(f"- {v['code']} — {' '.join(str(v.get('description', '')).split())}")
            lines.append("")
        return "\n".join(lines).strip()
