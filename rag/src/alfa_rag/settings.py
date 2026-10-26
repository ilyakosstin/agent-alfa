"""Настройки: rag.yaml (всё, кроме секретов) + .env (ключ и id моделей)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.environ.get("ALFA_RAG_ROOT") or Path(__file__).resolve().parents[2])


@dataclass
class Settings:
    root: Path = ROOT
    cfg: dict[str, Any] = field(default_factory=dict)
    api_base: str = ""
    api_key: str = ""
    models: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path = ROOT) -> "Settings":
        try:
            from dotenv import load_dotenv

            load_dotenv(root / ".env")
            load_dotenv(root.parent / ".env")          # единый .env в корне репозитория: ключ LLM — один на все сервисы
        except ImportError:
            pass
        cfg = yaml.safe_load((root / "rag.yaml").read_text("utf-8")) or {}
        return cls(
            root=root, cfg=cfg,
            api_base=os.getenv("LLM_API_BASE_URL", "https://changellenge.up.railway.app/v1"),
            api_key=os.getenv("LLM_API_KEY", ""),
            models={"fast": os.getenv("LLM_FAST_MODEL", "google/gemma-4-26b-a4b-it"),
                    "strong": os.getenv("LLM_STRONG_MODEL", "z-ai/glm-5.3-flash"),
                    "eval": os.getenv("LLM_EVAL_MODEL", "deepseek/deepseek-v4.1-flash")},
        )

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else (self.root / p).resolve()

    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.cfg
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur
