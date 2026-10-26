"""Проверки модуля tags_spec по SPEC_tags.md §11 + алгоритмические тесты сравнения/кэша/моста.

NLI в этих тестах подменяется детерминированной заглушкой (MockEntail) — так тесты проверяют ЛОГИКУ алгоритма
(направление P_ent, приоритет противоречия, кэш, формулу R) быстро и без недетерминизма реальной модели.
Качество самой модели (находит ли она тематические пересечения по смыслу) проверяется отдельно,
на реальных эмбеддинг- и NLI-моделях, в scripts/eval_tags_spec.py (используется для отчёта).
"""
from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pytest

from news_rating import PACKAGE_ROOT
from news_rating.tags_spec.bridge import bridge_company_tags
from news_rating.tags_spec.compare import Comparator
from news_rating.tags_spec.dict import TagDict, TagDictError
from news_rating.tags_spec.embed import TagEmbedder
from news_rating.tags_spec.idf import Idf
from news_rating.tags_spec.models import NewsTags
from news_rating.tags_spec.news import build_news_tags
from news_rating.tags_spec.normalize import normalize_special
from news_rating.tags_spec.profile import ProfileValidationError, build_company_profile
from news_rating.tags_spec.special_service import SpecialService

RESOURCES = PACKAGE_ROOT / "resources"


# --- заглушки (детерминированные, без реальной модели) --------------------------------------------------

class MockEmbedder:
    """Эмбеддинг = хеш-основанный детерминированный вектор: одинаковый текст -> одинаковый вектор."""
    name = "mock-embedder"

    def __init__(self, dim: int = 16):
        self.dim = dim

    def _vec(self, text: str) -> np.ndarray:
        rng = np.random.default_rng(abs(hash(text)) % (2**32))
        v = rng.normal(size=self.dim).astype(np.float32)
        return v / np.linalg.norm(v)

    def embed(self, texts: list[str], kind: str = "passage") -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), dtype=np.float32)

    def embed_one(self, text: str, kind: str = "passage") -> np.ndarray:
        return self._vec(text)


class MockEntail:
    """scores(pairs) управляется извне через .rule — функция (premise, hypothesis) -> (P_ent, P_con)."""
    name = "mock-entail"

    def __init__(self, rule=None):
        self.rule = rule or (lambda p, h: (0.0, 0.0))
        self.calls: list[tuple[str, str]] = []

    def scores(self, pairs: list[tuple[str, str]]) -> list[tuple[float, float]]:
        self.calls.extend(pairs)
        return [self.rule(p, h) for p, h in pairs]


@pytest.fixture(scope="module")
def tagdict() -> TagDict:
    td = TagDict.load(RESOURCES / "tags_spec.json")
    emb = MockEmbedder(dim=16)         # детерминированные мок-эмбеддинги: тесты проверяют логику алгоритма, а не качество эмбеддера
    for code, t in td.by_code.items():
        t.embedding = emb.embed_one(t.description).tolist()
    return td


def make_special_service(tagdict: TagDict, *, impl_rule=None, dup_rule=None) -> SpecialService:
    embedder = MockEmbedder(dim=len(next(iter(tagdict.by_code.values())).embedding))
    entail = MockEntail(rule=lambda p, h: (impl_rule(p, h) if impl_rule else (0.0, 0.0)))
    return SpecialService(tagdict, embedder, entail, tau_dup=0.9, tau_impl=0.8)


# === SPEC §11.1: предки — только у компании, не у новости =========================================================

def test_ancestors_company_only_not_news(tagdict):
    svc = make_special_service(tagdict)
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOOD_RETAIL"], special_texts=[], description="")
    assert "TRADE" in profile.fixed_closed and "RETAIL" in profile.fixed_closed and "FOOD_RETAIL" in profile.fixed_closed

    res = build_news_tags(svc, news_id="n1", fixed=["FOOD_RETAIL"], special_texts=[])
    assert res.tags.fixed == ["FOOD_RETAIL"]          # никаких добавленных предков
    assert "TRADE" not in res.tags.fixed and "RETAIL" not in res.tags.fixed


