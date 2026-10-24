"""Нормализация текста для проверки дословности цитат."""
import re
import unicodedata

_P = re.compile(r"[^\w\s]+", re.UNICODE)
_S = re.compile(r"\s+")


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").lower().replace("ё", "е").replace("_", " ")
    return _S.sub(" ", _P.sub(" ", t)).strip()


def grounded(quote: str, corpus: str, min_len: int = 12) -> bool:
    q = norm(quote)
    return len(q) >= min_len and q in norm(corpus)
