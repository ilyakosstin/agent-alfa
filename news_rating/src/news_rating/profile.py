"""Анкета → теги и правила зависимости (SPEC §5). Всё берётся из resources/questionnaire.json; код не знает ни одного вопроса."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import CompanyTag
from .resources import Resources


class AnswerError(ValueError):
    pass


@dataclass
class Draft:
    tags: dict[tuple[str, str | None], CompanyTag] = field(default_factory=dict)
    rule_dep: dict[str, dict] = field(default_factory=dict)       # factor -> {"level": int, "why": [..]}
    errors: list[str] = field(default_factory=list)
    answered: set[str] = field(default_factory=set)
    applied: list[dict] = field(default_factory=list)             # журнал применённых правил (для трассы и дашборда)

    def add_tag(self, tag: str, weight: float, role: str | None, qid: str, why: str) -> None:
        key = (tag, role)
        cur = self.tags.get(key)
        w = max(0.0, min(1.0, float(weight)))
        if cur is None:
            self.tags[key] = CompanyTag(tag=tag, role=role, weight=w, confidence=1.0, source="questionnaire", evidence=[f"{qid}: {why}"])
        else:
            cur.weight = max(cur.weight, w)
            cur.evidence.append(f"{qid}: {why}")

    def add_dep(self, factor: str, level: int, qid: str, why: str) -> None:
        d = self.rule_dep.setdefault(factor, {"level": 0, "why": []})
        d["level"] = max(d["level"], int(level))
        d["why"].append(f"{qid}: {why} → {level}")


def _opt_label(q: dict, value: str) -> str:
    return next((o["label"] for o in q.get("options", []) if o["value"] == value), value)


def question_map(res: Resources) -> dict[str, dict]:
    return {q["id"]: q for q in res.questionnaire["questions"]}


def _empty(a: Any) -> bool:
    return a is None or a == "" or a == [] or a == {}


def validate_answers(res: Resources, answers: dict[str, Any]) -> list[str]:
    err = []
    qs = question_map(res)
    for qid, a in answers.items():
        q = qs.get(qid)
        if q is None:
            err.append(f"{qid}: неизвестный вопрос")
            continue
        if _empty(a):
            continue
        t = q["type"]
        vals = {o["value"] for o in q.get("options", [])}
        if t == "single":
            if a not in vals:
                err.append(f"{qid}: недопустимое значение {a!r}")
        elif t == "multi":
            if not isinstance(a, list) or not set(a) <= vals:
                err.append(f"{qid}: недопустимые значения {a!r}")
        elif t == "shares":
            if not isinstance(a, dict) or not set(a) <= vals:
                err.append(f"{qid}: ожидается словарь долей по {sorted(vals)}")
            else:
                tot = sum(float(v) for v in a.values())
                if not 95 <= tot <= 105:
                    err.append(f"{qid}: сумма долей {tot:g}, должна быть 100")
        elif t == "tags":
            items = a if isinstance(a, list) else []
            if not isinstance(a, list):
                err.append(f"{qid}: ожидается список тегов")
            if len(items) > q.get("max_choices", 99):
                err.append(f"{qid}: не более {q['max_choices']} тегов")
            for it in items:
                tid = it["tag"] if isinstance(it, dict) else it
                if tid not in res.tree.parent or res.tree.facet[tid] not in q["facets"]:
                    err.append(f"{qid}: тег {tid!r} недопустим для вопроса")
                role = it.get("role") if isinstance(it, dict) else None
                if role and role not in next((f.get("roles", []) for f in res.tags_doc["facets"] if f["id"] == res.tree.facet.get(tid)), []):
                    err.append(f"{qid}: роль {role!r} недопустима для {tid}")
        elif t == "text":
            if not isinstance(a, str) or len(a) > q.get("max_chars", 1000):
                err.append(f"{qid}: текст длиннее {q.get('max_chars', 1000)} знаков")
    return err


def apply_answers(res: Resources, answers: dict[str, Any]) -> Draft:
    d = Draft(errors=validate_answers(res, answers))
    qs = question_map(res)
    for qid, a in answers.items():
        q = qs.get(qid)
        if q is None or _empty(a) or any(e.startswith(f"{qid}:") for e in d.errors):
            continue
        d.answered.add(qid)
        t = q["type"]
        if t in ("single", "multi"):
            for v in ([a] if t == "single" else a):
                o = next(o for o in q["options"] if o["value"] == v)
                for tg in o.get("tags", []):
                    d.add_tag(tg["tag"], tg.get("weight", 1.0), tg.get("role"), qid, o["label"])
                for f, lvl in o.get("dependency", {}).items():
                    d.add_dep(f, lvl, qid, o["label"])
                d.applied.append({"q": qid, "option": v})
        elif t == "shares":
            for v, share in a.items():
                share = float(share)
                if share <= 0:
                    continue
                o = next(o for o in q["options"] if o["value"] == v)
                for r in sorted(o.get("rules", []), key=lambda r: -r["min_share"]):
                    if share >= r["min_share"]:
                        for tg in r.get("tags", []):
                            w = share / 100 if tg.get("weight") == "share" else tg.get("weight", 1.0)
                            d.add_tag(tg["tag"], w, tg.get("role"), qid, f"{o['label']} {share:g}%")
                        for f, lvl in r.get("dependency", {}).items():
                            d.add_dep(f, lvl, qid, f"{o['label']} {share:g}% (порог {r['min_share']:g}%)")
                        d.applied.append({"q": qid, "option": v, "share": share, "min_share": r["min_share"]})
                        break
        elif t == "tags":
            items = [x if isinstance(x, dict) else {"tag": x} for x in a]
            tot_share = sum(float(i.get("share", 0) or 0) for i in items) or 0
            for it in items:
                tid, role = it["tag"], it.get("role")
                w = float(it["share"]) / tot_share if it.get("share") and tot_share else 1.0
                d.add_tag(tid, w, role, qid, res.tree.tags[tid]["name"] + (f" ({role})" if role else ""))
                rule = None
                for cand in [tid, *res.tree.ancestors(tid)]:
                    br = q.get("tag_rules", {}).get(cand)
                    if br:
                        rule = br.get(role) or br.get("*")
                        if rule:
                            break
                if rule:
                    for tg in rule.get("tags", []):
                        d.add_tag(tg["tag"], tg.get("weight", 1.0), tg.get("role"), qid, res.tree.tags[tid]["name"])
                    for f, lvl in rule.get("dependency", {}).items():
                        d.add_dep(f, lvl, qid, f"{res.tree.tags[tid]['name']}" + (f" ({role})" if role else ""))
                d.applied.append({"q": qid, "tag": tid, "role": role})
        for f, lvl in q.get("base_dependency", {}).items():
            d.add_dep(f, lvl, qid, "ответ получен")
    return d


def completeness(res: Resources, answered: set[str]) -> tuple[float, list[str]]:
    req = [q for q in res.questionnaire["questions"] if q.get("required")]
    done = [q for q in req if q["id"] in answered]
    miss_blocks = sorted({q["block"] for q in req if q["id"] not in answered})
    return (len(done) / len(req) if req else 1.0), miss_blocks


def describe_answers(res: Resources, answers: dict[str, Any]) -> str:
    """Читаемая сводка ответов — для промптов LLM и дашборда."""
    qs = question_map(res)
    lines = []
    for q in res.questionnaire["questions"]:
        a = answers.get(q["id"])
        if _empty(a):
            continue
        t = q["type"]
        if t == "single":
            txt = _opt_label(q, a)
        elif t == "multi":
            txt = "; ".join(_opt_label(q, v) for v in a)
        elif t == "shares":
            txt = "; ".join(f"{_opt_label(q, v)} — {float(s):g}%" for v, s in a.items() if float(s) > 0)
        elif t == "tags":
            parts = []
            for it in a:
                it = it if isinstance(it, dict) else {"tag": it}
                nm = res.tree.tags.get(it["tag"], {}).get("name", it["tag"])
                parts.append(nm + (f" ({it['role']})" if it.get("role") else "") + (f" — {it['share']}%" if it.get("share") else ""))
            txt = "; ".join(parts)
        else:
            txt = str(a)
        lines.append(f"[{q['id']}] {q['text']} → {txt}")
    return "\n".join(lines)
