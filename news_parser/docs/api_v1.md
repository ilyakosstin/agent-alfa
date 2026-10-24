# API v1 news_parser — для других сервисов (агента)

Базовый URL: `http://<host>:8000/api/v1`. JSON, UTF-8, даты ISO 8601 (UTC). Swagger: `/docs`.

**Без персонального ранжирования.** Парсер не знает о клиентах: `/news` по умолчанию отдаёт статьи по
`published_at` (новые первыми), в API нет LLM-вызовов. `business_relevance` — общая оценка из header «значимо ли
для бизнеса вообще» (0..1), по ней можно фильтровать и сортировать, но это не оценка под клиента.
Ранжирование под компанию (`prefilter_news`, `scoring.py` агента) — на стороне потребителя.

Админский API дашборда (`/api/...` без `v1`) — см. [`api.md`](api.md); он может меняться, потребителям лучше
использовать только `/api/v1`.

## Авторизация

Чтение (`GET`) открыто. `POST /parse` тратит бюджет LLM и ходит в интернет: если в окружении задан
`PARSER_API_TOKEN`, нужен заголовок `Authorization: Bearer <token>` (иначе 401). По умолчанию токен не задан.

## `GET /news` — последние новости

| Параметр | По умолчанию | |
|---|---|---|
| `limit` | 20 | 1..200 |
| `offset` | 0 | пагинация |
| `since`, `until` | — | фильтр по `published_at` (`since` включительно, `until` нет) |
| `source` | — | id источников через запятую (`rbc,interfax`) |
| `type` | — | типы источников: `news_agency`, `media`, `regulator`, `company_disclosure`, `alfa_analytics`, `external` |
| `status` | `body_done` | `body_done` (есть факты и числа) и/или `header_done` (только разметка — релевантность ниже порога body) |
| `okved` | — | секция (`F`) или код (`41.20`, совпадение по префиксу в обе стороны); статьи с `okved_sections: [ALL]` тоже попадают |
| `product`, `region`, `macro_factor` | — | коды через запятую, совпадение с любым (`product=LOA,LEA`) |
| `event_type` | — | коды через запятую |
| `min_relevance` | — | порог общей `business_relevance` |
| `sort` | `published_at` | или `business_relevance` (общая, не персональная) |
| `include` | `facts,numbers` | что приложить: `facts`, `numbers`, `text`, `chunks`, `header` |

```bash
curl 'localhost:8000/api/v1/news?limit=20&since=2026-10-21T00:00:00Z'
curl 'localhost:8000/api/v1/news?type=alfa_analytics&include=facts,numbers,chunks'   # аналитика банка для RAG
```

```json
{
  "total": 122, "limit": 20, "offset": 0, "order": "published_at desc",
  "items": [{
    "id": 837,
    "ref": "article:837",
    "event_id": null,
    "url": "https://1prime.ru/...",
    "source": {"id": "prime", "name": "ПРАЙМ", "type": "news_agency", "class": "2", "class_name": "Крупные информагентства"},
    "is_alfa_analytics": false,
    "title": "Банки смогут отдавать данные клиентов на аутсорсинг: что изменится",
    "description": "...",
    "published_at": "2026-10-21T23:02:00Z", "published_at_source": "jsonld", "fetched_at": "...",
    "status": "body_done",
    "summary": "2–3 предложения, только факты",
    "event_type": "regulation",
    "business_relevance": 0.7,
    "tags": {"okved_sections": ["K", "J"], "okved_codes": ["64.19", "62.01"], "regions": ["RU"],
             "products_affected": ["RKO"], "trade_countries": [], "macro_factors": [],
             "company_size_relevance": ["large"], "ownership_relevance": []},
    "direction": "mixed", "horizon": "months",
    "entities": [{"name": "Госдума", "type": "regulator", "inn": null}],
    "claims_vs_opinions": "Подтверждено: ... Прогнозы и мнения: ...",
    "key_facts": [{"text": "...", "quote": "дословная цитата"}],
    "facts": [{"text": "Госдума приняла закон, разрешающий банкам ...", "quote": "дословная цитата из статьи",
               "kind": "fact", "confidence": 0.95, "chunk_idx": 0}],
    "numbers": [{"metric": "ключевая ставка", "value": 14.0, "unit": "%", "date": "2026-09-11", "period": null,
                 "quote": "...", "chunk_idx": 0}]
  }]
}
```

