import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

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
