# $bog_agentalfa_panel

Панель агента на $mol — порт React-панели [`agent/web`](../agent/web) один к одному по экранам и API. Ходит в
сервер агента (`agent/src/agent/server.py`, `/api/...`).

Имя класса без дефиса (`$bog_agentalfa_panel_*`), файлы лежат плоско в `bog/agent-alfa/panel/` — как у
[`../dashboard`](../dashboard/README.md).

## Запуск

```sh
cd agent && uv run python -m agent.server          # API агента на :8080 (CORS открыт для дев-сервера MAM)
cd ../../.. && npm start                            # дев-сервер MAM из корня mam
open http://localhost:9080/bog/agent-alfa/panel/-/index.html
```

Адрес API: `#!api=http%3A%2F%2Fhost%3A8080`, иначе `<meta name="bog_agentalfa_api" content="https://...">` в `index.html`
(так собирается статика для GitHub Pages, `deploy/pages.sh`), иначе с дев-сервера (порт 9080) — `http://127.0.0.1:8080`,
иначе тот же origin. Собранная панель (`panel/-`) раздаётся сервером агента по
`http://127.0.0.1:8080/mol/index.html`.

## Экраны

| `section` | Что | Параметры адреса |
|---|---|---|
| `companies` | карточки компаний, форма новой мок-компании (`form=company`), профиль: описание, факты, теги, контрагенты, сырые данные | `company` |
| `data` | мок-данные: лента новостей (с поиском), веб-страницы, документы Альфы, макро, сценарии eval; статья справа | `tab`, `item`, `src=api` — статья из `news_parser` |
| `launch` | запуск агента: компания, роль, вопрос, режим профиля, что настоящее, а что mock (LLM / заглушка, лента mock / news_parser, база Альфы mock / RAG + LLM / RAG без LLM / сырые .md), модель и лимиты | `preset` — компания |
| `runs` | прогоны; прогон: дайджест (утверждения раскрываются — источник, цитата, рассуждение, ссылки; «Уточнить у агента» под каждой новостью), газета с перелистыванием (←/→), промежуточный результат при ошибке, расход, чат; справа — живая лента действий (SSE) | `run`, `view=paper` |

## Файлы

- `api.ts` — клиент API агента (`json` с кэшем и `reload`, `post` с текстом ошибки из `detail`).
- `stream.ts` — подписка на SSE `/api/runs/<id>/events`, закрывается вместе с атомом.
- `types.ts` — типы ответов API (`$bog_agentalfa_panel_dto_*`), `format.ts` — словари ролей и режимов, даты,
  разбор ссылок `article:` / `web:` / `alfa:` / `company:` в параметры адреса.
- Виды: `companies`, `company`, `company_form`, `data`, `article`, `launch`, `runs`, `run`, `digest`, `insight`,
  `claims`, `claim`, `message`, `log`, `event`, `paper`, `ref`, `tag`, `stat`.

## Тесты

```sh
curl -s -o /dev/null localhost:9080/bog/agent-alfa/panel/-/node.test.js && node bog/agent-alfa/panel/-/node.test.js
```

## Дизайн

Токены и стили контролов — те же, что у дашборда (UI-кит [core-components](https://github.com/core-ds/core-components),
MIT; без проприетарных шрифтов и логотипов, см. `THIRD_PARTY_NOTICES.md`). Цвета источников утверждений
(новость / банк / компания / AI) и газета — как в React-панели.
