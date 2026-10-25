"""Профиль тегов компании (SPEC_tags.md §4)."""
from __future__ import annotations

import re

from .dict import TagDict
from .models import CompanyProfile, DescriptionSentence
from .special_service import SpecialService

PRIORITY_FACETS = ("industry", "supply_chain", "sales_model")
PROFILE_SENTENCE_WORD_BUDGET = 400          # запас под лимит 512 токенов NLI (§7.2); твёрдую обрезку делает токенизатор NLI

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


class ProfileValidationError(ValueError):
    """Нарушение exclusive_group у компании — ошибка валидации профиля, R не считается (SPEC §10)."""


def split_sentences(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    return [s.strip() for s in _SENT_SPLIT.split(text.strip()) if s.strip()]


def build_profile_sentence(tagdict: TagDict, fixed: list[str]) -> str:
    ordered = sorted(fixed, key=lambda c: (PRIORITY_FACETS.index(tagdict.facet(c)) if tagdict.facet(c) in PRIORITY_FACETS else 99, c))
    parts: list[str] = []
    n_words = 0
    for c in ordered:
        d = tagdict.by_code[c].description
        n_words += len(d.split())
        if n_words > PROFILE_SENTENCE_WORD_BUDGET and parts:
            break
        parts.append(d)
    return ("Компания: " + "; ".join(parts) + ".") if parts else ""


def build_company_profile(
    tagdict: TagDict,
    specials_svc: SpecialService,
    *,
    company_id: str,
    fixed: list[str],
    special_texts: list[str],
    description: str = "",
    profile_version: int = 1,
) -> CompanyProfile:
    err = tagdict.validate_company_tags(fixed)
    if err:
        raise ProfileValidationError("; ".join(err))

    fixed_closed = tagdict.close(fixed)

    special_ids: list[str] = []
    implied_acc: dict[str, float] = {}
    for text in special_texts:
        rec, norm = specials_svc.get_or_create(text, origin="company")
        if rec is None:
            continue
        special_ids.append(rec.id)
        for code, score in rec.implied:
            implied_acc[code] = max(implied_acc.get(code, 0.0), score)
            for anc in tagdict.ancestors(code):            # предки выводимого тега тоже засчитываются (§4, §7.1)
                implied_acc[anc] = max(implied_acc.get(anc, 0.0), score)

    sentences = split_sentences(description)
    desc_sentences: list[DescriptionSentence] = []
    if sentences:
        vecs = specials_svc.embedder.embed(sentences, kind="passage")
        desc_sentences = [DescriptionSentence(text=s, embedding=v.tolist()) for s, v in zip(sentences, vecs)]

    return CompanyProfile(
        company_id=company_id,
        profile_version=profile_version,
        fixed=fixed,
        fixed_closed=fixed_closed,
        specials=special_ids,
        implied=sorted(implied_acc.items()),
        description_sentences=desc_sentences,
        profile_sentence=build_profile_sentence(tagdict, fixed),
    )