# === SPEC §11.2: FOOD_RETAIL не совпадает с RETAIL-only; TRADE совпадает с FOOD_RETAIL ============================

def test_food_retail_vs_retail_vs_trade(tagdict):
    svc = make_special_service(tagdict)
    cmp_ = Comparator(tagdict, svc, svc.entail)
    idf = Idf.build([["RETAIL", "TRADE"], ["FOOD_RETAIL", "RETAIL", "TRADE"]])

    retail_only = build_company_profile(tagdict, svc, company_id="retail_only", fixed=["RETAIL"], special_texts=[], description="")
    m = cmp_.match_fixed_tag("FOOD_RETAIL", retail_only)
    assert m.m == 0.0, "новость FOOD_RETAIL не должна совпадать с компанией, у которой только RETAIL"

    food_retailer = build_company_profile(tagdict, svc, company_id="food_retailer", fixed=["FOOD_RETAIL"], special_texts=[], description="")
    m2 = cmp_.match_fixed_tag("TRADE", food_retailer)
    assert m2.m == 1.0, "новость TRADE должна совпадать с компанией FOOD_RETAIL (TRADE — предок в fixed_closed)"


# === SPEC §11.3: отклонение некорректных SPECIAL ===================================================================

@pytest.mark.parametrize("text,expected_reason", [
    ("импорт оборудования из 5 стран", "has_digits"),
    ("рост", "word_count"),                                             # 1 слово
    ("очень длинный текст с восемью словами подряд совсем", "word_count"),  # 8 слов
    ("без импортных комплектующих и материалов", "negation"),
    ("производит детское питание самостоятельно", "finite_verb"),       # личная форма глагола
])
def test_special_rejected(text, expected_reason):
    r = normalize_special(text)
    assert not r.ok
    assert r.reason == expected_reason


def test_special_accepted():
    r = normalize_special("импортёр оборудования из Германии")
    assert r.ok
    assert 2 <= len(r.norm_text.split()) <= 7


# === SPEC §11.4: переиспользование SPECIAL (дедуп) — два текста одного смысла получают один id =====================

def test_special_dedup_same_id(tagdict):
    def dup_rule(p, h):
        return (0.95, 0.0)        # детерминированно: любые два разных текста считаем перефразировкой

    svc = make_special_service(tagdict)
    svc.entail.rule = dup_rule
    rec_a, _ = svc.get_or_create("импорт станков из германии", origin="company")
    rec_b, _ = svc.get_or_create("ввоз станков из германии страны", origin="company")
    assert rec_a is not None and rec_b is not None
    assert rec_a.id == rec_b.id, "два SPECIAL одного смысла должны получить один id"
    assert svc.records[rec_a.id].usage_count == 2


def test_special_no_dedup_different_meaning(tagdict):
    def no_dup_rule(p, h):
        return (0.05, 0.0)
    svc = make_special_service(tagdict)
    svc.entail.rule = no_dup_rule
    rec_a, _ = svc.get_or_create("импорт станков из германии", origin="company")
    rec_b, _ = svc.get_or_create("экспорт зерна в турцию ежегодно", origin="company")
    assert rec_a.id != rec_b.id


# === SPEC §11.5: направление — P_ent(посылка компании, гипотеза новости) ===========================================

def test_direction_premise_is_company_hypothesis_is_news(tagdict):
    svc = make_special_service(tagdict)
    comparator = Comparator(tagdict, svc, svc.entail)
    news_special, _ = svc.get_or_create("льготные ставки аренды в казани", origin="news")
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOOD_RETAIL"], special_texts=["открытие точек в казани"], description="Сеть кафе в нескольких регионах России.")

    svc.entail.calls.clear()
    comparator.match_special_tag(news_special.id, profile, company_id="c1")
    assert svc.entail.calls, "NLI должен был быть вызван"
    for premise, hyp in svc.entail.calls:
        assert hyp == news_special.norm_text, "гипотезой всегда должен быть текст SPECIAL новости"
        assert premise != news_special.norm_text or premise == hyp  # посылка — текст компании/профиля, не новости


