"""Единая точка входа модуля tags_spec для news_rating: ленивая загрузка моделей, кэши профилей/тегов новости,
мост от старых структур (BusinessProfile.tags/special, Story.audience/special_audience) к SPEC_tags.md.

Почему мост, а не переписанная анкета/промпт: анкета (resources/questionnaire.json, 24 вопроса, ~1600 строк
бизнес-правил) и LLM-промпт story_impact.md уже производят теги старого словаря (resources/tags.json).
SPEC_tags.md не определяет, как теги получены (§1) — модуль ниже принимает их на входе и доводит
до формата SPEC_tags.md через tags_spec/bridge.py, дальше считает R целиком по новому алгоритму
(фиксированные теги + SPECIAL, эмбеддинги + NLI, без LLM).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from .models import BusinessProfile, Story
from .tags_spec.bridge import bridge_company_tags
from .tags_spec.compare import Comparator
from .tags_spec.dict import TagDict
from .tags_spec.embed import TagEmbedder, get_shared_embedder
from .tags_spec.idf import Idf
from .tags_spec.models import CompanyProfile, NewsTags
from .tags_spec.news import build_news_tags
from .tags_spec.nli import NliScorer, get_shared_nli
from .tags_spec.profile import ProfileValidationError, build_company_profile
from .tags_spec.special_service import SpecialService


class TagsSpecUnavailable(RuntimeError):
    """Словарь/эмбеддинги модуля не подготовлены — нужно запустить scripts/build_tags_spec.py."""


def _content_hash(*parts: str) -> str:
    """Защита кэша от повторного использования company_id/story_id с другим содержимым (актуально в тестах,
    где profile_version/analyzed_version не бампается при смене фикстуры; в проде версии и так меняются)."""
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def _flatten_old_audience(audience: list[list[dict]]) -> list[str]:
    """SPEC §5: теги новости — плоский список (группа, которую затрагивает событие), без клауз И/ИЛИ.
    Берём объединение тегов по всем клаузам старого формата — безопасное огрубление (релевантность только растёт)."""
    out: list[str] = []
    seen: set[str] = set()
    for clause in audience:
        for item in clause:
            t = item.get("tag")
            if t and t not in seen:
                seen.add(t)
                out.append(t)
    return out


class TagsSpecEngine:
    def __init__(self, resources_root: Path, *, embedder: TagEmbedder | None = None, nli: NliScorer | None = None):
        dict_path = resources_root / "tags_spec.json"
        emb_path = resources_root / "tags_spec.embeddings.npz"
        if not dict_path.exists():
            raise TagsSpecUnavailable(f"{dict_path} не найден — выполните scripts/gen_tags_spec.py")
        self.tagdict = TagDict.load(dict_path)
        if emb_path.exists():
            self.tagdict.load_embeddings(emb_path)
        else:
            raise TagsSpecUnavailable(f"{emb_path} не найден — выполните scripts/build_tags_spec.py")
        self.embedder = embedder or get_shared_embedder()
        self.nli = nli or get_shared_nli()
        self.specials = SpecialService(self.tagdict, self.embedder, self.nli)
        self.comparator = Comparator(self.tagdict, self.specials, self.nli)

        self._profile_cache: dict[str, tuple[int, str, CompanyProfile]] = {}  # company_id -> (profile_version, content_hash, CompanyProfile)
        self._news_cache: dict[str, tuple[int, str, NewsTags]] = {}          # story_id -> (analyzed_version, content_hash, NewsTags)
        self._idf: Idf | None = None
        self._idf_n_companies = -1

    # --- профиль компании (мост из BusinessProfile) -----------------------------------------------------
    def company_profile(self, profile: BusinessProfile) -> CompanyProfile:
        old_ids = [t.tag for t in profile.tags]
        content_key = _content_hash(*sorted(old_ids), *(s.text for s in profile.special), profile.description)
        cached = self._profile_cache.get(profile.company_id)
        if cached and cached[0] == profile.profile_version and cached[1] == content_key:
            return cached[2]
        fixed, bridge_specials = bridge_company_tags(old_ids, self.tagdict)
        fixed = self._drop_exclusive_conflicts(fixed)
        special_texts = bridge_specials + [s.text for s in profile.special]
        cp = build_company_profile(self.tagdict, self.specials, company_id=profile.company_id, fixed=fixed,
                                   special_texts=special_texts, description=profile.description,
                                   profile_version=profile.profile_version)
        self._profile_cache[profile.company_id] = (profile.profile_version, content_key, cp)
        self._idf = None            # набор компаний изменился -> idf пересчитается лениво
        return cp

    def _drop_exclusive_conflicts(self, fixed: list[str]) -> list[str]:
        """Если мост свёл несколько старых тегов в конфликтующую exclusive_group — оставляем первый (SPEC §3.3.2)."""
        seen_groups: dict[str, str] = {}
        out: list[str] = []
        for c in fixed:
            t = self.tagdict.by_code.get(c)
            g = t.exclusive_group if t else None
            if g and g in seen_groups:
                continue
            if g:
                seen_groups[g] = c
            out.append(c)
        return out

    # --- теги новости (мост из Story) --------------------------------------------------------------------
    def news_tags(self, story: Story) -> NewsTags:
        old_ids = _flatten_old_audience(story.audience) if story.audience_scope != "universal" else []
        version = story.analyzed_version or 0
        content_key = _content_hash(story.audience_scope, *sorted(old_ids), *story.special_audience)
        cached = self._news_cache.get(story.story_id)
        if cached and cached[0] == version and cached[1] == content_key:
            return cached[2]
        fixed, bridge_specials = bridge_company_tags(old_ids, self.tagdict)        # тот же мост кодов, без предков (news.py)
        special_texts = bridge_specials + list(story.special_audience)
        result = build_news_tags(self.specials, news_id=story.story_id, fixed=fixed, special_texts=special_texts)
        self._news_cache[story.story_id] = (version, content_key, result.tags)
        self._last_rejected = result.rejected
        return result.tags

    # --- idf (пересчитывается лениво при изменении набора компаний, SPEC §7.3/§9) -----------------------
    def idf(self) -> Idf:
        n = len(self._profile_cache)
        if self._idf is None or self._idf_n_companies != n:
            self._idf = Idf.build([cp.fixed_closed for _, _, cp in self._profile_cache.values()])
            self._idf_n_companies = n
        return self._idf

    # --- R: оценка новости для компании -------------------------------------------------------------------
    def rate(self, story: Story, profile: BusinessProfile):
        try:
            cp = self.company_profile(profile)
        except ProfileValidationError:
            return None
        nt = self.news_tags(story)
        return self.comparator.compute_R(nt, cp, self.idf(), company_id=profile.company_id,
                                         rejected_specials=getattr(self, "_last_rejected", []))
