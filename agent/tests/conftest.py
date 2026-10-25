import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


def _mock_config() -> None:
    """Тесты работают на мок-данных: в боевом config.yaml лента — настоящий news_parser, а поиск в интернете выключен."""
    import tempfile
    from pathlib import Path

    import yaml
    raw = yaml.safe_load((Path(__file__).resolve().parents[1] / "config.yaml").read_text(encoding="utf-8"))
    raw["news"]["source"] = "mock"
    raw["limits"].update(max_web_searches=5, max_web_fetches=8)
    tmp = Path(tempfile.mkdtemp())
    raw["trace"] = {"dir": str(tmp / "runs")}      # прогоны и база компаний (SQLite, засевается моками) — во временном каталоге
    os.environ.pop("AGENT_DATABASE_URL", None)
    path = tmp / "config.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    os.environ["AGENT_CONFIG"] = str(path)


_mock_config()

from agent.agent import make_deps  # noqa: E402
from agent.config import load_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture
def tmp_cfg(cfg, tmp_path):
    """Конфиг, пишущий трассы во временный каталог."""
    return cfg.model_copy(update={"trace": cfg.trace.model_copy(update={"dir": str(tmp_path)})})


@pytest.fixture
def make(cfg, tmp_path):
    def _make(company="U_5658", role="ceo", **kw):
        deps = make_deps(cfg, company, role, run_dir=tmp_path / "run", **kw)
        return deps, SimpleNamespace(deps=deps)
    return _make
