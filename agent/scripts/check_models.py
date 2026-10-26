"""Первый шаг: проверить на эндпоинте, какие модели умеют tool calling и response_format (plan/agentfw.md, п. 1).

Запуск: python scripts/check_models.py   (читает единый .env в корне)
Агент запускать только на модели с работающим tool calling.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent.config import Env  # noqa: E402

TOOL = {"type": "function", "function": {"name": "get_weather", "description": "Погода в городе",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
SCHEMA = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"], "additionalProperties": False}}}


def post(env: Env, body: dict) -> dict:
    r = httpx.post(f"{env.llm_api_base_url}/chat/completions", json=body, timeout=120,
                   headers={"Authorization": f"Bearer {env.llm_api_key}"})
    r.raise_for_status()
    return r.json()


def main() -> None:
    env = Env()
    for role in ("fast", "strong", "judge"):
        model = env.model_id(role)
        if not model:
            print(f"{role}: модель не задана")
            continue
        res = {"role": role, "model": model}
        try:
            d = post(env, {"model": model, "messages": [{"role": "user", "content": "Какая погода в Москве? Вызови инструмент."}],
                           "tools": [TOOL], "max_tokens": 200})
            res["tools"] = bool(d["choices"][0]["message"].get("tool_calls"))
        except Exception as e:  # noqa: BLE001
            res["tools"] = f"ошибка: {e}"
        try:
            d = post(env, {"model": model, "messages": [{"role": "user", "content": "Ответь JSON с полем city = Москва."}],
                           "response_format": SCHEMA, "max_tokens": 100})
            json.loads(d["choices"][0]["message"]["content"])
            res["response_format"] = True
        except Exception as e:  # noqa: BLE001
            res["response_format"] = f"ошибка: {e}"
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
