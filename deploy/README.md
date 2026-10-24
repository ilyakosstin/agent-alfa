# deploy — выкладка на сервер

```mermaid
flowchart LR
    GH[push в main] -->|.github/workflows/deploy.yml| SH[deploy.sh: rsync + docker compose up --build]
    L[ноутбук: deploy/deploy.sh] --> SH
    SH --> S
    subgraph S[сервер 91.188.212.151]
        C[общий caddy-docker-proxy :443<br/>по меткам контейнера] --> A[agent 127.0.0.1:18080<br/>API, React-панель, статика $mol]
        A --> P[news_parser api :8000]
        W[news_parser worker] --> DB[(PostgreSQL)]
        P --> DB
    end
```

Адрес: **https://agent-alfa.91.188.212.151.ip.giper.dev**

| Путь | Что |
|---|---|
| `/` | React-панель агента (`agent/web`) |
| `/business/-/index.html` | главная Альфа-Бизнеса на $mol с входом в агента |
| `/panel/-/index.html` | панель агента на $mol |
| `/api/...` | API агента |

HTTPS даёт уже работающий на сервере `caddy-docker-proxy`: он читает метки `caddy*` контейнера `agent` и проксирует
на `127.0.0.1:18080`. Имя меняется переменной `SITE`. API `news_parser` наружу не открыт, с ноутбука:
`ssh -L 8000:127.0.0.1:8000 user@91.188.212.151`.

```bash
# первый раз: код + .env модулей (news_parser/.env, agent/.env, rag/.env — из локальных, в git их нет)
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env
# дальше: только код
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh
```

Сборки $mol (`business/-`, `panel/-`) `deploy.sh` берёт с локального дев-сервера MAM (`cd ~/code/mam && npx mam`)
и проверяет аудит; если дев-сервер не запущен, статика на сервере остаётся прежней.

Автовыкладка при пуше в `main` — `.github/workflows/deploy.yml`: в настройках репозитория variable `DEPLOY_HOST`
(`user@91.188.212.151`) и secret `DEPLOY_SSH_KEY` (приватный ключ, открытый — в `~/.ssh/authorized_keys` на сервере).
Без `DEPLOY_HOST` workflow пропускается. В CI нет MAM, поэтому статику $mol обновляет только выкладка с ноутбука.

| Файл | Что |
|---|---|
| `docker-compose.yml` | db, worker, api (news_parser), agent с метками для Caddy |
| `agent.Dockerfile` | образ агента: React-сборка `agent/web` + Python с `rag` (torch CPU), ~2,5 ГБ |
| `agent.config.yaml` | конфиг агента на сервере: новости по умолчанию из `news_parser` |
| `deploy.sh` | rsync кода (без `.env`, `data/`, PDF, сборок) и статики $mol, `docker compose up -d --build` |

API агента открыт без авторизации: запуск прогонов тратит бюджет LLM, его ограничивает
`limits.daily_budget_rub` агента.
