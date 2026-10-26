"""Самопроверка ответа кодом (SPEC §8): при нарушении — ModelRetry с описанием, что исправить."""
from __future__ import annotations

from pydantic_ai import Agent, ModelRetry, RunContext

from .deps import AgentDeps
from .log import log
from .schemas import ChatAnswer, Claim, Digest, Insight, Step
from .textnorm import normalize

_PREFIX = {"news_fact": ("article:", "web:"), "alfa_view": ("alfa:",), "company_data": ("company:",)}


def check_claim(deps: AgentDeps, c: Claim | Step, where: str) -> list[str]:
    errs: list[str] = []
    for r in c.refs:
        if e := deps.ref_error(r):
            errs.append(f"{where}: {e}")
    if c.origin in _PREFIX:
        if not c.refs:
            errs.append(f"{where}: для origin={c.origin} нужен ref")
        bad = [r for r in c.refs if not r.startswith(_PREFIX[c.origin])]
        if bad:
            errs.append(f"{where}: origin={c.origin} допускает только ссылки {'/'.join(_PREFIX[c.origin])}, а не {bad}")
    elif not c.refs and not getattr(c, "bank_facts", []):
        errs.append(f"{where}: для model_inference укажи в refs данные, из которых следует вывод")
    bank_facts = getattr(c, "bank_facts", [])
    if bank_facts and c.origin != "model_inference":
        errs.append(f"{where}: bank_facts допустимы только у model_inference")
    for k, f in enumerate(bank_facts):
        w = f"{where}.bank_facts[{k}]"
        if not f.ref.startswith("alfa:"):
            errs.append(f"{w}: ref должен быть alfa:<doc>#pNN, а не {f.ref}")
        elif e := deps.ref_error(f.ref):
            errs.append(f"{w}: {e}")
        elif not (t := deps.resolve_text(f.ref)) or normalize(f.quote) not in normalize(t):
            errs.append(f"{w}: цитата не найдена дословно в {f.ref}: «{f.quote[:80]}»")
    if c.origin in ("news_fact", "alfa_view"):
        if not c.quote:
            errs.append(f"{where}: для {c.origin} обязательна дословная quote")
        else:
            nq = normalize(c.quote)
            texts = [deps.resolve_text(r) for r in c.refs if not deps.ref_error(r)]
            if not any(t and nq in normalize(t) for t in texts):
                errs.append(f"{where}: цитата не найдена дословно в {c.refs}: «{c.quote[:80]}»")
    return errs


def check_insight(deps: AgentDeps, it: Insight, i: int) -> list[str]:
    w = f"items[{i}]"
    errs: list[str] = []
    if not it.sources:
        errs.append(f"{w}: пустой sources")
    for s in it.sources:
        if not s.startswith(("article:", "web:")) or "#" in s:
            errs.append(f"{w}: source '{s}' должен быть article:<id> или web:<slug>")
        elif e := deps.ref_error(s):
            errs.append(f"{w}: {e}")
    for r in it.basis:
        if e := deps.ref_error(r):
            errs.append(f"{w}.basis: {e}")
    if len(it.consequences) > 6:
        errs.append(f"{w}.consequences: не больше 6 последствий, сейчас {len(it.consequences)}: объедини близкие или оставь главные")
    for name, claims in (("what_happened", it.what_happened), ("why_it_matters", it.why_it_matters),
                         ("consequences", it.consequences), ("bank_view", it.bank_view)):
        if name != "bank_view" and not claims:
            errs.append(f"{w}: пустое поле {name} (ответь на все шесть вопросов)")
        for j, c in enumerate(claims):
            errs += check_claim(deps, c, f"{w}.{name}[{j}]")
            if name == "consequences":
                n = len(c.details)
                if n < 2 and deps.mode == "full":
                    errs.append(f"{w}.consequences[{j}]: в details нужно от 2 до 5 шагов вывода, сейчас {n}")
                if len(c.applies.strip()) < 15:
                    errs.append(f"{w}.consequences[{j}]: заполни applies — коротко, почему это применимо именно к этой компании")
                for k, s in enumerate(c.details):
                    errs += check_claim(deps, s, f"{w}.consequences[{j}].details[{k}]")
    if not any(c.origin == "company_data" for c in it.why_it_matters):
        errs.append(f"{w}.why_it_matters: нужен хотя бы один claim с origin=company_data (факт о компании)")
    if not it.basis:
        errs.append(f"{w}: пустое поле basis")
    return errs


def check_digest(deps: AgentDeps, d: Digest) -> list[str]:
    errs: list[str] = []
    if deps.mode == "deep":
        if not 1 <= len(d.overall) <= 6:
            errs.append(f"overall: в глубоком дайджесте нужно от 1 до 6 утверждений о совокупном влиянии сюжетов, сейчас {len(d.overall)}")
        for j, c in enumerate(d.overall):
            errs += check_claim(deps, c, f"overall[{j}]")
    if len(d.items) > deps.cfg.digest.max_items:
        errs.append(f"пунктов {len(d.items)}, максимум {deps.cfg.digest.max_items}: оставь самые важные")
    events: dict[str, int] = {}
    for i, it in enumerate(d.items):
        errs += check_insight(deps, it, i)
        a = deps.article_by_ref(it.sources[0]) if it.sources else None
        key = (a.event_id if a and a.event_id else it.sources[0] if it.sources else f"#{i}")
        if key in events:
            errs.append(f"items[{i}] дублирует событие items[{events[key]}] ({key}): объедини через get_event_cluster")
        events.setdefault(key, i)
    return errs


def check_chat(deps: AgentDeps, a: ChatAnswer) -> list[str]:
    errs: list[str] = []
    for j, c in enumerate(a.claims):
        errs += check_claim(deps, c, f"claims[{j}]")
    return errs


def _raise(deps: AgentDeps, errs: list[str]) -> None:
    deps.counters.last_errors = list(errs)
    if errs:
        deps.counters.output_retries += 1
        log.warning("валидатор отклонил ответ (попытка %d): %s", deps.counters.output_retries, "; ".join(errs[:12]),
                    extra={"kind": "retry", "data": {"errors": errs[:12]}})
        raise ModelRetry("Исправь ответ:\n- " + "\n- ".join(errs[:12]))


def register_validators(agent: Agent, kind: str) -> None:
    if kind == "digest":
        @agent.output_validator
        def _v(ctx: RunContext[AgentDeps], out: Digest) -> Digest:
            for it in out.items:                      # лишние шаги вывода не повод отклонять ответ: оставляем первые пять
                for c in it.consequences:
                    c.details = c.details[:5]
                if ctx.deps.mode == "deep":           # глубокий режим прощает мелочи: битые ссылки в basis и лишние последствия отбрасываем сами
                    it.basis = [r for r in it.basis if not ctx.deps.ref_error(r)] or it.basis[:1]
                    it.consequences = it.consequences[:6]
            ctx.deps.counters.last_draft = out
            _raise(ctx.deps, check_digest(ctx.deps, out))
            log.info("валидатор: дайджест принят (%d пунктов)", len(out.items))
            return out
    else:
        @agent.output_validator
        def _c(ctx: RunContext[AgentDeps], out: ChatAnswer) -> ChatAnswer:
            ctx.deps.counters.last_draft = out
            _raise(ctx.deps, check_chat(ctx.deps, out))
            log.info("валидатор: ответ принят (%d claims)", len(out.claims))
            return out
