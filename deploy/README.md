# deploy — выкладка на сервер

```mermaid
flowchart LR
    L[deploy/deploy.sh<br/>или push в main] -->|tar по ssh| S
    subgraph S[сервер 91.188.212.151]
        C[общий caddy-docker-proxy :443<br/>по меткам контейнера] --> A[agent 127.0.0.1:18080<br/>API + сайт на $mol]
        A --> P[news_parser api :8000]
        W[news_parser worker] --> DB[(PostgreSQL)]
        P --> DB
    end
```

Сайт: **https://agent-alfa.91.188.212.151.ip.giper.dev** — весь фронтенд на $mol.

| Путь | Что |
|---|---|
| `/` | экран клиента «Альфа-Бизнес» с новостями для бизнеса ([`alfa_web`](../alfa_web/README.md)) |
| `/#!section=pipeline` | консоль разработчика и дашборд парсера: компании, база знаний, рейтинг сюжетов, запуск, прогоны, новости парсера ([`alfa_web`](../alfa_web/README.md)) |
| `/api/...` | API агента |

На сервере работает тот же корневой [`docker-compose.yml`](../docker-compose.yml), что и локально, плюс
[`docker-compose.server.yml`](docker-compose.server.yml):
- порты БД, API `news_parser` и агента закрыты снаружи (агент — `127.0.0.1:18080`);
- HTTPS даёт уже работающий на сервере `caddy-docker-proxy` по меткам `caddy*` контейнера агента, имя — `SITE`;
- дашборд парсера не поднимается (ходит в API `news_parser` из браузера).

Фронтенд собирается в образе агента (`agent/Dockerfile.server`, этап MAM), отдельно его выкладывать не нужно.

```bash
# первый раз: код + news_parser/.env и agent/.env (в git их нет)
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh --env
# дальше: только код
DEPLOY_HOST=user@91.188.212.151 deploy/deploy.sh
```

API `news_parser` с ноутбука: `ssh -L 8000:127.0.0.1:8000 user@91.188.212.151`.

Автовыкладка при пуше в `main` — `.github/workflows/deploy.yml`: variable `DEPLOY_HOST` (`user@91.188.212.151`) и
secret `DEPLOY_SSH_KEY` (приватный ключ, открытый — в `~/.ssh/authorized_keys` на сервере). Без `DEPLOY_HOST`
workflow пропускается.

Диск сервера общий с другими сервисами: образы собираются с `UV_NO_CACHE=1` (кэш uv не попадает в слои),
`deploy.sh` после сборки удаляет висящие образы.

API агента открыт без авторизации: запуск прогонов тратит бюджет LLM, его ограничивает `limits.daily_budget_rub`.
