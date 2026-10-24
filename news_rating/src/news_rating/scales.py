"""Дискретные шкалы оценок LLM (SPEC §13): таблица читается из resources/scales.json; число в ответе LLM не принимается."""
from __future__ import annotations

from typing import Any


class ScaleError(ValueError):
    pass


class Scales:
    def __init__(self, data: dict):
        self.data = data
        self.scales: dict[str, dict] = data["scales"]
        for sid, s in self.scales.items():
            self._check(sid, s)

    @staticmethod
    def _check(sid: str, s: dict) -> None:
        key = "code" if s.get("type") == "nominal" else "level"
        keys = [lv[key] for lv in s["levels"]]
        if len(set(keys)) != len(keys):
            raise ScaleError(f"{sid}: повторяющиеся {key}")
        if s.get("type") != "nominal":
            vals = [lv["value"] for lv in s["levels"]]
            if any(b < a for a, b in zip(vals, vals[1:])):
                raise ScaleError(f"{sid}: значения должны не убывать")
        for lv in s["levels"]:
            if not lv.get("criteria"):
                raise ScaleError(f"{sid}: у уровня {lv.get(key)} нет criteria")

    def get(self, sid: str) -> dict:
        if sid not in self.scales:
            raise ScaleError(f"неизвестная шкала {sid}")
        return self.scales[sid]

    def levels(self, sid: str) -> list:
        s = self.get(sid)
        key = "code" if s.get("type") == "nominal" else "level"
        return [lv[key] for lv in s["levels"]]

    def valid(self, sid: str, raw: Any) -> bool:
        s = self.get(sid)
        if s.get("type") == "nominal":
            return raw in self.levels(sid)
        return isinstance(raw, int) and not isinstance(raw, bool) and raw in self.levels(sid)

    def value_of(self, sid: str, level: Any) -> float | None:
        """Единственное место, где уровень превращается в число."""
        s = self.get(sid)
        if s.get("type") == "nominal":
            return None
        for lv in s["levels"]:
            if lv["level"] == level:
                return float(lv["value"])
        raise ScaleError(f"{sid}: нет уровня {level}")

    def label_of(self, sid: str, level: Any) -> str:
        s = self.get(sid)
        key = "code" if s.get("type") == "nominal" else "level"
        return next((lv.get("label", "") for lv in s["levels"] if lv[key] == level), "")

    def default(self, sid: str) -> Any:
        s = self.get(sid)
        return s.get("default_code") if s.get("type") == "nominal" else s.get("default_level", s["levels"][0]["level"])

    def level_for_value(self, sid: str, value: float) -> int:
        """Ближайший уровень по значению (округление при слиянии приоров)."""
        s = self.get(sid)
        return min(s["levels"], key=lambda lv: abs(lv["value"] - value))["level"]

    def step(self, sid: str, level: int, delta: int) -> int:
        """Сдвиг по шкале на delta уровней в пределах границ."""
        lv = sorted(self.levels(sid))
        i = max(0, min(len(lv) - 1, lv.index(level) + delta))
        return lv[i]

    def render(self, sid: str) -> str:
        """Markdown-таблица для промпта."""
        s = self.get(sid)
        nominal = s.get("type") == "nominal"
        head = "| code | значение | когда выбирать | пример |" if nominal else "| level | метка | когда выбирать | пример |"
        rows = [f"Шкала «{sid}»: {s.get('description', '')}", head, "|---|---|---|---|"]
        for lv in s["levels"]:
            k = lv["code"] if nominal else lv["level"]
            rows.append(f"| {k} | {lv.get('label', '')} | {lv['criteria']} | {lv.get('example', '')} |")
        rows.append("Отвечай ТОЛЬКО значением " + ("code" if nominal else "level") + " из таблицы, числа не придумывай.")
        return "\n".join(rows)

    def coerce(self, sid: str, raw: Any) -> tuple[Any, bool]:
        """(уровень, был_ли_fallback): невалидное значение заменяется безопасным уровнем шкалы."""
        if self.valid(sid, raw):
            return raw, False
        return self.default(sid), True
