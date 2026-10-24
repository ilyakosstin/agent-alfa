"""Теги: деревья по фасетам, сходство Ву–Палмера, клаузы адресата (SPEC §9)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable


class TagTree:
    def __init__(self, tags: list[dict]):
        self.tags = {t["id"]: t for t in tags}
        self.parent: dict[str, str | None] = {t["id"]: t.get("parent") for t in tags}
        self.facet: dict[str, str] = {t["id"]: t["facet"] for t in tags}
        self._depth: dict[str, int] = {}
        self.children: dict[str, list[str]] = {}
        for tid, p in self.parent.items():
            if p:
                self.children.setdefault(p, []).append(tid)

    def depth(self, tid: str) -> int:
        """Глубина: корень фасета 0, тег прямо под корнем 1."""
        if tid in self._depth:
            return self._depth[tid]
        d, cur, seen = 0, tid, set()
        while cur is not None and cur in self.parent:
            if cur in seen:
                raise ValueError(f"цикл в дереве тегов у {tid}")
            seen.add(cur)
            d += 1
            cur = self.parent[cur]
        self._depth[tid] = d
        return d

    def ancestors(self, tid: str, include_self: bool = False) -> list[str]:
        out, cur = ([tid] if include_self else []), self.parent.get(tid)
        while cur:
            out.append(cur)
            cur = self.parent.get(cur)
        return out

    def descendants(self, tid: str) -> set[str]:
        out, stack = set(), [tid]
        while stack:
            for c in self.children.get(stack.pop(), []):
                out.add(c)
                stack.append(c)
        return out

    def is_within(self, t: str, a: str) -> bool:
        """t совпадает с a или лежит в поддереве a."""
        return t == a or a in self.ancestors(t)

    def lca_depth(self, a: str, b: str) -> int:
        anc_a = set(self.ancestors(a, True))
        cur = b
        while cur is not None:
            if cur in anc_a:
                return self.depth(cur)
            cur = self.parent.get(cur)
        return 0

    def sim(self, a: str, t: str) -> float:
        """Сходство адресата a (из сюжета) с тегом компании t. Разные фасеты не сравниваются.
        1.0, если t в поддереве a; иначе Ву–Палмер: depth(LCA)/max(depth)."""
        if a not in self.facet or t not in self.facet or self.facet[a] != self.facet[t]:
            return 0.0
        if self.is_within(t, a):
            return 1.0
        return self.lca_depth(a, t) / max(self.depth(a), self.depth(t))

    def validate(self) -> list[str]:
        err = []
        for tid, p in self.parent.items():
            if p is not None:
                if p not in self.parent:
                    err.append(f"tags: {tid}: родитель {p} не найден")
                elif self.facet[p] != self.facet[tid]:
                    err.append(f"tags: {tid}: родитель {p} из другого фасета")
        for tid in self.parent:
            try:
                self.depth(tid)
            except ValueError as e:
                err.append(str(e))
        return err


@dataclass
class Idf:
    """Редкость тега среди компаний базы: ln((N+1)/(df+1)) + 1. При N < min_companies — единица для всех."""
    n: int = 0
    df: dict[str, int] = field(default_factory=dict)
    min_companies: int = 10

    @classmethod
    def build(cls, tree: TagTree, companies_tags: list[set[str]], min_companies: int = 10) -> "Idf":
        df: dict[str, int] = {}
        for tags in companies_tags:
            related = set()
            for t in tags:
                related |= {t, *tree.ancestors(t)}
            for t in related:
                df[t] = df.get(t, 0) + 1
        return cls(len(companies_tags), df, min_companies)

    def __call__(self, tag: str, tree: TagTree | None = None) -> float:
        if self.n < self.min_companies:
            return 1.0
        df = self.df.get(tag, 0)
        if tree is not None:           # потомки адресата тоже считаются «тем же» признаком
            df = max(df, *(self.df.get(d, 0) for d in tree.descendants(tag))) if tree.descendants(tag) else df
        return math.log((self.n + 1) / (df + 1)) + 1.0


def match_item(tree: TagTree, item: dict, company_tags: Iterable[dict], role_mismatch: float = 0.5) -> tuple[float, dict | None]:
    """match(a, C) = max_t sim(a, t) · weight(t) · confidence(t) (· role_mismatch при несовпадении роли)."""
    a = item["tag"]
    best, best_t = 0.0, None
    for t in company_tags:
        s = tree.sim(a, t["tag"])
        if s <= 0:
            continue
        s *= float(t.get("weight", 1.0)) * float(t.get("confidence", 1.0))
        if item.get("role") and t.get("role") and item["role"] != t["role"]:
            s *= role_mismatch
        if s > best:
            best, best_t = s, t
    return best, best_t


def clause_score(tree: TagTree, clause: list[dict], company_tags: list[dict], idf: Idf, role_mismatch: float = 0.5) -> tuple[float, list[dict]]:
    num = den = 0.0
    items = []
    for it in clause:
        w = idf(it["tag"], tree)
        m, t = match_item(tree, it, company_tags, role_mismatch)
        num += w * m
        den += w
        items.append({"audience_tag": it["tag"], "role": it.get("role"), "company_tag": t["tag"] if t else None,
                      "sim": round(m, 3), "idf": round(w, 3)})
    return (num / den if den else 0.0), items
