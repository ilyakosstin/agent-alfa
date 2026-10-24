"""Рейтинг сюжетов новостей под бизнес (SPEC.md)."""
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]       # news_rating/
DEFAULT_RESOURCES = PACKAGE_ROOT / "resources"
DEFAULT_PROMPTS = PACKAGE_ROOT / "prompts"
DEFAULT_VAR = PACKAGE_ROOT / "var"
__version__ = "0.1.0"