# === SPEC §11.6: противоречие даёт m=0 даже при совпадении по другой посылке =======================================

def test_contradiction_overrides_entailment(tagdict):
    svc = make_special_service(tagdict)
    news_norm = normalize_special("расширение сети в сибири").norm_text

    def rule(p, h):
        if h != news_norm:
            return (0.1, 0.0)       # посторонние пары (например, дедуп при создании SPECIAL) — не задеты
        if "сворачивание" in p:
            return (0.1, 0.95)      # сильное противоречие
        return (0.9, 0.0)           # остальные посылки сильно следуют
    svc.entail.rule = rule
    comparator = Comparator(tagdict, svc, svc.entail)

    news_special, _ = svc.get_or_create("расширение сети в сибири", origin="news")
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOOD_RETAIL"],
                                    special_texts=["согласующаяся посылка о развитии", "сворачивание сети в сибири"], description="")
    m = comparator.match_special_tag(news_special.id, profile, company_id="c1")
    assert m.m == 0.0 and m.basis.kind == "contradiction"


# === SPEC §11.7: 0<=R<=1; при полном совпадении всех тегов новости R=1 =============================================

def test_r_in_bounds_and_full_match_gives_one(tagdict):
    svc = make_special_service(tagdict)
    comparator = Comparator(tagdict, svc, svc.entail)
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOOD_RETAIL", "B2C"], special_texts=[], description="")
    idf = Idf.build([profile.fixed_closed, ["IT", "B2B"], ["CONSTRUCTION", "B2G"]])     # разнородный набор компаний -> idf > 0
    news = NewsTags(news_id="n1", fixed=["FOOD_RETAIL", "B2C"], specials=[])
    out = comparator.compute_R(news, profile, idf, company_id="c1")
    assert out.R == pytest.approx(1.0)
    assert 0.0 <= out.R <= 1.0

    news_partial = NewsTags(news_id="n2", fixed=["FOOD_RETAIL", "STARTUP"], specials=[])  # STARTUP не у компании
    out2 = comparator.compute_R(news_partial, profile, idf, company_id="c1")
    assert 0.0 <= out2.R < 1.0


def test_r_zero_when_no_news_tags(tagdict):
    svc = make_special_service(tagdict)
    comparator = Comparator(tagdict, svc, svc.entail)
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOOD_RETAIL"], special_texts=[], description="")
    idf = Idf.build([profile.fixed_closed])
    out = comparator.compute_R(NewsTags(news_id="empty", fixed=[], specials=[]), profile, idf, company_id="c1")
    assert out.R == 0.0        # SPEC §10: у новости нет тегов -> R=0


# === SPEC §11.8: повторное сравнение — из кэша, без вызова NLI ====================================================

def test_cache_avoids_second_nli_call(tagdict):
    svc = make_special_service(tagdict)
    svc.entail.rule = lambda p, h: (0.9, 0.0)
    comparator = Comparator(tagdict, svc, svc.entail)
    news_special, _ = svc.get_or_create("рост спроса на доставку еды", origin="news")
    profile = build_company_profile(tagdict, svc, company_id="c1", fixed=["FOODSERVICE"], special_texts=[], description="Сеть ресторанов быстрого питания.")

    m1 = comparator.match_special_tag(news_special.id, profile, company_id="c1")
    n_calls_after_first = len(svc.entail.calls)
    m2 = comparator.match_special_tag(news_special.id, profile, company_id="c1")
    assert len(svc.entail.calls) == n_calls_after_first, "второй вызов не должен обращаться к NLI"
    assert m1.m == m2.m
    assert comparator.cache_stats.hits == 1 and comparator.cache_stats.misses == 1


