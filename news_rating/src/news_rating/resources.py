"""Загрузчики и валидаторы справочников (SPEC §3). Весь словарь — в JSON; код не знает ни одного id фактора или тега."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import DEFAULT_RESOURCES
from .scales import ScaleError, Scales
from .tags import TagTree


@dataclass
class Resources:
    root: Path
    factors_doc: dict
    tags_doc: dict
    scales: Scales
    questionnaire: dict
    scoring: dict
    priors: dict
    hints: dict
    tree: TagTree = field(init=False)
    factors: dict[str, dict] = field(init=False)
    categories: dict[str, dict] = field(init=False)
    _tags_spec_engine: object = field(init=False, default=None, repr=False)

    def __post_init__(self) -> None:
        self.tree = TagTree(self.tags_doc["tags"])
        self.factors = {f["id"]: f for f in self.factors_doc["factors"]}
        self.categories = {c["id"]: c for c in self.factors_doc["categories"]}

    def tags_spec(self):
        """Модуль тегов SPEC_tags.md (ленивая загрузка: эмбеддинг- и NLI-модели тяжёлые, грузятся один раз).

        Используется relevance.Rater.tag_channel вместо старого дерева фасетов (news_rating.tags.TagTree) —
        см. tags_spec_runtime.TagsSpecEngine и SPEC_tags.md в корне agent-alfa."""
        if self._tags_spec_engine is None:
            from .tags_spec_runtime import TagsSpecEngine
            self._tags_spec_engine = TagsSpecEngine(self.root)
        return self._tags_spec_engine

    def __deepcopy__(self, memo: dict) -> "Resources":
        """copy.deepcopy(resources) используется в тестах для мутации словарей без побочных эффектов.
        Модуль тегов (эмбеддинг- и NLI-модели, torch-тензоры) — общий на процесс (tags_spec.embed/entail
        get_shared_*) и не копируется: клон получает ту же ссылку, модели отдельно не грузятся повторно."""
        cls = self.__class__
        new = cls.__new__(cls)
        memo[id(self)] = new
        for k, v in self.__dict__.items():
            setattr(new, k, v if k == "_tags_spec_engine" else copy.deepcopy(v, memo))
        return new

    @classmethod
    def load(cls, root: str | Path | None = None) -> "Resources":
        root = Path(root or DEFAULT_RESOURCES)
        rd = lambda n: json.loads((root / n).read_text("utf-8"))  # noqa: E731
        return cls(root, rd("factors.json"), rd("tags.json"), Scales(rd("scales.json")), rd("questionnaire.json"),
                   rd("scoring.json"), rd("industry_priors.json")["priors"], rd("event_type_hints.json")["hints"])

    # --- удобные срезы ----------------------------------------------------------------------------
    @property
    def factor_ids(self) -> list[str]:
        return list(self.factors)

    def is_category(self, fid: str) -> bool:
        return self.factors[fid]["kind"] == "category_residual"

    def category_of(self, fid: str) -> str:
        return self.factors[fid]["category"]

    def factors_prompt(self) -> str:
        lines = []
        for f in self.factors.values():
            ex = "; ".join(f.get("examples") or [])
            lines.append(f"- {f['id']} — {f['name']}. {f['description']}" + (f" Примеры: {ex}." if ex else ""))
        return "\n".join(lines)

    def tags_brief(self, facets: list[str] | None = None) -> str:
        out = []
        for fc in self.tags_doc["facets"]:
            if facets and fc["id"] not in facets:
                continue
            roles = f" (роль: {'/'.join(fc['roles'])})" if fc.get("roles") else ""
            out.append(f"## {fc['id']} — {fc['name']}{roles}")
            for t in self.tags_doc["tags"]:
                if t["facet"] == fc["id"]:
                    d = self.tree.depth(t["id"])
                    out.append(f"{'  ' * (d - 1)}- {t['id']}: {t['name']}")
        return "\n".join(out)

    def validate(self) -> list[str]:
        """Проверка ссылочной целостности. Пустой список — всё хорошо."""
        err: list[str] = []
        fd = self.factors_doc
        ids = [f["id"] for f in fd["factors"]]
        if len(ids) != len(set(ids)):
            err.append("factors: повторяющиеся id")
        if len(ids) > fd.get("max_factors", 50):
            err.append(f"factors: {len(ids)} > max_factors {fd.get('max_factors', 50)}")
        for c in self.categories:
            res = [f for f in fd["factors"] if f["category"] == c and f["kind"] == "category_residual"]
            if len(res) != 1 or res[0]["id"] != c:
                err.append(f"factors: у категории {c} должен быть ровно один category_residual с id={c}")
        for f in fd["factors"]:
            if f["category"] not in self.categories:
                err.append(f"factors: {f['id']}: неизвестная категория {f['category']}")
            if f["kind"] == "narrow" and (not f.get("description") or not f.get("examples")):
                err.append(f"factors: {f['id']}: нужны description и examples")
        td = self.tags_doc
        if len(td["tags"]) > td.get("max_tags", 250):
            err.append(f"tags: {len(td['tags'])} > max_tags")
        facets = {f["id"]: f for f in td["facets"]}
        if sum(f.get("budget", 0) for f in td["facets"]) > td.get("max_tags", 250):
            err.append("tags: сумма budget фасетов больше max_tags")
        cnt: dict[str, int] = {}
        for t in td["tags"]:
            cnt[t["facet"]] = cnt.get(t["facet"], 0) + 1
            if t["facet"] not in facets:
                err.append(f"tags: {t['id']}: неизвестный фасет")
        for fid, n in cnt.items():
            if n > facets[fid].get("budget", 10**9):
                err.append(f"tags: фасет {fid}: {n} тегов больше budget {facets[fid]['budget']}")
        err += self.tree.validate()
        # анкета
        tag_ids = set(self.tree.parent)
        for q in self.questionnaire["questions"]:
            for o in q.get("options", []):
                for t in o.get("tags", []) + [x for r in o.get("rules", []) for x in r.get("tags", [])]:
                    if t["tag"] not in tag_ids:
                        err.append(f"questionnaire {q['id']}: неизвестный тег {t['tag']}")
                for src in [o.get("dependency", {})] + [r.get("dependency", {}) for r in o.get("rules", [])]:
                    err += self._dep_errors(f"questionnaire {q['id']}", src)
            for tid, byrole in q.get("tag_rules", {}).items():
                if tid not in tag_ids:
                    err.append(f"questionnaire {q['id']}: tag_rules: неизвестный тег {tid}")
                for rr in byrole.values():
                    err += self._dep_errors(f"questionnaire {q['id']}", rr.get("dependency", {}))
                    for t in rr.get("tags", []):
                        if t["tag"] not in tag_ids:
                            err.append(f"questionnaire {q['id']}: неизвестный тег {t['tag']}")
            err += self._dep_errors(f"questionnaire {q['id']}", q.get("base_dependency", {}))
        for tid, dep in self.priors.items():
            if tid not in tag_ids:
                err.append(f"industry_priors: неизвестный тег {tid}")
            err += self._dep_errors("industry_priors", dep)
        for et, fs in self.hints.items():
            for f in fs:
                if f not in self.factors:
                    err.append(f"event_type_hints: {et}: неизвестный фактор {f}")
        # шкалы, нужные коду
        for sid in ("impact_magnitude", "dependency_level", "certainty", "tag_confidence", "same_event", "factor_applicability",
                    "insight_grade", "direction"):
            try:
                self.scales.get(sid)
            except ScaleError as e:
                err.append(str(e))
        sc = self.scoring
        for role in sc["llm"]["roles"].values():
            if role not in ("fast", "strong", "judge"):
                err.append(f"scoring: неизвестная роль модели {role}")
        return err

    def _dep_errors(self, where: str, dep: dict) -> list[str]:
        out = []
        for f, lvl in dep.items():
            if f not in self.factors:
                out.append(f"{where}: неизвестный фактор {f}")
            elif not self.scales.valid("dependency_level", lvl):
                out.append(f"{where}: {f}: уровень {lvl} вне шкалы dependency_level")
        return out
