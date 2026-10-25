"""Эмпирическая проверка качества модуля tags_spec на РЕАЛЬНЫХ моделях (без LLM, без mock-NLI):

1. implied — выводятся ли из SPECIAL правильные фиксированные теги (SPEC §6.5);
2. dedup — склеиваются ли парафразы и не склеиваются ли разные по смыслу тексты (SPEC §6.4, τ_dup=0.9);
3. end-to-end R — ранжирует ли компания~новость тематически связанные пары выше несвязанных, БЕЗ единого
   обращения к LLM (только эмбеддинги + NLI, посчитанные в п.1 словаря один раз);
4. производительность — пропускная способность эмбеддера и NLI на CPU, память моделей (для отчёта о нагрузке).

Запуск: .venv/bin/python scripts/eval_tags_spec.py
Пишет resources/tags_spec.eval_report.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from news_rating.tags_spec.compare import Comparator
from news_rating.tags_spec.dict import TagDict
from news_rating.tags_spec.embed import TagEmbedder
from news_rating.tags_spec.idf import Idf
from news_rating.tags_spec.models import NewsTags
from news_rating.tags_spec.news import build_news_tags
from news_rating.tags_spec.nli import NliScorer
from news_rating.tags_spec.profile import build_company_profile
from news_rating.tags_spec.special_service import SpecialService

R = Path(__file__).resolve().parents[1] / "resources"


# === 1. implied: SPECIAL -> ожидаемые фиксированные теги (SPEC §6.5) =============================================
IMPLIED_CASES = [
    ("производство молочной продукции", ["FOOD_PRODUCTION"]),
    ("розничная продажа продуктов питания", ["FOOD_RETAIL", "RETAIL"]),
    ("разработка мобильных приложений", ["SOFTWARE_DEV"]),
    ("строительство жилых домов", ["RESIDENTIAL_CONSTRUCTION"]),
    ("оптовая продажа строительных материалов", ["WHOLESALE", "BUILDING_MATERIALS"]),
    ("перевозка грузов автомобильным транспортом", ["TRANSPORT"]),
    ("рестораны быстрого питания", ["FOODSERVICE"]),
    ("добыча нефти и газа", ["OIL_GAS"]),
    ("продажа товаров через интернет-площадки", ["MARKETPLACE"]),
    ("производство лекарственных препаратов", ["PHARMA_PRODUCTION"]),
]

# === 2. dedup: пары (текст A, текст B, ожидание дубль?) ============================================================
DEDUP_CASES = [
    ("открытие точек в казани", "расширение сети в казани", True),
    ("импорт станков из германии", "ввоз станков из германии", True),
    ("экспорт зерна в турцию", "поставки зерна в китай", False),
    ("дефицит квалифицированных кадров", "нехватка опытных специалистов", True),
    ("использование труда мигрантов", "обжиг кирпича на заводе", False),
    ("аренда складов в москве", "аренда офисов в москве", False),
    ("рост цен на упаковку", "подорожание упаковочных материалов", True),
    ("поставки оборудования из китая", "закупка станков в китае", True),
]

# === 3. сквозной сценарий: компания x новость, тематически связаны / нет ===========================================
E2E_CASES = [
    # (company fixed, company specials, news fixed, news specials, expect_high: bool)
    (["FOOD_RETAIL"], ["расширение сети в казани"], ["TRADE"], ["открытие точек в казани"], True),
    (["FOOD_RETAIL"], ["расширение сети в казани"], ["OIL_GAS"], [], False),
    (["OIL_GAS"], [], ["MINING"], [], True),
    (["SOFTWARE_DEV"], ["импортное программное обеспечение"], ["IT"], ["санкции на экспорт технологий"], True),
    (["FOODSERVICE"], [], ["AGRICULTURE"], [], False),
]


def main() -> None:
    tagdict = TagDict.load(R / "tags_spec.json")
    tagdict.load_embeddings(R / "tags_spec.embeddings.npz")
    embedder = TagEmbedder()
    nli = NliScorer()
    specials = SpecialService(tagdict, embedder, nli)
    comparator = Comparator(tagdict, specials, nli)

    report: dict = {"generated_at": time.time()}

    # --- implied ---------------------------------------------------------------------------------------
    print("=== 1. implied (SPEC §6.5): SPECIAL -> фиксированные теги ===")
    hits = 0
    implied_rows = []
    for text, expected in IMPLIED_CASES:
        rec, norm = specials.get_or_create(text, origin="company")
        got = [c for c, _ in rec.implied] if rec else []
        ok = any(e in got for e in expected)
        hits += ok
        implied_rows.append({"text": text, "expected_any_of": expected, "got": got, "ok": ok})
        print(f"  {'OK ' if ok else 'MISS'} {text!r} -> {got} (ожидали один из {expected})")
    report["implied"] = {"precision_at_least_one": hits / len(IMPLIED_CASES), "cases": implied_rows}
    print(f"  итог: {hits}/{len(IMPLIED_CASES)}")

    # --- dedup -------------------------------------------------------------------------------------------
    print("\n=== 2. dedup (SPEC §6.4, τ_dup=0.9) ===")
    dedup_ok = 0
    dedup_rows = []
    for a, b, expect_dup in DEDUP_CASES:
        svc2 = SpecialService(tagdict, embedder, nli)   # изолированное хранилище на пару, чтобы пары не влияли друг на друга
        rec_a, _ = svc2.get_or_create(a, origin="company")
        rec_b, _ = svc2.get_or_create(b, origin="company")
        got_dup = rec_a is not None and rec_b is not None and rec_a.id == rec_b.id
        ok = got_dup == expect_dup
        dedup_ok += ok
        dedup_rows.append({"a": a, "b": b, "expected_dup": expect_dup, "got_dup": got_dup, "ok": ok})
        print(f"  {'OK ' if ok else 'MISS'} {a!r} vs {b!r}: дубль={got_dup} (ожидали {expect_dup})")
    report["dedup"] = {"accuracy": dedup_ok / len(DEDUP_CASES), "cases": dedup_rows}
    print(f"  итог: {dedup_ok}/{len(DEDUP_CASES)}")

    # --- end-to-end R --------------------------------------------------------------------------------------
    print("\n=== 3. сквозной R: связанные пары должны ранжироваться выше несвязанных ===")
    e2e_profiles = [build_company_profile(tagdict, specials, company_id=f"c_{i}", fixed=c_fixed, special_texts=c_special, description="")
                    for i, (c_fixed, c_special, *_rest) in enumerate(E2E_CASES)]
    idf = Idf.build([p.fixed_closed for p in e2e_profiles])     # idf по всему набору компаний (SPEC §7.3), не по одной паре
    e2e_rows = []
    e2e_ok = 0
    for profile, (c_fixed, c_special, n_fixed, n_special, expect_high) in zip(e2e_profiles, E2E_CASES):
        news = build_news_tags(specials, news_id=f"n_{len(e2e_rows)}", fixed=n_fixed, special_texts=n_special).tags
        out = comparator.compute_R(news, profile, idf, company_id=profile.company_id)
        high = out.R >= 0.5
        ok = high == expect_high
        e2e_ok += ok
        e2e_rows.append({"company_fixed": c_fixed, "company_special": c_special, "news_fixed": n_fixed,
                         "news_special": n_special, "R": round(out.R, 3), "expect_high": expect_high, "ok": ok})
        print(f"  {'OK ' if ok else 'MISS'} {c_fixed}+{c_special} x {n_fixed}+{n_special} -> R={out.R:.3f} (ожидали {'высокий' if expect_high else 'низкий'})")
    report["e2e"] = {"accuracy": e2e_ok / len(E2E_CASES), "cases": e2e_rows}
    print(f"  итог: {e2e_ok}/{len(E2E_CASES)}")

    # --- производительность ---------------------------------------------------------------------------------
    print("\n=== 4. производительность (CPU) ===")
    texts = [f"тестовый текст номер {i} для замера скорости эмбеддинга" for i in range(64)]
    t0 = time.perf_counter()
    embedder.embed(texts)
    t_embed = time.perf_counter() - t0
    embed_throughput = len(texts) / t_embed

    pairs = [(f"посылка компании номер {i}", f"гипотеза новости номер {i}") for i in range(64)]
    t0 = time.perf_counter()
    nli.scores(pairs)
    t_nli = time.perf_counter() - t0
    nli_throughput = len(pairs) / t_nli

    # память: число параметров модели как прокси (точный RSS сильно зависит от окружения)
    n_params_nli = sum(p.numel() for p in nli._model.parameters())
    n_params_emb = sum(p.numel() for p in embedder._m._modules["0"].auto_model.parameters()) if hasattr(embedder._m, "_modules") else None

    perf = {
        "device": nli._device,
        "embed_texts_per_sec": round(embed_throughput, 1),
        "nli_pairs_per_sec": round(nli_throughput, 1),
        "nli_params_millions": round(n_params_nli / 1e6, 1),
        "embed_params_millions": round(n_params_emb / 1e6, 1) if n_params_emb else None,
        "nli_model_size_mb_fp32": round(n_params_nli * 4 / 1e6, 1),
        "embed_model_size_mb_fp32": round(n_params_emb * 4 / 1e6, 1) if n_params_emb else None,
        "max_nli_calls_per_company_news_pair": "1 + |company.specials| + k (k=3, SPEC §9)",
    }
    report["performance"] = perf
    print(f"  устройство: {perf['device']}")
    print(f"  эмбеддинг: {perf['embed_texts_per_sec']} текстов/с, модель ~{perf['embed_params_millions']}M параметров (~{perf['embed_model_size_mb_fp32']} МБ fp32)")
    print(f"  NLI: {perf['nli_pairs_per_sec']} пар/с, модель ~{perf['nli_params_millions']}M параметров (~{perf['nli_model_size_mb_fp32']} МБ fp32)")

    (R / "tags_spec.eval_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    print("\nотчёт записан: resources/tags_spec.eval_report.json")


if __name__ == "__main__":
    main()
