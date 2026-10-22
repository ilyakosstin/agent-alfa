"""Логи в формате `ts LEVEL key=value ... msg="..."` (SPEC §13) в stdout и ротируемый файл."""
from __future__ import annotations

import logging
import logging.handlers
import sys
import time
from typing import Any

from .settings import Settings

# Ключи, которые идут первыми и в этом порядке
_FIRST = ("stage", "source", "article", "dur_ms")


def _fmt_value(v: Any) -> str:
    s = str(v)
    if not s or any(c in s for c in ' "='):
        return '"' + s.replace('"', '\\"') + '"'
    return s


class KvFormatter(logging.Formatter):
    converter = time.gmtime

    def format(self, record: logging.LogRecord) -> str:
        ts = self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ")
        kv: dict[str, Any] = getattr(record, "kv", {}) or {}
        parts = [ts, f"{record.levelname:<5}"]
        for k in _FIRST:
            if k in kv:
                parts.append(f"{k}={_fmt_value(kv[k])}")
        parts.append(f"msg={_fmt_value(record.getMessage())}")
        parts += [f"{k}={_fmt_value(v)}" for k, v in kv.items() if k not in _FIRST]
        line = " ".join(parts)
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


class KvLogger(logging.LoggerAdapter):
    """`log.info("extracted", stage="extract", article=1, chars=5321)`."""

    def process(self, msg, kwargs):
        reserved = {"exc_info", "stack_info", "stacklevel", "extra"}
        kv = {k: kwargs.pop(k) for k in list(kwargs) if k not in reserved}
        kwargs.setdefault("extra", {})["kv"] = kv
        return msg, kwargs


def get_logger(name: str) -> KvLogger:
    return KvLogger(logging.getLogger(name), {})


def setup_logging(settings: Settings) -> None:
    cfg = settings.cfg.logging
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(cfg.level.upper())
    fmt = KvFormatter()
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(fmt)
    root.addHandler(out)
    if cfg.file:
        path = settings.path(cfg.file)
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(path, maxBytes=int(cfg.rotate_mb * 1024 * 1024), backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    for noisy in ("httpx", "httpcore", "openai", "trafilatura", "urllib3", "filelock", "sentence_transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
