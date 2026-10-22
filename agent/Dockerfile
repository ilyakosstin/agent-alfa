FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYDANTIC_AI_NO_BANNER=1

WORKDIR /app

# Зависимости отдельным слоем: пересобираются только при смене lock-файла
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY src ./src
COPY config.yaml scoring.yaml ./
COPY prompts ./prompts
COPY mock_data ./mock_data
COPY scripts ./scripts
COPY tests ./tests
RUN uv sync --frozen

# По умолчанию — дайджест на заглушке без LLM; с ключом: docker compose run agent python -m agent.run --company U_5658 --role cfo
CMD ["python", "-m", "agent.run", "--company", "U_5658", "--role", "cfo", "--stub"]
