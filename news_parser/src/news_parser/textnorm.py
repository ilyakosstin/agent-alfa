"""Нормализация текста для хэшей и проверки цитат."""
from __future__ import annotations

import hashlib
import re
import unicodedata

_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)
_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Нижний регистр, без пунктуации, `ё`→`е`, пробелы схлопнуты."""
    t = unicodedata.normalize("NFKC", text or "").lower().replace("ё", "е").replace("_", " ")
    t = _PUNCT.sub(" ", t)
    return _SPACE.sub(" ", t).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def quote_in(quote: str, text_norm: str) -> bool:
    """Цитата (после normalize) входит в уже нормализованный текст."""
    q = normalize(quote)
    return bool(q) and q in text_norm


def find_span(quote: str, text: str) -> tuple[int, int] | None:
    """Позиция цитаты в исходном тексте с точностью до пунктуации и пробелов (для подсветки)."""
    q = normalize(quote)
    if not q:
        return None
    # Строим нормализованный текст с картой позиций обратно в исходный
    chars: list[str] = []
    pos: list[int] = []
    prev_space = True
    for i, ch in enumerate(text):
        c = unicodedata.normalize("NFKC", ch).lower().replace("ё", "е")
        if not c:
            continue
        for cc in c:
            if cc.isalnum():
                chars.append(cc)
                pos.append(i)
                prev_space = False
            elif not prev_space:
                chars.append(" ")
                pos.append(i)
                prev_space = True
    norm = "".join(chars)
    k = norm.find(q)
    if k < 0:
        return None
    return pos[k], pos[k + len(q) - 1] + 1


def n_tokens(text: str, counter: str = "chars_div_4") -> int:
    if counter == "tiktoken":
        try:
            import tiktoken

            return len(tiktoken.get_encoding("cl100k_base").encode(text))
        except Exception:
            pass
    return max(1, len(text) // 4)
