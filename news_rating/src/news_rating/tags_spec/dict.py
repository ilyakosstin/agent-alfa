"""Словарь фиксированных тегов (SPEC_tags.md §3): загрузка, валидация, предки."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .models import FixedTag


class TagDictError(ValueError):
    pass


class TagDict:
    def __init__(self, tags: list[FixedTag]):
        self.by_code: dict[str, FixedTag] = {t.code: t for t in tags}
        self._ancestors_cache: dict[str, list[str]] = {}

    # --- загрузка -------------------------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> "TagDict":
        doc = json.loads(Path(path).read_text("utf-8"))
        tags = [FixedTag(**t) for t in doc["tags"]]
        d = cls(tags)
        err = d.validate()
        if err:
            raise TagDictError("; ".join(err))
        return d

    def embed_descriptions(self, embedder) -> None:
        """Эмбеддинги description каждого тега (SPEC §3.1): лёгкий эмбеддер считает их при старте, готовые файлы не нужны."""
        codes = list(self.by_code)
        for code, vec in zip(codes, embedder.embed([self.by_code[c].description for c in codes])):
            self.by_code[code].embedding = vec.tolist()

    # --- структура --------------------------------------------------------------------------------------
    def __contains__(self, code: str) -> bool:
        return code in self.by_code

    def __len__(self) -> int:
        return len(self.by_code)

    def facet(self, code: str) -> str:
        return self.by_code[code].facet

    def ancestors(self, code: str, include_self: bool = False) -> list[str]:
        """Цепочка предков тега (SPEC §4: fixed_closed = fixed + все предки)."""
        if code not in self._ancestors_cache:
            out, cur, seen = [], self.by_code[code].parent, set()
            while cur is not None:
                if cur in seen:
                    raise TagDictError(f"цикл в иерархии тегов у {code}")
                seen.add(cur)
                out.append(cur)
                cur = self.by_code[cur].parent
            self._ancestors_cache[code] = out
        anc = self._ancestors_cache[code]
        return ([code] + anc) if include_self else list(anc)

    def close(self, codes: list[str]) -> list[str]:
        """fixed_closed: codes + все их предки, без дублей, порядок стабильный."""
        out: list[str] = []
        seen: set[str] = set()
        for c in codes:
            for x in [c, *self.ancestors(c)]:
                if x not in seen:
                    seen.add(x)
                    out.append(x)
        return out

    # --- валидация словаря (SPEC §3.3) --------------------------------------------------------------------
    HIERARCHY_FACETS = {"industry", "supply_chain", "finance", "geography"}
    NEGATION_WORDS = {"не", "нет", "без", "отсутствие", "кроме", "ни"}

    def validate(self) -> list[str]:
        err: list[str] = []
        codes = set(self.by_code)
        for t in self.by_code.values():
            if t.parent is not None:
                if t.parent not in codes:
                    err.append(f"{t.code}: родитель {t.parent} не найден")
                elif self.by_code[t.parent].facet != t.facet:
                    err.append(f"{t.code}: родитель {t.parent} из другого фасета")
                if t.facet not in self.HIERARCHY_FACETS:
                    err.append(f"{t.code}: иерархия недопустима в фасете {t.facet}")
            words = set(w.strip(",.").lower() for w in t.description.split())
            if words & self.NEGATION_WORDS:
                err.append(f"{t.code}: описание содержит отрицание")
            n = len(t.description.split())
            if not (3 <= n <= 10):
                err.append(f"{t.code}: описание из {n} слов вне 3-10")
        for t in self.by_code.values():
            try:
                self.ancestors(t.code)
            except TagDictError as e:
                err.append(str(e))
        return err

    def validate_company_tags(self, fixed: list[str]) -> list[str]:
        """Проверка нарушения exclusive_group у набора тегов компании (SPEC §3.3.2, §10)."""
        err: list[str] = []
        unknown = [c for c in fixed if c not in self.by_code]
        if unknown:
            err.append(f"неизвестные теги: {unknown}")
        by_group: dict[str, list[str]] = {}
        for c in fixed:
            t = self.by_code.get(c)
            if t and t.exclusive_group:
                by_group.setdefault(t.exclusive_group, []).append(c)
        for g, cs in by_group.items():
            if len(cs) > 1:
                err.append(f"группа {g}: несколько взаимоисключающих тегов {cs}")
        return err

    def facets(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for t in self.by_code.values():
            out.setdefault(t.facet, []).append(t.code)
        return out

    def all_codes(self) -> list[str]:
        return list(self.by_code)
