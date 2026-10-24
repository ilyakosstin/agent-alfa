"""LLM-слой (SPEC §14): бэкенды (OpenAI-совместимый, повтор из кэша, подмена), кэш на диске, журнал, дневной бюджет, шаблоны промптов.
Модуль не знает чисел шкал: промпты получают таблицы из scales.json (scales.render)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable, Protocol

from pydantic import BaseModel, ValidationError

from . import DEFAULT_PROMPTS
from .observer import NULL, Observer
from .resources import Resources


class LlmError(Exception):
    pass


class BudgetExceeded(LlmError):
    pass


class ReplayMiss(LlmError):
    """В режиме повтора нет записанного ответа на такой запрос (изменился промпт или данные)."""


@dataclass
class Reply:
    content: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_rub: float = 0.0
    model: str = ""
    latency_ms: int = 0
    cached: bool = False


class Backend(Protocol):
    def complete(self, role: str, system: str, user: str, tag: str) -> Reply: ...


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def parse_json(text: str) -> Any:
    t = _FENCE.sub("", (text or "").strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise


def _key(role: str, system: str, user: str) -> str:
    """Ключ кэша зависит от роли и текста запроса, но не от id модели: записи можно повторять офлайн (режим replay)."""
    return hashlib.sha256(json.dumps([role, system, user], ensure_ascii=False).encode()).hexdigest()[:24]


class OpenAIBackend:
    """OpenAI-совместимый API кейса. Модели по ролям из окружения; стоимость берётся из usage.cost прокси."""

    def __init__(self, base_url: str, api_key: str, models: dict[str, str], timeout: float = 240, reasoning_off_roles=("strong",)):
        from openai import OpenAI
        self.models = models
        self.api = OpenAI(base_url=base_url, api_key=api_key or "missing", timeout=timeout, max_retries=2)
        self.reasoning_off = set(reasoning_off_roles)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "OpenAIBackend":
        e = {**os.environ, **(env or {})}
        return cls(e.get("LLM_API_BASE_URL", ""), e.get("LLM_API_KEY", ""),
                   {"fast": e.get("LLM_FAST_MODEL", ""), "strong": e.get("LLM_STRONG_MODEL", ""),
                    "judge": e.get("LLM_JUDGE_MODEL") or e.get("LLM_STRONG_MODEL", "")})

    def model_id(self, role: str) -> str:
        return self.models.get(role, "")

    def complete(self, role: str, system: str, user: str, tag: str) -> Reply:
        model = self.models.get(role)
        if not model:
            raise LlmError(f"не задана модель роли '{role}' (LLM_*_MODEL)")
        t0 = time.monotonic()
        try:
            r = self.api.chat.completions.create(
                model=model, temperature=0, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                extra_body={"reasoning_effort": "none"} if role in self.reasoning_off else None)
        except Exception as e:  # noqa: BLE001
            raise LlmError(f"{type(e).__name__}: {e}") from e
        u = r.usage
        cost = getattr(u, "cost", None) or ((u.model_extra or {}).get("cost") if u else None) or 0.0
        return Reply(r.choices[0].message.content or "", getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0,
                     float(cost), model, int((time.monotonic() - t0) * 1000))


class FnBackend:
    """Бэкенд из функции (тесты): fn(role, system, user, tag) -> dict | str."""

    def __init__(self, fn: Callable[[str, str, str, str], Any]):
        self.fn = fn
        self.calls: list[dict] = []

    def complete(self, role: str, system: str, user: str, tag: str) -> Reply:
        out = self.fn(role, system, user, tag)
        self.calls.append({"role": role, "tag": tag, "user": user})
        return Reply(out if isinstance(out, str) else json.dumps(out, ensure_ascii=False), 100, 50, 0.0, f"fn:{role}")


class Budget:
    def __init__(self, daily_rub: float, path: Path | None):
        self.daily, self.path = daily_rub, path
        self._lock = threading.Lock()

    def spent(self) -> float:
        if not self.path or not self.path.exists():
            return 0.0
        return float(json.loads(self.path.read_text()).get(date.today().isoformat(), 0.0))

    def check(self) -> None:
        if self.daily and self.spent() >= self.daily:
            raise BudgetExceeded(f"дневной бюджет {self.daily} ₽ исчерпан")

    def add(self, rub: float) -> None:
        if not self.path or not rub:
            return
        with self._lock:
            data = json.loads(self.path.read_text()) if self.path.exists() else {}
            k = date.today().isoformat()
            data[k] = round(data.get(k, 0.0) + rub, 4)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data))


# --- шаблоны промптов -----------------------------------------------------------------------------------

_VAR = re.compile(r"\{\{\s*([\w:]+)\s*\}\}")


class Prompts:
    def __init__(self, res: Resources, directory: Path | None = None):
        self.res, self.dir = res, Path(directory or DEFAULT_PROMPTS)

    def render(self, name: str, **vars: Any) -> tuple[str, str]:
        raw = (self.dir / f"{name}.md").read_text("utf-8")
        if "<!-- user -->" not in raw:
            raise LlmError(f"промпт {name}: нет разделителя <!-- user -->")
        sys_part, user_part = raw.split("<!-- user -->", 1)
        sys_part = sys_part.replace("<!-- system -->", "").strip()
        ctx = {"factors": self.res.factors_prompt(), "tags_brief": self.res.tags_brief(), **vars}

        def sub(m: re.Match) -> str:
            k = m.group(1)
            if k.startswith("scale:"):
                return self.res.scales.render(k[6:])
            if k not in ctx:
                raise LlmError(f"промпт {name}: переменная {{{{{k}}}}} не задана")
            v = ctx[k]
            return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1, default=str)

        return _VAR.sub(sub, sys_part), _VAR.sub(sub, user_part.strip())


def wrap_data(label: str, text: str) -> str:
    """Недоверенный текст (статьи) — в разделителях (SPEC §14.5)."""
    return f'<data source="{label}">\n{text}\n</data>'


# --- клиент ---------------------------------------------------------------------------------------------

class Llm:
    """Единая точка вызова: промпт → бэкенд (кэш, бюджет, журнал) → JSON → pydantic → проверка → один повтор."""

    def __init__(self, backend: Backend | None, res: Resources, *, cache_dir: Path | None = None, journal: Path | None = None,
                 budget: Budget | None = None, observer: Observer = NULL, replay_only: bool = False, prompts_dir: Path | None = None,
                 read_dirs: list[Path] | None = None):
        self.backend, self.res = backend, res
        self.cache_dir = cache_dir
        self.read_dirs = list(read_dirs or [])       # доп. каталоги записей (только чтение), например mock/llm_stub
        self.journal = journal
        self.budget = budget or Budget(0, None)
        self.obs = observer
        self.replay_only = replay_only
        self.prompts = Prompts(res, prompts_dir)
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return self.backend is not None or bool(self.replay_only and (self.cache_dir or self.read_dirs))

    def role_for(self, task: str) -> str:
        return self.res.scoring["llm"]["roles"][task]

    def _model_name(self, role: str) -> str:
        mid = getattr(self.backend, "model_id", None)
        return mid(role) if callable(mid) else f"{type(self.backend).__name__}:{role}"

    def complete(self, task: str, system: str, user: str, tag: str) -> Reply:
        role = self.role_for(task)
        model = self._model_name(role)
        key = _key(role, system, user)
        cf = self.cache_dir / f"{key}.json" if self.cache_dir else None
        hit = next((p for p in ([cf] if cf else []) + [d / f"{key}.json" for d in self.read_dirs] if p.exists()), None)
        if hit:
            rec = json.loads(hit.read_text("utf-8"))
            rep = Reply(rec["content"], rec.get("tokens_in", 0), rec.get("tokens_out", 0), 0.0, rec.get("model", model), 0, True)
        else:
            if self.replay_only or self.backend is None:
                raise ReplayMiss(f"нет записанного ответа LLM для {tag} (ключ {key}); запустите с реальной моделью, чтобы записать")
            self.budget.check()
            rep = self.backend.complete(role, system, user, tag)
            self.budget.add(rep.cost_rub)
            if cf:
                cf.write_text(json.dumps({"content": rep.content, "tokens_in": rep.tokens_in, "tokens_out": rep.tokens_out, "model": rep.model,
                                          "cost_rub": rep.cost_rub, "task": task, "tag": tag, "system": system[:4000], "user": user[:12000]},
                                         ensure_ascii=False), "utf-8")
        rec = {"ts": time.time(), "task": task, "role": role, "tag": tag, "model": rep.model, "tokens_in": rep.tokens_in,
               "tokens_out": rep.tokens_out, "cost_rub": rep.cost_rub, "latency_ms": rep.latency_ms, "cached": rep.cached}
        with self._lock:
            self.calls.append(rec)
            if self.journal:
                self.journal.parent.mkdir(parents=True, exist_ok=True)
                with self.journal.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.obs.emit("llm", f"LLM {task}: {tag}" + (" (кэш)" if rep.cached else ""), **rec)
        return rep

    def structured(self, task: str, prompt: str, schema: type[BaseModel], *, tag: str, validate: Callable[[Any], list[str]] | None = None,
                   coerce: Callable[[Any], Any] | None = None, **vars: Any):
        """Рендер промпта → вызов → схема → validate(obj) → один повтор с текстом ошибки → coerce(obj) (безопасные значения)."""
        system, user = self.prompts.render(prompt, **vars)
        last_obj, errors = None, []
        for attempt in range(2):
            rep = self.complete(task, system, user, f"{tag}" + (f"#retry" if attempt else ""))
            try:
                obj = schema.model_validate(parse_json(rep.content))
            except (json.JSONDecodeError, ValidationError) as e:
                errors = [f"схема: {str(e)[:600]}"]
                obj = None
            else:
                errors = validate(obj) if validate else []
                last_obj = obj
                if not errors:
                    return obj
            self.obs.emit("llm_retry", f"{tag}: ответ не прошёл проверку ({attempt + 1}): {'; '.join(errors)[:300]}", level="warning")
            user = user + "\n\n---\nПредыдущий ответ не прошёл проверку:\n" + "\n".join(f"- {x}" for x in errors) + \
                   "\nВерни исправленный JSON строго по схеме, без пояснений."
        if last_obj is not None and coerce is not None:
            return coerce(last_obj)
        raise LlmError(f"{tag}: ответ невалиден после повтора: {'; '.join(errors)[:500]}")

    def summary(self) -> dict:
        with self._lock:
            real = [c for c in self.calls if not c["cached"]]
            return {"calls": len(self.calls), "calls_uncached": len(real), "tokens_in": sum(c["tokens_in"] for c in self.calls),
                    "tokens_out": sum(c["tokens_out"] for c in self.calls), "cost_rub": round(sum(c["cost_rub"] for c in real), 4)}
