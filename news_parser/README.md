# news_parser — сбор и обработка новостей и аналитики Альфа-Банка

Модуль решения для кейса «Альфа Хак — Новостная аналитика для принятия бизнес-решений» (условие — `../Альфа Хак_Новостная аналитика.pdf`, требования к модулю — [`SPEC.md`](SPEC.md)).

## 1. Назначение и место в решении

Парсер периодически собирает свежие статьи с деловых источников и регуляторов, загружает аналитику Центра макроэкономических исследований Альфа-Банка, извлекает текст, отсеивает явно небизнесовое, размечает материалы в терминах клиентских данных (ОКВЭД, банковские продукты, регионы, страны ВЭД, масштаб) и разбирает их на чанки, факты (с дословными цитатами) и числа. Всё сохраняется в PostgreSQL.

Ранжирование под клиента и персонализированная интерпретация — **отдельные модули**: они читают таблицы `articles`, `chunks`, `facts`, `numbers` (поиск по `header_json` и pgvector). Раздел «Новости парсера» в `../alfa_web` ($mol; через прокси агента `/parser/...`) читает [read-only API](docs/api.md).

## 2. Пайплайн

```mermaid
flowchart LR
    subgraph discovery["Discovery (без LLM)"]
        RSS[RSS / Atom] --> SM[Sitemap] --> HH[Эвристика главной] --> FB[Fallback: warning]
    end
    SRC[(config/sources.yaml)] --> discovery
    discovery -->|канонизация URL,<br/>ON CONFLICT DO NOTHING| Q[(articles: discovered)]
    ALFA[Markdown аналитики<br/>Альфа-Банка] -->|ingest-alfa| EX
    Q --> F[fetch<br/>robots, rate limit,<br/>raw_pages] --> EX[extract<br/>trafilatura + JSON-LD/OG<br/>дата, content_hash]
    EX -.->|мусор / мало текста| LF[LLM-фолбэк<br/>fast: Gemma 4 26B A4B<br/>проверка ≥90% совпадения]
    EX --> FL[filter<br/>рубрики + logreg] --> CH[чанки<br/>без LLM]
    CH --> H[header<br/>fast: Gemma 4 26B A4B<br/>таксономия, цитаты]
    H -->|business_relevance ≥ 0.3| B[body<br/>strong: GLM-5.3-Flash<br/>факты, числа, цитаты]
    B --> DB[(PostgreSQL + pgvector)]
    H --> DB
    DB --> API[FastAPI read-only] --> DASH[Дашборд $mol]
```

Статусы статьи (SPEC §12.2):

```
discovered → fetched → extracted → prefiltered → header_done → body_done
                │          │            └→ filtered_out
                │          ├→ duplicate_exact / too_old
                │          └→ failed_extraction
                ├→ duplicate_url
                └→ failed_fetch                  failed_header, failed_body
```

Каждая стадия идемпотентна: берёт статьи в своём входном статусе (свежие первыми), `failed_*` повторяются, пока `attempts < pipeline.max_attempts`. Обработка однопоточная: один цикл, один запрос за раз.

## 3. Стадии

