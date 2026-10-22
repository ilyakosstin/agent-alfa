"""Журнал действий агента: логгер 'agent' → консоль (stderr, настраивается CLI) и runs/<run_id>/agent.log."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger("agent")
_FMT = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")


def setup_console(verbose: int = 0) -> None:
    """verbose: 0 — INFO, 1+ — DEBUG (включая параметры и тексты ответов модели)."""
    log.setLevel(logging.DEBUG)
    for h in list(log.handlers):
        if getattr(h, "_console", False):
            log.removeHandler(h)
    h = logging.StreamHandler()
    h._console = True  # type: ignore[attr-defined]
    h.setLevel(logging.DEBUG if verbose else logging.INFO)
    h.setFormatter(_FMT)
    log.addHandler(h)


@contextmanager
def run_log(run_dir: Path | None):
    """Пишет все записи (включая DEBUG) прогона в run_dir/agent.log."""
    if not run_dir:
        yield
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    h = logging.FileHandler(run_dir / "agent.log", encoding="utf-8")
    h.setLevel(logging.DEBUG)
    h.setFormatter(_FMT)
    log.setLevel(logging.DEBUG)
    log.addHandler(h)
    try:
        yield
    finally:
        log.removeHandler(h)
        h.close()


def _short(v, n: int = 200) -> str:
    s = str(v)
    return s if len(s) <= n else s[:n] + "…"


def log_messages(messages: list) -> None:
    """Реплика диалога с моделью (DEBUG): мысли, текст, вызовы инструментов с аргументами, usage."""
    for m in messages:
        for p in getattr(m, "parts", []):
            kind = type(p).__name__
            if kind == "ToolCallPart":
                log.debug("model → tool_call %s %s", p.tool_name, _short(p.args))
            elif kind == "TextPart":
                log.debug("model → text %s", _short(p.content, 500))
            elif kind == "ThinkingPart":
                log.debug("model → thinking %s", _short(p.content, 500))
            elif kind == "RetryPromptPart":
                log.debug("retry-prompt → model %s", _short(p.content, 500))


def log_response(response, step: int) -> None:
    """Живые события шага: рассуждения и текст модели (kind=thinking / model_text)."""
    for p in response.parts:
        kind = type(p).__name__
        if kind == "ThinkingPart" and p.content:
            log.info("модель рассуждает", extra={"kind": "thinking", "data": {"step": step, "text": p.content}})
        elif kind == "TextPart" and p.content.strip():
            log.info("модель пишет", extra={"kind": "model_text", "data": {"step": step, "text": p.content}})
