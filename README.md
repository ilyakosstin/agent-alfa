# agent-alfa — новостная аналитика для крупного бизнеса

Решение кейса «Альфа Хак — Новостная аналитика для принятия бизнес-решений» (условие — [`Альфа Хак_Новостная аналитика.pdf`](Альфа%20Хак_Новостная%20аналитика.pdf)).
Сервис отбирает события, значимые для конкретной компании, и объясняет их влияние с учётом данных компании и позиции Альфа-Банка.

## Как устроено

Два сервиса и общие данные:

```mermaid
flowchart LR
    subgraph sources["Источники"]
        WEB[Сайты СМИ и регуляторов<br/>RSS / sitemap / главная]
        PDF[PDF аналитики<br/>Альфа-Банка]
        CSV[(data/*.csv<br/>компании, платежи, физлица)]
    end

    PDF --> BP3[bank_parser3<br/>PDF → чистый Markdown<br/>VLM + очистка + OCR-фикс]
    BP3 -->|clean/*.md| NP
    BP3 -->|clean/*.blocks.jsonl| RAG[rag<br/>BM25 + векторы + LLM-реранкинг<br/>ответы с цитатами]
    WEB --> NP[news_parser<br/>сбор, извлечение, фильтр,<br/>header/body LLM, эмбеддинги]
    NP --> PG[(PostgreSQL)]
    PG --> API[news_parser API v1<br/>/news, /news/search, /parse]

    API --> AG[agent<br/>PydanticAI-агент<br/>скоринг под компанию,<br/>интерпретация]
    RAG -->|AlfaKB: search_alfa_kb,<br/>get_alfa_doc| AG
    CSV --> AG
    AG --> UI[Интерфейс Альфа-Бизнеса]
```

- **Сервис данных** (этот репозиторий: `news_parser`, `bank_parser3`, `rag`) — собирает и размечает новости и аналитику банка,
  **без ранжирования под клиента**. Отдаёт данные агенту по API и как библиотека.
- **Сервис агента** (`agent/`, см. [`agent/SPEC.md`](agent/SPEC.md)) — знает компанию, ранжирует события под неё,
  интерпретирует, проверяет себя. Пока работает на моках; реальные данные подключаются заменой репозиториев.

## Модули

| Каталог | Что это | Статус | Документация |
|---|---|---|---|
| [`news_parser/`](news_parser) | Сбор новостей с 13 источников (Интерфакс, РБК, ПРАЙМ, Ведомости, Коммерсантъ, ЦБ, Мосбиржа …) и аналитики Альфы: извлечение текста, дедупликация, фильтр «не про бизнес», LLM-разметка в осях клиентских данных (header) и атомарные факты/числа с проверенными цитатами (body). PostgreSQL, FastAPI, Docker | работает: 6–7 источников дают статьи, ~450 статей в БД, ~0,15 ₽ на статью | [README](news_parser/README.md), [SPEC](news_parser/SPEC.md), [API v1](news_parser/docs/api_v1.md) |
| [`bank_parser3/`](bank_parser3) | PDF аналитики → чистый Markdown: opendataloader-pdf + docling + OCR, графики описывает VLM; постобработка убирает логотипы, текст графиков, дисклеймеры, колонтитулы и чинит ошибки OCR (детерминированно + LLM с проверкой) | работает на 9 материалах кейса | [README](bank_parser3/README.md) |
| [`rag/`](rag) | База знаний по аналитике Альфы: чанки по секциям, LLM-разметка, BM25 с лемматизацией + векторный поиск (e5-base), переформулировка запроса + RRF, LLM-реранкинг, ответы с дословными цитатами и ссылкой на страницу; адаптер под инструменты агента | работает, метрики — в README | [README](rag/README.md) |
| `agent/` | Агент (Илья) | спецификация, мок-версия в работе | [SPEC](agent/SPEC.md), [TOOLS](agent/TOOLS.md) |
| `alfa_web/` | Единый $mol-SPA (экран клиента «Альфа-Бизнес» с новостями для бизнеса + консоль разработчика агента + дашборд парсера; заменил `agent/web` на React, `panel/`, `dashboard/` и `business/`): компании и **все их теги по новой системе** (SPEC_tags), база знаний Альфы, рейтинг сюжетов (конвейер, профили, сюжеты, качество, справочники, LLM), фоновая обработка, запуск, прогоны, дайджест, газета, чат, **новости парсера** (настоящие статьи, источники, расход LLM) | работает | [README](alfa_web/README.md) |
| `parsing_baseline/` | Markdown аналитики от первой версии PDF-парсера (до очистки) — оставлен для сравнения; актуальные — `bank_parser3/clean/` | архив | — |
| `docling_parser/`, `mineru_parser/` | Ранние эксперименты с PDF-парсерами (docling без OCR, MinerU) | архив | docstring в `parser.py` |
| `schema/` | Черновики формата ответа агента | черновик | — |
| `main.ipynb`, `column_description.md`, `notes.md` | Анализ клиентских данных (платежи, корреляции), описание колонок, заметки команды | — | см. также [`news_parser/docs/data_analysis.md`](news_parser/docs/data_analysis.md) |

