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
from .tags_spec.normalize import normalize_special
from .tags_spec.profile import ProfileValidationError, build_company_profile
from .tags_spec.special_service import REJECT_REASONS, SpecialService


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

    # --- описание тегов для консоли разработчика ---------------------------------------------------------
    def _tag_row(self, code: str) -> dict:
        t = self.tagdict.by_code[code]
        return {"code": code, "facet": t.facet, "description": t.description, "parent": t.parent}

    def _special_rows(self, ids: list[str]) -> list[dict]:
        out = []
        for sid in ids:
            rec = self.specials.records[sid]
            out.append({"id": sid, "text": rec.norm_text, "usage_count": rec.usage_count,
                        "implied": [{**self._tag_row(c), "p": round(p, 3)} for c, p in rec.implied]})
        return out

    def _texts_to_ids(self, texts: list[str], ids: list[str]) -> tuple[list[tuple[str, str]], list[dict]]:
        """Тексты SPECIAL → (текст, id) для принятых и причины отказа для отклонённых (id подряд в порядке принятых текстов)."""
        accepted, rejected, it = [], [], iter(ids)
        for text in texts:
            norm = normalize_special(text)
            if norm.ok:
                accepted.append((text, next(it, "")))
            else:
                rejected.append({"text": text, "reason": norm.reason or "", "reason_text": REJECT_REASONS.get(norm.reason or "", norm.reason or "")})
        return accepted, rejected

    def describe_company(self, profile: BusinessProfile) -> dict:
        """Все теги компании в системе SPEC_tags.md: фиксированные, унаследованные от предков, SPECIAL с выводимыми тегами, итоговые выводимые."""
        cp = self.company_profile(profile)
        fixed_set = set(cp.fixed)
        old_ids = [t.tag for t in profile.tags]
        _, bridge_specials = bridge_company_tags(old_ids, self.tagdict)
        texts = bridge_specials + [sp.text for sp in profile.special]
        accepted, rejected = self._texts_to_ids(texts, cp.specials)
        sp_rows = {r["id"]: r for r in self._special_rows(cp.specials)}
        specials = [{**sp_rows[sid], "source_text": text, "origin": "анкета (мост из старых тегов)" if text in bridge_specials else "разметка компании"}
                    for text, sid in accepted if sid in sp_rows]
        return {"company_id": cp.company_id, "profile_version": cp.profile_version, "profile_sentence": cp.profile_sentence,
                "fixed": [self._tag_row(c) for c in cp.fixed],
                "inherited": [self._tag_row(c) for c in cp.fixed_closed if c not in fixed_set],
                "specials": specials, "rejected_specials": rejected,
                "implied": [{**self._tag_row(c), "p": round(p, 3)} for c, p in cp.implied],
                "description_sentences": [d.text for d in cp.description_sentences],
                "bridged_from": old_ids}

    def describe_news(self, story: Story) -> dict:
        """Теги сюжета (кого затрагивает событие) в системе SPEC_tags.md."""
        nt = self.news_tags(story)
        texts = []
        if story.audience_scope != "universal":
            _, bridge_specials = bridge_company_tags(_flatten_old_audience(story.audience), self.tagdict)
            texts += bridge_specials
        texts += list(story.special_audience)
        _, rejected = self._texts_to_ids(texts, nt.specials)
        return {"story_id": story.story_id, "audience_scope": story.audience_scope, "fixed": [self._tag_row(c) for c in nt.fixed],
                "specials": self._special_rows(nt.specials), "rejected_specials": rejected}

    def dictionary(self) -> dict:
        """Словарь фиксированных тегов (SPEC §3): фасеты и теги с родителями и взаимоисключающими группами."""
        return {"facets": sorted({t.facet for t in self.tagdict.by_code.values()}),
                "tags": [{**self._tag_row(t.code), "exclusive_group": t.exclusive_group} for t in self.tagdict.by_code.values()]}
