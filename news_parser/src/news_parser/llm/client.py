"""Обёртка над OpenAI-совместимым API: JSON-ответ, валидация Pydantic с одним повтором, журнал llm_calls, бюджет."""
from __future__ import annotations

import json
import re
import time
from typing import Any, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from ..logging_setup import get_logger
from ..settings import Settings
from .budget import Budget, cost_rub
from .prompts import Prompt

log = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


class LlmError(Exception):
    pass


def parse_json(text: str) -> Any:
    """JSON из ответа модели: снимает ```-ограждение, берёт первый объект верхнего уровня."""
    t = _FENCE.sub("", (text or "").strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start >= 0 and end > start:
            return json.loads(t[start:end + 1])
        raise


def reported_cost(usage, cfg, role: str) -> float:
    """Стоимость вызова в рублях: `usage.cost` от прокси API кейса (LiteLLM), иначе — по ценам из pipeline.yaml."""
    if usage is None:
        return 0.0
    cost = getattr(usage, "cost", None)
    if cost is None and getattr(usage, "model_extra", None):
        cost = usage.model_extra.get("cost")
    try:
        if cost is not None:
            return float(cost)
    except (TypeError, ValueError):
        pass
    return cost_rub(cfg, role, usage.prompt_tokens or 0, usage.completion_tokens or 0)


class LlmClient:
    def __init__(self, settings: Settings, conn=None, api: OpenAI | None = None):
        self.settings = settings
        self.cfg = settings.cfg.llm
        self.conn = conn
        self.budget = Budget(self.cfg, conn)
        self.api = api or OpenAI(base_url=settings.env.llm_api_base_url, api_key=settings.env.llm_api_key or "missing",
                                 timeout=self.cfg.request_timeout_sec, max_retries=self.cfg.max_retries)
        self.run_tokens = 0
        self.run_cost = 0.0

    def _log_call(self, stage: str, article_id: int | None, role: str, model: str, prompt_name: str,
                  tokens_in: int, tokens_out: int, cost: float, latency_ms: int, ok: bool, error: str | None) -> None:
        self.run_tokens += tokens_in + tokens_out
        self.run_cost += cost
        log.info("llm call", stage=stage, article=article_id, role=role, model=model, prompt=prompt_name,
                 tokens_in=tokens_in, tokens_out=tokens_out, cost_rub=round(cost, 4), dur_ms=latency_ms, ok=ok,
                 **({"error": error[:200]} if error else {}))
        if self.conn is not None:
            self.conn.execute(
                "INSERT INTO llm_calls (stage, article_id, model_role, model, prompt_name, tokens_in, tokens_out, "
                "cost_rub, latency_ms, ok, error) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (stage, article_id, role, model, prompt_name, tokens_in, tokens_out, cost, latency_ms, ok, error),
            )

    def chat(self, stage: str, role: str, prompt_name: str, messages: list[dict[str, str]],
             article_id: int | None = None) -> str:
        """Один вызов без инструментов, ответ — JSON-объект (строкой)."""
        return self.chat_usage(stage, role, prompt_name, messages, article_id)[0]

    def chat_usage(self, stage: str, role: str, prompt_name: str, messages: list[dict[str, str]],
                   article_id: int | None = None) -> tuple[str, int, int, float]:
        """То же, что chat, плюс (токены на входе, токены на выходе, стоимость ₽) — для внешних потребителей (news_rating)."""
        self.budget.check()
        model = self.settings.model_id(role)
        if not model:
            raise LlmError(f"model id for role '{role}' is not set in .env")
        log.debug("llm request", stage=stage, article=article_id, messages=json.dumps(messages, ensure_ascii=False))
        t0 = time.monotonic()
        try:
            resp = self.api.chat.completions.create(
                model=model, messages=messages, temperature=self.cfg.temperature,
                response_format={"type": "json_object"},
                extra_body=self.cfg.request_params.get(role) or None,
            )
        except Exception as e:
            self._log_call(stage, article_id, role, model, prompt_name, 0, 0, 0.0,
                           int((time.monotonic() - t0) * 1000), False, f"{type(e).__name__}: {e}")
            raise LlmError(str(e)) from e
        usage = resp.usage
        tin, tout = (usage.prompt_tokens or 0, usage.completion_tokens or 0) if usage else (0, 0)
        content = resp.choices[0].message.content or ""
        self._log_call(stage, article_id, role, model, prompt_name, tin, tout, reported_cost(usage, self.cfg, role),
                       int((time.monotonic() - t0) * 1000), True, None)
        log.debug("llm response", stage=stage, article=article_id, content=content)
        return content, tin, tout, reported_cost(usage, self.cfg, role)

    def structured(self, stage: str, role: str, prompt: Prompt, schema: type[T], article_id: int | None = None,
                   **vars) -> T:
        """Рендер промпта → вызов → валидация. При ошибке — один повтор с текстом ошибки (SPEC §8.3)."""
        messages = prompt.render(**vars)
        last_error = ""
        for attempt in range(2):
            content = self.chat(stage, role, prompt.name, messages, article_id)
            try:
                return schema.model_validate(parse_json(content))
            except (json.JSONDecodeError, ValidationError) as e:
                last_error = str(e)[:2000]
                log.warning("llm response invalid", stage=stage, article=article_id, attempt=attempt + 1,
                            error=last_error[:300])
                messages = [*messages, {"role": "assistant", "content": content},
                            {"role": "user", "content": "Ответ не прошёл проверку схемы. Ошибка:\n" + last_error +
                             "\nВерни исправленный JSON строго по схеме, без пояснений."}]
        raise LlmError(f"invalid response after retry: {last_error[:500]}")
