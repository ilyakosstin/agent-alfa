"""Токенизация и лемматизация для BM25, нормализация для проверки цитат."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_TOKEN = re.compile(r"[0-9]+(?:[.,][0-9]+)?|[A-Za-zА-Яа-яЁё]+(?:-[A-Za-zА-Яа-яЁё]+)*")
_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)
_SPACE = re.compile(r"\s+")

STOPWORDS = set("""
и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее её мне было вот от меня еще ещё
нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь там потом себя
ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда
кто этот того потому этого какой совсем ним здесь этом один почти мой тем чтобы нее неё сейчас были куда зачем всех никогда
можно при наконец два об другой хоть после над больше тот через эти нас про всего них какая много разве три эту моя впрочем
хорошо свою этой перед иногда лучше чуть том нельзя такой им более всегда конечно всю между это также который которые
которая которое этих также при около г гг руб млрд млн трлн
""".split())

# Синонимы и аббревиатуры домена: раскрываются и в запросе, и в тексте, чтобы BM25 их связывал
SYNONYMS = {
    "цб": ["банк", "россия"], "ключевой": ["ставка"], "кс": ["ключевой", "ставка"], "дкп": ["денежно-кредитный", "политика"],
    "офз": ["облигация", "федеральный", "заём"], "ипц": ["инфляция", "индекс", "цена"], "ввп": ["валовой", "продукт"],
    "ruonia": ["ставка", "межбанковский"], "фрс": ["федеральный", "резерв"], "минфин": ["министерство", "финансы"],
    "мэр": ["минэкономразвитие"], "пмэф": ["форум"], "ндс": ["налог"], "ндфл": ["налог"],
}


@lru_cache(maxsize=1)
def _morph():
    import pymorphy3

    return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=200_000)
def lemma(word: str) -> str:
    w = word.lower().replace("ё", "е")
    if not re.search(r"[а-я]", w):
        return w
    return _morph().parse(w)[0].normal_form.replace("ё", "е")


def tokens(text: str, expand: bool = True) -> list[str]:
    out = []
    for m in _TOKEN.finditer(text or ""):
        t = m.group(0)
        if t[0].isdigit():
            out.append(t.replace(",", "."))
            continue
        lw = lemma(t)
        if lw in STOPWORDS or len(lw) < 2:
            continue
        out.append(lw)
        if expand and lw in SYNONYMS:
            out += SYNONYMS[lw]
    return out


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").lower().replace("ё", "е").replace("_", " ")
    return _SPACE.sub(" ", _PUNCT.sub(" ", t)).strip()


def n_tokens(text: str) -> int:
    return max(1, len(text) // 4)
