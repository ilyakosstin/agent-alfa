"""Тонкая обёртка над OpenAI-совместимым API кейса (как в news_parser/agent): JSON-ответ, кэш на диске, учёт стоимости.

Ключ и id моделей берутся из ../../../agent/.env (тот же ключ, что у агента); переменные окружения приоритетнее.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT.parents[1] / "agent" / ".env"
CACHE_DIR = ROOT / "results" / ".llm_cache"

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def _load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("LLM_")})
    return env


def parse_json(text: str):
    t = _FENCE.sub("", (text or "").strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise


class Llm:
    """role: fast | strong | judge. Каждый вызов логируется в self.calls (для отчёта о стоимости методов)."""

    def __init__(self, method: str, use_cache: bool = True):
        env = _load_env()
        self.models = {"fast": env["LLM_FAST_MODEL"], "strong": env["LLM_STRONG_MODEL"],
                       "judge": "qwen/qwen3.6-35b-a3b"}  # id из GET /models (в agent/.env устарел)
        self.api = OpenAI(base_url=env["LLM_API_BASE_URL"], api_key=env["LLM_API_KEY"], timeout=240, max_retries=2)
        self.method, self.use_cache = method, use_cache
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def json(self, role: str, system: str, user: str, tag: str = "") -> dict:
        model = self.models[role]
        key = hashlib.sha256(json.dumps([model, system, user], ensure_ascii=False).encode()).hexdigest()[:24]
        f = CACHE_DIR / f"{key}.json"
        if self.use_cache and f.exists():
            rec = json.loads(f.read_text())
            self._log(tag, role, model, rec["tin"], rec["tout"], 0.0, 0, cached=True)
            return rec["out"]
        params = {"reasoning_effort": "none"} if role == "strong" else None
        last = ""
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for attempt in range(2):
            t0 = time.monotonic()
            resp = self.api.chat.completions.create(model=model, messages=msgs, temperature=0,
                                                    response_format={"type": "json_object"}, extra_body=params)
            u = resp.usage
            cost = getattr(u, "cost", None) or (u.model_extra or {}).get("cost") or 0.0
            self._log(tag, role, model, u.prompt_tokens, u.completion_tokens, float(cost),
                      int((time.monotonic() - t0) * 1000))
            content = resp.choices[0].message.content or ""
            try:
                out = parse_json(content)
                f.write_text(json.dumps({"out": out, "tin": u.prompt_tokens, "tout": u.completion_tokens},
                                        ensure_ascii=False))
                return out
            except json.JSONDecodeError as e:
                last = str(e)
                msgs = [*msgs, {"role": "assistant", "content": content},
                        {"role": "user", "content": "Это не валидный JSON. Верни исправленный JSON-объект без пояснений."}]
        raise RuntimeError(f"invalid json after retry: {last}")

    def _log(self, tag, role, model, tin, tout, cost, ms, cached=False):
        with self._lock:
            self.calls.append({"tag": tag, "role": role, "model": model, "tin": tin or 0, "tout": tout or 0,
                               "cost_rub": cost, "ms": ms, "cached": cached})

    def summary(self) -> dict:
        real = [c for c in self.calls if not c["cached"]]
        return {"calls": len(self.calls), "calls_uncached": len(real),
                "tokens_in": sum(c["tin"] for c in self.calls), "tokens_out": sum(c["tout"] for c in self.calls),
                "cost_rub_uncached": round(sum(c["cost_rub"] for c in real), 4),
                "llm_time_s": round(sum(c["ms"] for c in real) / 1000, 1)}