- `kind`: `fact` — подтверждённое событие / данные; `forecast` — прогноз; `opinion` — мнение / оценка.
- Каждая `quote` проверена кодом: она дословно (с точностью до пунктуации и регистра) есть в тексте статьи.
- Коды `tags`, `event_type`, `direction`, `horizon` — из [`config/taxonomy.yaml`](../config/taxonomy.yaml)
  (`GET /api/taxonomy` отдаёт его JSON); оси совпадают с колонками клиентских данных
  ([`data_analysis.md`](data_analysis.md)).

## `GET /news/search?q=...` — поиск

| Параметр | По умолчанию | |
|---|---|---|
| `q` | — | запрос на естественном языке или `websearch`-синтаксис (`"точная фраза"`, `-исключить`, `or`) |
| `mode` | `hybrid` | `fts` — full-text PostgreSQL (русская морфология; заголовок A, summary B, текст C); `semantic` — косинус к эмбеддингу статьи (заголовок + summary) и к лучшему её чанку; `hybrid` — оба списка через RRF |
| `since`, `type`, `limit` (≤ 50), `include` | | как в `/news` |

Full-text сначала ищет все слова запроса; если ничего нет — любое из них. Эмбеддинги — локальная модель
`intfloat/multilingual-e5-base` (без LLM и без бюджета, ~30–80 мс на запрос). Если эмбеддинги выключены
(`embeddings.provider: none`), `hybrid` работает как `fts`; фактический режим — в поле `mode` ответа.

```json
{"query": "проблемы с оплатой поставщикам из Китая", "mode": "hybrid",
 "items": [{"id": 1013, "title": "Россия и Китай договорились содействовать работе банковских учреждений",
            "score": 0.032, "match": {"fts": {"rank": 4, "score": 0.0749}, "semantic": {"rank": 1, "score": 0.826}},
            "...": "как элемент /news"}]}
```

`score` — RRF в `hybrid`, `ts_rank` в `fts`, косинус в `semantic`; `match` — позиция и оценка в каждом списке.
Под инструмент `search_news` агента.

## `GET /news/{id}`

Одна статья; по умолчанию `include=facts,numbers,text,header`.

## `POST /parse` — разобрать статью по URL

```bash
# синхронно: ждать результат до 120 с (обычно 20–40 с)
curl -X POST localhost:8000/api/v1/parse -H 'Content-Type: application/json' \
     -d '{"url": "https://www.rbc.ru/economics/...", "wait_sec": 120}'

# асинхронно: сразу job, потом опрашивать
curl -X POST localhost:8000/api/v1/parse -H 'Content-Type: application/json' -d '{"url": "https://..."}'
curl localhost:8000/api/v1/parse/968
```

```json
{"job_id": 967, "state": "done", "article_status": "body_done", "url": "https://...", "error": null,
 "article": { "...": "как элемент /news, плюс text и header" }}
```

| `state` | Значит |
|---|---|
| `queued` | заявка принята, worker ещё не взял |
| `processing` | идёт скачивание / извлечение / LLM-стадии |
| `done` | готово, `article` заполнен (если body окончательно не удался — `article_status: failed_body`, но header и текст есть) |
| `failed` | не удалось: `error` (`http 404`, `disallowed by robots.txt`, `no text extracted`, ошибка LLM …) |

Как устроено:

- API только **ставит заявку** (строка `articles` с `priority > 0`) и при `wait_sec > 0` ждёт её завершения.
  Обработку делает **worker** — тот же однопоточный процесс, что обрабатывает ленты: каждые
  `pipeline.request_poll_sec` (2 с) он берёт заявки и прогоняет каждую через все стадии сразу, вне очереди.
  Так сохраняются общий дневной бюджет LLM, rate limit на домен и robots.txt. **Без запущенного worker-а заявки
  остаются `queued`.**
- Для заявок не работают фильтр «не про бизнес», отсечка по возрасту и порог релевантности для body:
  если URL прислали — его разбирают полностью.