## Поток данных подробно

1. **Аналитика банка.** `analit/*.pdf` → `bank_parser3` (`parser.py` → `postprocess.py`) → `bank_parser3/clean/<имя>.md` и
   `.blocks.jsonl`. Markdown загружает `news_parser ingest-alfa` (источник `alfa`, тип `alfa_analytics`) — дальше те же
   стадии, что у новостей. Блоки индексирует `rag build`.
2. **Новости.** `news_parser` worker раз в `tick_sec` опрашивает источники (`config/sources.yaml`) → canonical URL → скачивание
   (robots.txt, rate limit, защита от SSRF) → trafilatura + JSON-LD → дедупликация по тексту → фильтр по рубрикам и
   классификатору (эмбеддинги e5-base + logreg, recall 0,95) → чанки → **header** (Gemma 4 26B: тип события, ОКВЭД, продукты банка,
   регионы, страны ВЭД, макрофакторы, размер бизнеса, `business_relevance`) → **body** (GLM-5.3-Flash: факты
   `fact/forecast/opinion` и числа, каждое с дословной цитатой, проверенной кодом).
3. **Разбор по запросу.** Агент присылает URL в `POST /api/v1/parse` → worker прогоняет его вне очереди за 20–40 с.
4. **Агент** берёт новости из `GET /api/v1/news` (фильтры по тегам), ищет `GET /api/v1/news/search`, позицию банка —
   `alfa_rag.kb.AlfaKB`, профиль компании — из `data/*.csv`; ранжирует и интерпретирует сам.

Оси разметки совпадают с колонками клиентских данных: `okved_sections/okved_codes` ↔ `MAINOKVED_CODE`,
`products_affected` ↔ `CL_PRODUCT_*_MARK`, `FACTORING_MARK`, `FTS_FLAG`, `trade_countries` ↔ `FTS_COUNTRY_NAME`,
`regions` ↔ `REGION`, `company_size_relevance` ↔ выручка и численность, `ownership_relevance` ↔ `OKFS_NAME`
([`news_parser/config/taxonomy.yaml`](news_parser/config/taxonomy.yaml), [`data_analysis.md`](news_parser/docs/data_analysis.md)).

## Модели и бюджет

Только модели из Приложения 3 кейса через общий ключ LLM API (`https://changellenge.up.railway.app/v1`; с российского хостинга, в том числе с нашего сервера, — шлюз `https://api.alfahack-gateway26.ru/v1` с тем же ключом и бюджетом; лимит **500 ₽/сутки
на ключ**, стоимость каждого вызова приходит в `usage.cost`).

| Где | Модель | Зачем |
|---|---|---|
| news_parser header, фолбэк извлечения, разметка датасета; bank_parser3 OCR-фикс; rag разметка, переформулировка, реранкинг | Gemma 4 26B A4B (`google/gemma-4-26b-a4b-it`) | дешёвые структурированные шаги |
| news_parser body; rag ответы | GLM-5.3-Flash (`z-ai/glm-5.3-flash`, `reasoning_effort: none`) | факты, числа, ответы с цитатами |
| bank_parser3 описание графиков | Qwen3-VL-30B-A3B (`qwen/qwen3-vl-30b-a3b-instruct`) | картинки |
| rag генерация вопросов и LLM-судья | DeepSeek-V4.1-Flash | оценка другой моделью |

