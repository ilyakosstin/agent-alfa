# Сервис агента для сервера: API + React-панель (agent/web) + база знаний rag. Контекст сборки — корень репозитория.
FROM node:22-slim AS web
WORKDIR /web
COPY agent/web/package.json agent/web/package-lock.json ./
RUN npm ci
COPY agent/web ./
RUN npm run build

FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYDANTIC_AI_NO_BANNER=1

COPY rag /app/rag
WORKDIR /app/agent

# Зависимости отдельным слоем: пересобираются только при смене lock-файла
COPY agent/pyproject.toml agent/uv.lock ./
RUN uv sync --frozen --no-dev --group rag --group web --no-install-project

COPY agent ./
COPY --from=web /web/dist ./web/dist
RUN uv sync --frozen --no-dev --group rag --group web

EXPOSE 8080
CMD ["python", "-m", "agent.server", "--host", "0.0.0.0", "--port", "8080"]