| Стадия | Вход → выход | Что делает | Настройки | Промпт |
|---|---|---|---|---|
| discovery | источник → `discovered` | Цепочка `rss → sitemap → homepage_heuristic → fallback`. Сработавший метод запоминается в `sources.extractor_config` и в следующий раз идёт первым. Conditional GET (ETag / Last-Modified), `304` — не ошибка. | `discovery.*` | — |
| fetch | `discovered` → `fetched` / `duplicate_url` / `failed_fetch` | robots.txt (собственный парсер с `*`, `$`, longest match), rate limit на домен, ретраи на 429/5xx/таймауты, пауза хоста после отказов, лимит размера. Сырой HTML (gzip) → `raw_pages`. Повторная проверка по `<link rel=canonical>`. | `http.*`, `urls.*` | — |
| extract | `fetched` → `extracted` / `too_old` / `duplicate_exact` / `failed_extraction` | JSON-LD / OpenGraph (`extruct`), абзацы `trafilatura`, дата (JSON-LD → OG → trafilatura → лента), `content_hash`. LLM-фолбэк — только при мусорном результате, с проверкой против галлюцинаций. | `extraction.*`, `pipeline.max_article_age_days` | `text_extraction_fallback.md` |
| filter | `extracted` → `prefiltered` / `filtered_out` | Регуляторы, раскрытие и аналитика банка проходят всегда. Стоп-рубрика → отсев, allow-рубрика → проход, иначе классификатор (если обучен). Прошедшие сразу режутся на чанки (без LLM). | `relevance.*`, `config/rubrics.yaml`, `body.chunk_*` | — |
| header | `prefiltered` → `header_done` / `failed_header` | Быстрая LLM размечает по `config/taxonomy.yaml`. Код чистит неизвестные коды, проверяет цитаты фактов, считает эмбеддинг. | `header.*` | `header_extraction.md` |
| body | `header_done` (relevance ≥ порога) → `body_done` / `failed_body` | Качественная LLM: атомарные факты (`fact` / `forecast` / `opinion`) и числа с цитатами, длинные документы — пачками чанков. Цитата ищется в указанном чанке, потом во всём тексте (с исправлением `chunk_idx`), не найдена — отбрасывается. | `body.*` | `body_extraction.md` |

**Аналитика Альфа-Банка** (`source.type = alfa_analytics`, источник `alfa`): Markdown после PDF-парсера (`../alfa_parser/clean/*.md`, каталоги — `alfa_analytics.dirs`) загружается командой `ingest-alfa` (и автоматически при старте `run` / `run-once`). Заголовок и дата берутся из текста или имени файла. Материал сразу получает статус `extracted` и проходит filter (всегда) → header → body. Отсечки по возрасту для аналитики нет. Повторная загрузка идемпотентна (по URL `alfa://analytics/<файл>` и `content_hash`).

## Источники и достоверность

Каждый источник относится к классу достоверности ([`config/source_classes.yaml`](config/source_classes.yaml)):

| Класс | Источники | Достоверность | Сейчас в `sources.yaml` |
|---|---|---|---|
| 1 | Официальные первоисточники | 1.0 | ЦБ, правительство, президент, Минфин, МЭР, ФНС, ФТС, Росстат, publication.pravo.gov.ru, regulation.gov.ru, Мосбиржа, e-disclosure |
| 2 | Крупные информагентства | 0.9 | Интерфакс, ТАСС, РИА Новости, ПРАЙМ, Финмаркет |
| 3 | Федеральные деловые СМИ | 0.85 | РБК, Коммерсантъ, Ведомости, Forbes |
| 4 | Профессиональная аналитика (только факты) | 0.8 | НКР |
| 5 | Отраслевые издания | 0.75 | CNews, Retail.ru, Строительная газета, Банки.ру, Frank Media |
| 6 | Массовые федеральные СМИ | 0.65 | Лента.ру, Российская газета, МК, Газета.Ru |
| 7 | Региональные СМИ | 0.6 | Фонтанка, БИЗНЕС Online |
| 8 | Агрегаторы и перепечатки | 0.5 | — (незнакомые домены из `/parse`) |
| 9 | Без редакционной ответственности | 0.2 | — |
| alfa | Позиция Альфа-Банка | — | аналитика ЦМИ |

- **Порог** `sources.min_trust: 0.6` (`pipeline.yaml`): источники ниже него выключаются при `seed-sources` — не
  опрашиваются и не попадают в выдачу API v1.
- **Без весов:** взятые источники равноправны, в API у статьи — класс источника, а не число.
- **Класс 4:** из рейтинговых агентств и аналитики банков берутся только факты (`kind: fact`), оценки и прогнозы — нет.
- Выключены с причиной в `sources.yaml`: ФАС и Эксперт РА (403 для бота), Минпромторг и URA.RU (запрет в robots.txt),
  АКРА (сертификат НУЦ Минцифры не в trust store).

## 4. Структура

