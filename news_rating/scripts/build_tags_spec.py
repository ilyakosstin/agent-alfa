"""Подготовка модуля тегов к работе (SPEC_tags.md §3.1, §8, §9):
1. скачивает/проверяет эмбеддинг-модель и NLI-модель;
2. считает эмбеддинги description всех тегов словаря один раз, сохраняет resources/tags_spec.embeddings.npz;
3. пишет resources/tags_spec.model_versions.json с версиями моделей и таймингом smoke-теста.

Запуск: .venv/bin/python scripts/build_tags_spec.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from news_rating.tags_spec.dict import TagDict
from news_rating.tags_spec.embed import TagEmbedder
from news_rating.tags_spec.nli import NliScorer

R = Path(__file__).resolve().parents[1] / "resources"


def main() -> None:
    t0 = time.perf_counter()
    doc = json.loads((R / "tags_spec.json").read_text("utf-8"))
    from news_rating.tags_spec.models import FixedTag
    tags = [FixedTag(**t) for t in doc["tags"]]
    td = TagDict(tags)
    err = td.validate()
    if err:
        raise SystemExit("словарь невалиден:\n" + "\n".join(err))
    print(f"словарь: {len(td)} тегов, валиден ({time.perf_counter() - t0:.2f}s)")

    print("загрузка эмбеддинг-модели...")
    t1 = time.perf_counter()
    embedder = TagEmbedder()
    probe = embedder.embed_one("тест загрузки модели")
    t_embed_load = time.perf_counter() - t1
    print(f"  {embedder.model_name}: dim={embedder.dim}, загружена за {t_embed_load:.1f}s, пример-вектор норма={float(np.linalg.norm(probe)):.3f}")

    print("загрузка NLI-модели...")
    t2 = time.perf_counter()
    nli = NliScorer()
    p_ent, p_con = nli.p_ent("компания работает в сфере пищевой промышленности", "компания связана с пищевой промышленностью"), None
    t_nli_load = time.perf_counter() - t2
    print(f"  {nli.model_name}: устройство={nli._device}, загружена за {t_nli_load:.1f}s, smoke P_ent={p_ent:.3f}")

    print(f"считаем эмбеддинги description для {len(td)} тегов...")
    t3 = time.perf_counter()
    codes = td.all_codes()
    descs = [td.by_code[c].description for c in codes]
    vecs = embedder.embed(descs, kind="passage")
    t_vecs = time.perf_counter() - t3
    print(f"  готово за {t_vecs:.2f}s ({len(codes) / max(t_vecs, 1e-6):.1f} тегов/с)")

    np.savez(R / "tags_spec.embeddings.npz", **{c: v for c, v in zip(codes, vecs)})
    (R / "tags_spec.model_versions.json").write_text(json.dumps({
        "embedder": embedder.model_name, "embedder_dim": embedder.dim,
        "nli": nli.model_name, "nli_device": nli._device,
        "tags_count": len(td), "built_at_unix": time.time(),
        "timing_sec": {"embedder_load": round(t_embed_load, 2), "nli_load": round(t_nli_load, 2), "tag_embeddings": round(t_vecs, 2)},
    }, ensure_ascii=False, indent=1), "utf-8")
    print(f"готово: resources/tags_spec.embeddings.npz, resources/tags_spec.model_versions.json ({time.perf_counter() - t0:.1f}s всего)")


if __name__ == "__main__":
    main()