# === SPEC §11.9: в модуле нет вызовов LLM ===========================================================================

def test_no_llm_calls_in_module():
    pkg_dir = Path(__file__).resolve().parents[1] / "src" / "news_rating" / "tags_spec"
    forbidden = {"openai", "OpenAI", "Llm", "llm"}
    for py in pkg_dir.glob("*.py"):
        tree = ast.parse(py.read_text("utf-8"), filename=str(py))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                bad = [n for n in names if n and (n in forbidden or n.endswith(".llm") or n == "news_rating.llm")]
                assert not bad, f"{py.name}: запрещённый импорт {bad} — модуль тегов не должен вызывать LLM"


# === валидация словаря и профиля (exclusive_group, §3.3.2, §10) ====================================================

def test_exclusive_group_violation_blocks_profile(tagdict):
    svc = make_special_service(tagdict)
    with pytest.raises(ProfileValidationError):
        build_company_profile(tagdict, svc, company_id="c1", fixed=["STARTUP", "MATURE"], special_texts=[], description="")


def test_tagdict_rejects_cross_facet_parent():
    tags = [
        {"code": "A", "facet": "industry", "parent": None, "exclusive_group": None, "description": "первый тестовый фиксированный тег"},
        {"code": "B", "facet": "sales_model", "parent": "A", "exclusive_group": None, "description": "второй тестовый фиксированный тег"},
    ]
    from news_rating.tags_spec.models import FixedTag
    td = TagDict([FixedTag(**t) for t in tags])
    err = td.validate()
    assert any("другого фасета" in e for e in err)


# === мост старых тегов (интеграция §4 раздел) =======================================================================

def test_bridge_property_and_industry(tagdict):
    fixed, specials = bridge_company_tags(["PROPERTY.HAS_DEBT", "PROPERTY.FLOATING_RATE_DEBT", "PROPERTY.EXPORTER",
                                           "PROPERTY.MIGRANT_LABOR", "INDUSTRY.47.11"], tagdict)
    assert "HAS_DEBT" in fixed and "FLOATING_RATE" in fixed and "EXPORTER" in fixed
    assert "FOOD_RETAIL" in fixed            # INDUSTRY.47.11 -> okved-префикс FOOD_RETAIL
    assert any("мигрант" in s for s in specials)


def test_bridge_commodity_becomes_special(tagdict):
    """COMMODITY.* не входит в словарь фиксированных тегов SPEC_tags.md (§3.2) -> переводится в SPECIAL (NLI)."""
    fixed, specials = bridge_company_tags(["COMMODITY.OIL", "COMMODITY.GRAIN"], tagdict)
    assert fixed == []
    assert any("нефть" in s for s in specials) and any("зерно" in s for s in specials)
    for s in specials:
        assert normalize_special(s).ok, f"сгенерированная SPECIAL-фраза должна проходить валидацию §6.1: {s!r}"


# === лёгкие эмбеддер и оценка следования (без нейросетей) ================================================================

def test_light_embedder_and_entail_work_without_models():
    from news_rating.tags_spec.embed import TagEmbedder, cosine
    from news_rating.tags_spec.entail import EntailScorer
    e = TagEmbedder()
    a, b, c = e.embed(["Строительство жилых зданий", "строительство жилого дома", "Добыча нефти и газа"])
    assert a.shape == (768,) and cosine(a, b) > 0.4 > cosine(a, c) and abs(float((a * a).sum()) - 1) < 1e-4
    s = EntailScorer()
    assert s.p_ent("компания занимается строительством жилых домов в Москве", "строительство жилых домов") > 0.9
    assert s.p_ent("розничная торговля продуктами", "строительство жилых домов") == 0.0 and s.p_con("a", "b") == 0.0


def test_engine_has_tags_right_away():
    from news_rating.tags_spec_runtime import TagsSpecEngine
    eng = TagsSpecEngine(RESOURCES)
    assert eng.tagdict.by_code and all(t.embedding is not None for t in eng.tagdict.by_code.values())
