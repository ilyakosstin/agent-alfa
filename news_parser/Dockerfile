# Один образ для worker и api (разные команды в docker-compose.yml)
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 NEWS_PARSER_ROOT=/app

WORKDIR /app

# Зависимости отдельным слоем: пересобираются только при смене lock-файла
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra local-embeddings --no-install-project

COPY src ./src
COPY config ./config
COPY prompts ./prompts
COPY db ./db
COPY models ./models
COPY datasets ./datasets
RUN uv sync --frozen --no-dev --extra local-embeddings

CMD ["python", "-m", "news_parser", "run"]
