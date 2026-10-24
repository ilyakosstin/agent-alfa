# deploy — бэкенд на сервер, фронт на GitHub Pages

```mermaid
flowchart LR
    GH[push в main] -->|.github/workflows/deploy.yml| SH[deploy.sh: rsync + docker compose up --build]
    SH --> S[(сервер)]
    subgraph S[сервер]
        C[Caddy :443<br/>HTTPS Let's Encrypt] --> A[agent :8080<br/>API + React-панель]
        A --> P[news_parser api :8000]
        W[news_parser worker] --> DB[(PostgreSQL)]
        P --> DB
    end
    PG[GitHub Pages<br/>business + panel на $mol] -->|fetch, CORS| C
```

## Сервер

Нужны Docker с compose-плагином и открытые порты 80/443. Имя для HTTPS — `SITE`, по умолчанию
`91-188-212-151.sslip.io` (sslip.io резолвит имя в IP, свой домен не нужен).

```bash
# первый раз: код + .env модулей (news_parser/.env, agent/.env, rag/.env — из локальных, в git их нет)
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env
# дальше: только код
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh
```

После выкладки: https://91-188-212-151.sslip.io/ — React-панель агента, `/api/meta` — API. API `news_parser`
наружу не открыт (агент ходит в него внутри compose), с ноутбука: `ssh -L 8000:127.0.0.1:8000 user@91.188.212.151`.

Автовыкладка при пуше в `main` — `.github/workflows/deploy.yml`. В настройках репозитория: variable
`DEPLOY_HOST` (`user@91.188.212.151`) и secret `DEPLOY_SSH_KEY` (приватный ключ, открытый — в `~/.ssh/authorized_keys`
на сервере). Без `DEPLOY_HOST` workflow пропускается.

| Файл | Что |
|---|---|
| `docker-compose.yml` | db, worker, api (news_parser), agent, caddy |
| `agent.Dockerfile` | образ агента: React-сборка `agent/web` + Python с `rag` (torch CPU), ~2,5 ГБ |
| `agent.config.yaml` | конфиг агента на сервере: новости по умолчанию из `news_parser` |
| `Caddyfile` | HTTPS и прокси на агента без буферизации SSE |
| `deploy.sh` | rsync кода (без `.env`, `data/`, PDF, сборок) и `docker compose up -d --build` |
| `pages.sh` | статика $mol для GitHub Pages |

API агента открыт без авторизации: запуск прогонов тратит бюджет LLM, его ограничивает
`limits.daily_budget_rub` агента.

## Фронт на GitHub Pages

Репозиторий проекта приватный, поэтому статика $mol (`business` — главная Альфа-Бизнеса, `panel` — панель агента)
пушится в ветку `gh-pages` отдельного публичного репозитория. Бандлы берутся с локального дев-сервера MAM:

```bash
cd ~/code/mam && npx mam &                                   # дев-сервер :9080
PAGES_REPO=git@github.com:<user>/<repo>.git deploy/pages.sh  # API_URL — адрес сервера, по умолчанию sslip.io
```

В репозитории Pages: Settings → Pages → Deploy from a branch → `gh-pages`. Главная — `business/-/index.html`
(корень редиректит туда), панель — `panel/-/index.html`, адрес API прописан в её `<meta name="bog_agentalfa_api">`.
