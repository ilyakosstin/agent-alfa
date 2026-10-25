"""Нормализация и валидация SPECIAL (SPEC_tags.md §6.1-6.2). Только правила, без моделей."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymorphy3

_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)
_SPACES = re.compile(r"\s+")
_DIGIT = re.compile(r"\d")

NEGATIONS = {"не", "нет", "без", "отсутствие", "кроме", "ни"}

_morph = pymorphy3.MorphAnalyzer()
_lemma_cache: dict[str, str] = {}


def _parse(word: str):
    return _morph.parse(word)[0] if word else None


def _lemma(word: str) -> str:
    cached = _lemma_cache.get(word)
    if cached is not None:
        return cached
    lemma = _morph.parse(word)[0].normal_form if word else word
    _lemma_cache[word] = lemma
    return lemma


def _is_finite_verb(word: str) -> bool:
    """VERB (личная форма) — да; INFN/PRTF/PRTS/GRND (инфинитив, причастие, деепричастие) — нет (SPEC §6.1)."""
    p = _parse(word)
    return bool(p and p.tag.POS == "VERB")


@dataclass
class NormResult:
    ok: bool
    norm_text: str = ""
    reason: str | None = None                 # код причины отклонения
    words: list[str] = field(default_factory=list)


def normalize_special(raw_text: str) -> NormResult:
    """SPEC §6.1-6.2: именная группа 2-7 слов, без отрицаний, без цифр и дат; лемматизация, нижний регистр."""
    text = raw_text or ""
    if _DIGIT.search(text):
        return NormResult(ok=False, reason="has_digits")
    lowered = text.lower().replace("ё", "е")
    no_punct = _PUNCT.sub(" ", lowered)
    words_raw = _SPACES.sub(" ", no_punct).strip().split(" ")
    words_raw = [w for w in words_raw if w]
    if not (2 <= len(words_raw) <= 7):
        return NormResult(ok=False, reason="word_count", words=words_raw)
    if any(_is_finite_verb(w) for w in words_raw):
        return NormResult(ok=False, reason="finite_verb", words=words_raw)
    lemmas = [_lemma(w) for w in words_raw]
    if set(lemmas) & NEGATIONS:
        return NormResult(ok=False, reason="negation", words=lemmas)
    norm_text = " ".join(lemmas)
    return NormResult(ok=True, norm_text=norm_text, words=lemmas)
