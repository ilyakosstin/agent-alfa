"""Наблюдатель за ходом работы: каждое значимое действие модуля публикуется событием (для CLI и дашборда)."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable


class Observer:
    """emit(kind, msg, **data). Потокобезопасен. По умолчанию ничего не делает; подписчики добавляются через subscribe."""

    def __init__(self, sink: Callable[[dict], None] | None = None):
        self._sinks: list[Callable[[dict], None]] = [sink] if sink else []
        self._lock = threading.Lock()

    def subscribe(self, sink: Callable[[dict], None]) -> None:
        self._sinks.append(sink)

    def emit(self, kind: str, msg: str, level: str = "info", **data: Any) -> None:
        ev = {"ts": time.time(), "kind": kind, "level": level, "msg": msg, "data": data}
        with self._lock:
            for s in self._sinks:
                try:
                    s(ev)
                except Exception:       # наблюдатель не должен ломать расчёт
                    pass


NULL = Observer()