- Уже обработанный URL (после канонизации: без `utm_*`, якорей и т.п.) отдаётся сразу. Если он был отсеян
  фильтром или «слишком старый» — возвращается в обработку. Дубль по `<link rel=canonical>` или по тексту
  ведёт на исходную статью.
- Источник определяется по домену (`rbc.ru` → `rbc`); незнакомые домены — источник `external` (класс 8, ниже порога):
  статья разбирается и возвращается в ответе `/parse` и `/news/{id}`, но не попадает в `/news` и `/news/search`.
- Безопасность: только `http(s)`, запросы на localhost / частные / link-local адреса запрещены (в том числе
  после редиректов) — `422`; соблюдается robots.txt; при исчерпании дневного бюджета LLM заявка ждёт
  (`processing`) до следующих суток.

## `GET /sources`

Взятые источники: `id`, `name`, `description`, `homepage`, `type`, `class`, `class_name` — для раздела «на чём основан вывод».

## `GET /sources/classes`

Классы достоверности источников (`config/source_classes.yaml`): `class`, `name`, `examples`, `why`, `taken`
(класс не ниже порога `sources.min_trust`), `facts_only`.

- Источники ниже порога (агрегаторы, Telegram, блоги) не опрашиваются, их статьи не попадают в `/news` и `/news/search`.
- Взятые источники равноправны: у статьи отдаётся класс источника, а не вес. Ранжировать по достоверности не нужно.
- Класс 4 (рейтинговые агентства, аналитика банков) — `facts_only`: в `facts` только `kind: fact`, оценки и прогнозы
  отбрасываются. Аналитика Альфа-Банка — отдельный класс `alfa` («позиция банка»).

## `GET /health`

`{"ok": true, "pending_requests": 0, "last_article_update": "...", "now": "..."}`.

## Соответствие инструментам агента (`agent/TOOLS.md`)

| Инструмент | Реальная версия |
|---|---|
| `list_news` | `GET /news?since=…&okved=…&product=…&region=…&macro_factor=…&event_type=…&min_relevance=…&sort=business_relevance` |
| `search_news` | `GET /news/search?q=…&since=…` (гибридный поиск по умолчанию) |
| `get_article(part=header/facts/chunks/full)` | `GET /news/{id}?include=header` / `facts,numbers` / `chunks` / `header,facts,numbers,chunks,text` |
| `fetch_article(url)` | `POST /parse {"url": …, "wait_sec": 60}` → `article` |
| `get_event_cluster` | `event_id` пока всегда `null` (кластеризация — следующий этап парсера) |
| `search_alfa_kb`, `get_alfa_doc` | не этот API, а `../rag` (`alfa_rag.kb.AlfaKB`) |

## Сюжеты: `GET /stories`, `GET /stories/{story_id}`

Сюжет — событие (`events`) с карточкой и анализом влияния, который строит стадия `stories` (модуль `../news_rating`, LLM): заголовок и изложение, факты с цитатами, вектор факторов риска (`impact`: уровень 0–4 и значение 0–1, **без знака**), теги-адресат (`audience`: клаузы «ИЛИ из И»), `special_audience`, `insights`, `certainty`, `horizon`, список статей с ролями. Оценку «сюжет × компания» считает потребитель (агент).

| Параметр `/stories` | По умолчанию | |
|---|---|---|
| `limit`, `offset` | 50, 0 | пагинация (≤ 200) |
| `since` | — | `story_updated_at >= since` |
| `status` | — | `new` · `developing` · `closed` |
| `analyzed` | `true` | только сюжеты с готовым анализом (`analyzed_version = card_version`) |
| `embeddings` | `true` | вложить векторы (нужны для канала SPECIAL); `false` — компактный ответ для списков |

`GET /stories/{story_id}` (`ev_<id>`) — `{story, event_id, articles: [{id, ref, title, url, published_at, source_*}]}`. В `GET /news` у статьи есть `story_id`.
Запуск стадии: `python -m news_parser stories [--limit N] [--force]` или в цикле `run` (настройки — блок `stories:` в `config/pipeline.yaml`).
