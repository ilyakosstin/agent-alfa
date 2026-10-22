"""Клиент LLM API кейса: только JSON-ответы, без инструментов, журнал вызовов в памяти (стоимость из usage.cost)."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .settings import Settings

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)
# Похожее на наши разделители в недоверенном тексте вырезается (prompt injection)
_DELIM = re.compile(r"</?\s*(chunk|context|document|query|system|user|assistant)\b[^>]*>|<\|[^|>]{0,40}\|>", re.I)


def sanitize(text: str) -> str:
    return _DELIM.sub(" ", text or "")


def parse_json(text: str) -> Any:
    t = _FENCE.sub("", (text or "").strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        s, e = t.find("{"), t.rfind("}")
        if s >= 0 and e > s:
            return json.loads(t[s:e + 1])
        raise


@dataclass
class Call:
    purpose: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_rub: float
    latency_ms: int
    ok: bool
    error: str | None = None


@dataclass
class Llm:
    settings: Settings
    api: Any = None
    calls: list[Call] = field(default_factory=list)

    def __post_init__(self):
        if self.api is None:
            from openai import OpenAI

            self.api = OpenAI(base_url=self.settings.api_base, api_key=self.settings.api_key or "missing",
                              timeout=self.settings.get("llm.timeout_sec", 120), max_retries=1)

    @property
    def cost_rub(self) -> float:
        return sum(c.cost_rub for c in self.calls)

    def json(self, purpose: str, role: str, system: str, user: str, retries: int = 1) -> Any:
        """Вызов с JSON-ответом; невалидный JSON — один повтор с сообщением об ошибке."""
        model = self.settings.models[role]
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        extra = (self.settings.get("llm.request_params", {}) or {}).get(role) or None
        last = ""
        for _ in range(retries + 1):
            t0 = time.monotonic()
            try:
                resp = self.api.chat.completions.create(
                    model=model, messages=messages, temperature=self.settings.get("llm.temperature", 0),
                    response_format={"type": "json_object"}, extra_body=extra)
            except Exception as e:
                self.calls.append(Call(purpose, model, 0, 0, 0.0, int((time.monotonic() - t0) * 1000), False, str(e)))
                raise
            u = resp.usage
            cost = getattr(u, "cost", None) if u else None
            if cost is None and u is not None and getattr(u, "model_extra", None):
                cost = u.model_extra.get("cost")
            self.calls.append(Call(purpose, model, getattr(u, "prompt_tokens", 0) or 0,
                                   getattr(u, "completion_tokens", 0) or 0, float(cost or 0),
                                   int((time.monotonic() - t0) * 1000), True))
            content = resp.choices[0].message.content or ""
            try:
                return parse_json(content)
            except json.JSONDecodeError as e:
                last = str(e)
                messages += [{"role": "assistant", "content": content},
                             {"role": "user", "content": f"Ответ не является валидным JSON ({last}). Верни только JSON."}]
        raise ValueError(f"invalid JSON from LLM: {last}")
