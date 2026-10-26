"""Сравнение новости с компанией (SPEC_tags.md §7): m(t) по тегам новости, сводная оценка R, кэш (§9)."""
from __future__ import annotations

from dataclasses import dataclass

from .dict import TagDict
from .embed import cosine
from .idf import Idf
from .models import CompanyProfile, MatchBasis, NewsTags, RelevanceOutput, TagMatch
from .entail import EntailScorer
from .special_service import SpecialService


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0


class Comparator:
    def __init__(self, tagdict: TagDict, specials_svc: SpecialService, entail: EntailScorer, *, tau_ent: float = 0.7, tau_con: float = 0.7, k_premises: int = 3):
        self.tagdict = tagdict
        self.specials_svc = specials_svc
        self.entail = entail
        self.tau_ent = tau_ent
        self.tau_con = tau_con
        self.k_premises = k_premises
        self._cache: dict[tuple[str, str, int], TagMatch] = {}
        self.cache_stats = CacheStats()

    # --- §7.1: фиксированный тег новости -----------------------------------------------------------------
    def match_fixed_tag(self, news_tag: str, profile: CompanyProfile) -> TagMatch:
        if news_tag in profile.fixed_closed:
            return TagMatch(news_tag=news_tag, kind="fixed", m=1.0,
                            basis=MatchBasis(kind="fixed", detail="тег входит в fixed_closed компании"))
        implied_map = dict(profile.implied)
        if news_tag in implied_map:
            c = implied_map[news_tag]
            return TagMatch(news_tag=news_tag, kind="fixed", m=c,
                            basis=MatchBasis(kind="special_implied", detail=f"SPECIAL компании ⇒ {news_tag}", score=c))
        return TagMatch(news_tag=news_tag, kind="fixed", m=0.0, basis=MatchBasis(kind="no_tag", detail="тег не найден у компании"))

    # --- §7.2: SPECIAL новости ----------------------------------------------------------------------------
    def match_special_tag(self, special_id: str, profile: CompanyProfile, *, company_id: str) -> TagMatch:
        key = (special_id, company_id, profile.profile_version)
        cached = self._cache.get(key)
        if cached is not None:
            self.cache_stats.hits += 1
            return cached
        self.cache_stats.misses += 1
        result = self._match_special_tag_uncached(special_id, profile)
        self._cache[key] = result
        return result

    def _match_special_tag_uncached(self, special_id: str, profile: CompanyProfile) -> TagMatch:
        special = self.specials_svc.records[special_id]
        implied_map = dict(profile.implied)

        # шаг 1: фильтр по необходимым условиям
        for code, _c in special.implied:
            if code not in profile.fixed_closed and code not in implied_map:
                return TagMatch(news_tag=special_id, kind="special", m=0.0,
                                basis=MatchBasis(kind="no_implied_required", detail=f"нет необходимого свойства {code}"))

        # шаг 2: совпадение id
        if special_id in profile.specials:
            return TagMatch(news_tag=special_id, kind="special", m=1.0, basis=MatchBasis(kind="special_id", detail="тот же SPECIAL"))

        # шаг 3: посылки компании
        premises: list[tuple[str, str]] = []
        if profile.profile_sentence:
            premises.append(("profile_sentence", profile.profile_sentence))
        for sp_id in profile.specials:
            sp = self.specials_svc.records.get(sp_id)
            if sp:
                premises.append((f"special:{sp_id}", sp.norm_text))
        if profile.description_sentences and special.embedding is not None:
            scored = sorted(profile.description_sentences, key=lambda ds: -cosine(ds.embedding, special.embedding) if ds.embedding else 0.0)
            for ds in scored[: self.k_premises]:
                premises.append(("description_sentence", ds.text))

        if not premises:
            return TagMatch(news_tag=special_id, kind="special", m=0.0, basis=MatchBasis(kind="no_premise", detail="у компании нет посылок"))

        # шаг 4: проверка следования — P_ent(посылка компании, гипотеза новости), не наоборот
        scores = self.entail.scores([(p_text, special.norm_text) for _, p_text in premises])
        max_con_i = max(range(len(scores)), key=lambda i: scores[i][1])
        if scores[max_con_i][1] >= self.tau_con:
            return TagMatch(news_tag=special_id, kind="special", m=0.0,
                            basis=MatchBasis(kind="contradiction", detail="противоречие с посылкой компании",
                                             premise=premises[max_con_i][1], score=scores[max_con_i][1]))
        max_ent_i = max(range(len(scores)), key=lambda i: scores[i][0])
        if scores[max_ent_i][0] >= self.tau_ent:
            return TagMatch(news_tag=special_id, kind="special", m=scores[max_ent_i][0],
                            basis=MatchBasis(kind="premise", detail="следует из посылки компании",
                                             premise=premises[max_ent_i][1], score=scores[max_ent_i][0]))
        return TagMatch(news_tag=special_id, kind="special", m=0.0, basis=MatchBasis(kind="no_premise", detail="следование не установлено"))

    # --- §7.3: сводная оценка R ----------------------------------------------------------------------------
    def compute_R(self, news_tags: NewsTags, profile: CompanyProfile, idf: Idf, *, company_id: str, rejected_specials: list | None = None) -> RelevanceOutput:
        matches: list[TagMatch] = []
        num = den = 0.0
        for t in news_tags.fixed:
            m = self.match_fixed_tag(t, profile)
            w = idf(t)
            num += w * m.m
            den += w
            matches.append(m)
        if news_tags.specials:
            w_special = idf.mean(self.tagdict.all_codes())
            for sp_id in news_tags.specials:
                m = self.match_special_tag(sp_id, profile, company_id=company_id)
                num += w_special * m.m
                den += w_special
                matches.append(m)
        R = (num / den) if den > 0 else 0.0
        R = max(0.0, min(1.0, R))
        return RelevanceOutput(R=R, matches=matches,
                               rejected_specials=[{"text": r.text, "reason": r.reason} for r in (rejected_specials or [])])
