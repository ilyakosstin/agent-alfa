# Один образ для worker и api (разные команды в docker-compose.yml).
# Контекст сборки — корень репозитория (context: .. в docker-compose.yml): нужен соседний пакет news_rating (сюжеты).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv

ENV UV_NO_CACHE=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 NEWS_PARSER_ROOT=/app UV_HTTP_TIMEOUT=600

WORKDIR /app

# Зависимости отдельным слоем: пересобираются только при смене lock-файла; UV_NO_CACHE — кэш uv (torch ~1 ГБ) не попадает в образ
COPY news_rating /news_rating
COPY news_parser/pyproject.toml news_parser/uv.lock news_parser/README.md ./
RUN uv sync --frozen --no-dev --extra local-embeddings --no-install-project

COPY news_parser/src ./src
COPY news_parser/config ./config
COPY news_parser/prompts ./prompts
COPY news_parser/db ./db
COPY news_parser/models ./models
COPY news_parser/datasets ./datasets
RUN uv sync --frozen --no-dev --extra local-embeddings

CMD ["python", "-m", "news_parser", "run"]
