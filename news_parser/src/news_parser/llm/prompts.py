"""Загрузка промптов из prompts/*.md и защита вставляемого текста (SPEC §9.4).

Формат файла: системная часть, затем строка `<!-- user -->`, затем пользовательская часть. Обе — шаблоны Jinja2.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, StrictUndefined

USER_MARK = "<!-- user -->"

# Всё, что похоже на наши разделители или служебные токены чат-шаблонов
_DELIMITER_LIKE = re.compile(
    r"</?\s*(article_text|chunk|document|system|user|assistant|instructions?)\b[^>]*>|<\|[^|>]{0,40}\|>|\[/?INST\]",
    re.I,
)

_env = Environment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)


def sanitize(text: str) -> str:
    """Вырезать из недоверенного текста последовательности, похожие на разделители промпта."""
    return _DELIMITER_LIKE.sub(" ", text or "")


@dataclass
class Prompt:
    name: str
    system: str
    user: str

    def render(self, **vars) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": _env.from_string(self.system).render(**vars).strip()},
            {"role": "user", "content": _env.from_string(self.user).render(**vars).strip()},
        ]


def load_prompt(prompts_dir: Path, name: str) -> Prompt:
    raw = (prompts_dir / f"{name}.md").read_text("utf-8")
    system, sep, user = raw.partition(USER_MARK)
    if not sep:
        raise ValueError(f"prompt {name}: missing '{USER_MARK}' separator")
    return Prompt(name, system, user)