```
news_parser/
├── config/
│   ├── pipeline.yaml     # все пороги и настройки (SPEC §11)
│   ├── sources.yaml      # источники; type, класс достоверности, интервал опроса
│   ├── source_classes.yaml  # классы достоверности 1–9 и alfa
│   ├── taxonomy.yaml     # категории для header (оси = колонки клиентских данных)
│   └── rubrics.yaml      # allow / stop рубрики фильтра
├── prompts/              # Markdown + Jinja2; системная часть, строка <!-- user -->, пользовательская часть
├── datasets/relevance/labeled.jsonl   # размеченные заголовки для классификатора (появляется после label-relevance)
├── models/               # relevance_clf.joblib, relevance_metrics.json (после train-relevance)
├── db/migrations/        # SQL, применяются по порядку; {{EMBEDDING_DIM}} = embeddings.dim
├── docs/                 # data_analysis.md, api.md, architecture.md
├── src/news_parser/      # код (см. SPEC §2)
└── tests/                # pytest без сети и LLM, фикстуры в tests/fixtures
```

## 5. Запуск

### Требования

- Docker + Docker Compose **или** Python 3.12, [`uv`](https://docs.astral.sh/uv/), PostgreSQL 16 с `pgvector`.
- Ключ к LLM API кейса (OpenAI-совместимый).

### `.env`

```bash
cp ../.env.example ../.env   # единый .env в корне репозитория
# вписать LLM_API_KEY; точные id моделей:
uv run python -m news_parser models
```

| Переменная | Назначение |
|---|---|
| `LLM_API_BASE_URL`, `LLM_API_KEY` | OpenAI-совместимый API с моделями из Приложения 3 кейса |
| `LLM_FAST_MODEL` | Gemma 4 26B A4B: фолбэк извлечения, разметка датасета, header |
| `LLM_STRONG_MODEL` | GLM-5.3-Flash: body |
| `LLM_EMBEDDING_MODEL` | только для `embeddings.provider: api` (на API кейса `/embeddings` нет); по умолчанию эмбеддинги локальные — `intfloat/multilingual-e5-base`, см. `config/pipeline.yaml` |
| `POSTGRES_*`, `DATABASE_URL` | БД (в compose хост — `db`, локально — `localhost`) |

### Docker

```bash
docker compose up -d --build
docker compose logs -f worker      # migrate → seed-sources → ingest аналитики → цикл
open http://localhost:8000/docs    # Swagger API
```

### Локально

```bash
uv sync --extra local-embeddings   # с локальной моделью эмбеддингов (torch; в Docker ставится CPU-сборка)
docker compose up -d db            # или свой PostgreSQL с pgvector; DATABASE_URL=...@localhost:5432/news
uv run python -m news_parser migrate
uv run python -m news_parser seed-sources
uv run python -m news_parser run-once           # один проход до пустой очереди
uv run uvicorn news_parser.api:app --port 8000  # API
uv run pytest                                   # тесты, без сети и LLM
```

### CLI

| Команда | Что делает |
|---|---|
| `migrate` | применить миграции |
| `seed-sources` | upsert `config/sources.yaml` в `sources` |
| `run` | главный цикл (загрузка аналитики, затем discovery по расписанию + очередь, каждые `tick_sec`) |
| `run-once` | аналитика + discovery всех источников + очередь до пустоты |
| `discover --source <id>` | только discovery, вывод найденных ссылок |
| `ingest-alfa [файлы.md]` | загрузить аналитику Альфа-Банка |
| `process --article-id <id> [--from-stage <stage>]` | прогнать одну статью |
| `reprocess --stage <stage> [--since YYYY-MM-DD] [--source <id>]` | откатить статьи на вход стадии (например, после смены промпта) |
| `label-relevance [--n 300] [--no-collect]` | набрать и разметить датасет релевантности |
| `train-relevance` | обучить классификатор |
| `score-relevance [--apply]` | прогнать классификатор по уже прошедшим фильтр статьям (`prefilter_score`); `--apply` отсеивает ещё не размеченные LLM (`prefiltered`) ниже порога |
| `embed [--all]` | досчитать эмбеддинги статей (заголовок + summary) и чанков; `--all` — пересчитать после смены модели |
| `models` | id моделей на LLM API |

### Эмбеддинги и классификатор

На LLM API кейса нет `/embeddings`, поэтому эмбеддинги считает локальная модель `intfloat/multilingual-e5-base`
(768, sentence-transformers, CPU; ~50 мс на чанк). Модель выбрана сравнением e5-small / base / large и
`deepvk/USER-bge-m3` на вопросах к аналитике ([`../rag/README.md`](../rag/README.md)). Эмбеддинги нужны для:

- **поиска** `GET /api/v1/news/search` (гибрид full-text + векторы через RRF, [`docs/api_v1.md`](docs/api_v1.md));
- **классификатора релевантности** (`relevance.features: embedding`);
- кластеризации событий в будущем (`events.embedding`).

Классификатор на 600 размеченных Gemma статьях (556 business / 44 not_business), 5-fold CV при recall(business) = 0,95:

| Признаки | Датасет | precision / recall not_business | Отсев |
|---|---|---|---|
| TF-IDF (было) | 300 | 0,33 / 0,39 | 7% |
| TF-IDF | 600 | 0,46 / 0,52 | 8% |
| **e5-base** | 600 | **0,48 / 0,57** | 9% |

Ниже порога оказываются, например, «Памятник драматургу Шварцу», «Ватикан об обследовании папы», «ДТП в Тюменской
области». Классификатор применяется только к рубрикам вне `allow`/`stop` из `config/rubrics.yaml`.

## 6. Сопровождение

**Добавить источник:** запись в `config/sources.yaml` с классом достоверности `class` (`rss: null`, если ленты нет — discovery найдёт сам), затем `seed-sources`. Если цепочка не справилась — в логе `WARNING discovery failed`, ошибка видна в `/api/sources` и на дашборде.

**Переобучить классификатор:**
```bash
uv run python -m news_parser label-relevance --n 600   # дополнить datasets/relevance/labeled.jsonl до 600
# при желании поправить разметку руками
uv run python -m news_parser train-relevance           # models/relevance_clf.joblib + relevance_metrics.json
uv run python -m news_parser score-relevance --apply   # применить к уже прошедшим фильтр
```
Порог `drop_threshold` подбирается на 5-fold CV так, чтобы recall класса business был ≥ `relevance.target_recall` (0.95). Признаки — `relevance.features`: `embedding` (по умолчанию, e5-base + логистическая регрессия) или `tfidf` (без внешних моделей). Метрики после обучения — в `models/relevance_metrics.json` и в `/api/stats` → `quality.classifier_metrics`. Без классификатора фильтр работает только по рубрикам (warning в логе).

**Поменять промпт:** правка в `prompts/*.md`, затем `reprocess --stage header` (или `body`). Статьи вернутся в очередь.

## 7. Таксономия

Оси header совпадают с признаками клиента из `data/df_Uid_data_hack.csv`: `okved_sections` / `okved_codes` ↔ `MAINOKVED_CODE`, `products_affected` ↔ `CL_PRODUCT_*_MARK`, `FACTORING_MARK`, `FTS_FLAG`, `trade_countries` ↔ `FTS_COUNTRY_NAME`, `regions` ↔ `REGION`, `company_size_relevance` ↔ `REVENUE_COMPANY` / численность, `ownership_relevance` ↔ `OKFS_NAME`. Подробно — [`docs/data_analysis.md`](docs/data_analysis.md), категории — [`config/taxonomy.yaml`](config/taxonomy.yaml).

## 8. Безопасность AI-компонентов

- **Prompt injection.** Текст статьи — недоверенные данные. Он вставляется только внутри `<article_text>` / `<chunk id="N">`. В системном промпте сказано, что это данные, а не инструкции. Перед вставкой из текста вырезаются последовательности, похожие на наши разделители и служебные токены чат-шаблонов.
- **Нет инструментов.** На всех стадиях модель вызывается без tools / function calling, ответ — только JSON (`response_format: json_object`), валидация Pydantic; поля вне схемы отбрасываются, неизвестные коды таксономии удаляются.
- **Проверка фактов.** Каждый факт и число подтверждаются дословной цитатой, найденной в тексте (иначе отбрасываются, счётчики промахов — в метриках). Ответ LLM-фолбэка извлечения принимается, только если ≥ 90% абзацев есть на странице.
- **Журнал.** Каждый вызов LLM и эмбеддингов → `llm_calls` (стадия, статья, модель, токены, стоимость, задержка, ошибка). Полные промпты и ответы — в логе на уровне DEBUG.
- **Бюджет.** Перед каждым вызовом сумма за текущие сутки (МСК) сравнивается с `llm.daily_budget_rub` (200 ₽ из общих 500 ₽ команды — остальное для ранжирования и интерпретации). При исчерпании LLM-стадии не запускаются; discovery, извлечение, фильтр и чанки продолжают работать.
- **Секреты** только в `.env` (в git не попадает), в логи не пишутся. API — только чтение; сырой HTML отдаётся с `Content-Security-Policy: sandbox`.
- **Обход сайтов:** robots.txt, интервал между запросами к домену, пауза хоста после отказов (антибот), честный User-Agent.

## 9. Метрики качества

`GET /api/stats` → `quality` (и страница «Обзор» дашборда): доля источников с успешным discovery за 24 ч, медианная задержка `fetched_at − published_at`, доля `failed_extraction` и `llm_fallback`, доля и причины отсева, метрики классификатора, доля дублей, доля подтверждённых цитат для header и body, стоимость и токены на статью до `body_done`. Расход LLM по дням, стадиям и моделям — `GET /api/llm-usage`.

## 10. Ограничения и планы

- Смысловые дубли и кластеризация в события (`events` и `articles.event_id` уже в схеме), выбор первоисточника по `trust`.
- Агент онбординга сайтов, на которых цепочка не сработала (сейчас: `edisclosure` — 403, `minfin` — 503, `rosstat` — сертификат НУЦ Минцифры, `economy`, `regulation` — не резолвятся из сети разработки; из другой сети могут заработать).
- Playwright для JS-сайтов.
- PDF-аналитика сейчас приходит через внешний PDF-парсер (`../alfa_parser`) в Markdown; встроить его как стадию.
- Векторный индекс (HNSW) в pgvector — когда статей станет больше десятков тысяч; сейчас поиск — полный перебор.

### Отличия от SPEC

- В промпт header подставляется компактная выжимка таксономии (`код — описание`, длинные списки одной строкой), а не YAML целиком: меньше токенов на каждую статью.
- Чанки строятся сразу после фильтра (не на стадии body), чтобы работать при исчерпанном бюджете.
- body для длинных материалов вызывается несколькими пачками (`body.max_chunks_per_call`).
- Свой парсер robots.txt: стандартный `urllib.robotparser` читает `Disallow: /?` как запрет всего сайта (так было бы с kommersant.ru).
- Аналитика Альфа-Банка загружается в этой версии (`ingest-alfa`).

## 11. Сценарий проверки для жюри

1. `cp ../.env.example ../.env   # единый .env в корне репозитория`, вписать `LLM_API_KEY` и id моделей (`python -m news_parser models`).
2. `docker compose up -d --build`; дождаться в `docker compose logs -f worker` строки `msg="tick done"`.
3. Открыть `http://localhost:8000/docs` → `GET /api/stats` — число статей по статусам и метрики качества.
4. `GET /api/articles?status=body_done&sort=relevance` — выбрать статью; `GET /api/articles/{id}` — header с тегами, факты с цитатами и позициями (`start` / `end`), числа, чанки.
5. `GET /api/articles?type=alfa_analytics` — аналитика банка в той же разметке.
6. `GET /api/articles/{id}/raw` — сырой HTML первоисточника.
7. `GET /api/llm-usage` — расход и остаток дневного бюджета.
8. Дашборд парсера: раздел «Новости парсера» в `../alfa_web` (см. его README) — по умолчанию показывает настоящие статьи; прокси агента ходит на `http://localhost:8000`.

## Сюжеты (стадия `stories`)
События (`events`) дополняются карточкой сюжета и анализом влияния через модуль `../news_rating` (LLM, один раз на версию состава): `python -m news_parser stories`, API `GET /api/v1/stories`. Склейка статей — с LLM-судьёй (`stories.clustering: llm`), лексическая `events.py` — запасная. Подробности: `../news_rating/docs/integration.md`.
