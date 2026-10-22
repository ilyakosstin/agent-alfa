from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from news_parser.http import FetchError, Response
from news_parser.settings import ROOT, Config, Env, Settings

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.fixture
def settings() -> Settings:
    cfg = Config.model_validate({"logging": {"file": None}})
    env = Env(llm_api_key="test", llm_fast_model="fast-model", llm_strong_model="strong-model", llm_embedding_model="")
    return Settings(ROOT, cfg, env)


class FakeFetcher:
    """Отдаёт заранее заданные ответы по URL, без сети."""

    def __init__(self, pages: dict[str, bytes | int], sitemaps: list[str] | None = None):
        self.pages = pages
        self._sitemaps = sitemaps or []
        self.requested: list[str] = []

    def get(self, url: str, cache: dict | None = None) -> Response:
        self.requested.append(url)
        body = self.pages.get(url, 404)
        if isinstance(body, Exception):
            raise body
        if isinstance(body, int):
            if body == 304:
                return Response(url, 304, {}, b"", not_modified=True)
            return Response(url, body, {}, b"", text="")
        return Response(url, 200, {"content-type": "text/html; charset=utf-8"}, body, text=body.decode("utf-8"))

    def sitemaps_from_robots(self, url: str) -> list[str]:
        return list(self._sitemaps)


class FakeChat:
    """Мок OpenAI-клиента: отдаёт ответы по очереди, запоминает запросы."""

    def __init__(self, replies: list[str | dict]):
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        r = self.replies.pop(0)
        content = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))


__all__ = ["FakeChat", "FakeFetcher", "FetchError", "fixture"]