Эндпоинта эмбеддингов на API нет, поэтому эмбеддинги считает локальная модель `intfloat/multilingual-e5-base`
(sentence-transformers, CPU, без бюджета). Поиск везде гибридный: BM25 / full-text PostgreSQL + векторы через RRF;
в `rag` — ещё LLM-переформулировка и реранкинг. Классификатор «бизнес / не бизнес» в `news_parser` — тоже на эмбеддингах.

**Бюджет.** Лимит ключа 500 ₽/сутки делится: `news_parser` — `llm.daily_budget_rub: 200` (считается по `llm_calls`,
при исчерпании LLM-стадии ждут следующих суток, остальные работают), агент — `limits.daily_budget_rub: 250`
([`agent/SPEC.md`](agent/SPEC.md) §3), ~50 ₽ запас на `rag`, `bank_parser3` и eval.

## Быстрый старт (сервис данных)

```bash
# ключ LLM API кейса — в .env каждого модуля (см. .env.example)
cd news_parser && cp .env.example .env && docker compose up -d --build   # БД + worker + API :8000
open http://localhost:8000/docs                                           # Swagger
curl 'localhost:8000/api/v1/news?limit=5'
curl -X POST localhost:8000/api/v1/parse -H 'Content-Type: application/json' -d '{"url":"https://...","wait_sec":60}'

cd ../rag && cp .env.example .env && uv sync
uv run python -m alfa_rag ask "Что банк думает о ключевой ставке до конца года?"
```

### Весь стек одной командой (корень репозитория)
```bash
cp agent/.env.example agent/.env      # вписать LLM_API_KEY (общий для парсера и агента); без ключа — режим заглушки и записанные ответы
docker compose up -d --build          # PostgreSQL + парсер всех новостей (worker, API :8000) + агент с сайтом на $mol (:8080)
```
Весь фронтенд — один SPA на $mol, `alfa_web/` (экран клиента на `/`, консоль разработчика и дашборд парсера — `#!section=…`), собирается в образе агента
(в монорепозитории MAM, при сборке нужна сеть). Адреса — в шапке `docker-compose.yml`.

**Фоновая обработка новостей под бизнес** включена в compose (`AGENT_PIPELINE_ENABLED=true`): первый цикл через ~20 с после старта агента. Лента сюжетов по компаниям, уведомления,
ход циклов и все настройки (в том числе запрет асинхронной обработки) — в alfa_web: <http://localhost:8080/alfa_web/> (собирается в образе агента; нужна сеть).
Устройство — [`PIPELINE.md`](PIPELINE.md), настройки по умолчанию — блок `pipeline:` в `agent/config.yaml`.


Пересборка аналитики из PDF — [`bank_parser3/README.md`](bank_parser3/README.md); после неё
`news_parser ingest-alfa --replace` и `rag build`.

## Выкладка

Сайт на $mol (экран клиента на `/`, экран клиента на `/`, консоль разработчика `/#!section=pipeline`), news_parser и агент — на сервере
https://agent-alfa.91.188.212.151.ip.giper.dev,
одной командой `deploy/deploy.sh` или автоматически при пуше в `main`. Подробно — [`deploy/README.md`](deploy/README.md).

## Безопасность AI-компонентов

- Тексты статей и документов — недоверенные данные: вставляются в промпты только внутри разделителей, похожие на
  разделители последовательности вырезаются, ответ — только JSON по схеме, у моделей в сервисе данных нет инструментов.
- Каждое утверждение с фактом подтверждается дословной цитатой, найденной кодом в источнике (news_parser body, rag answer).
- Журнал всех LLM-вызовов (`llm_calls` в БД news_parser, `Llm.calls` в rag), дневной бюджет.
- `POST /api/v1/parse`: только публичные http(s)-адреса (запрет localhost/частных сетей, в т.ч. после редиректов),
  robots.txt, rate limit, опциональный `PARSER_API_TOKEN`.
- Секреты только в `.env` (в git не попадают). Клиентские CSV (`data/`) и PDF (`analit/`) в git не коммитятся.

## Данные, которых нет в репозитории

- `data/` — CSV кейса (`df_Uid_data_hack.csv`, `df_Uid_payment_hack.csv`, `df_Fid_Uid_link_hack.csv`).
- `analit/` — PDF аналитики Альфа-Банка (Приложение 2), Google Drive команды.
