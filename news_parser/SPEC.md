# SPEC: модуль сбора и обработки новостей (news_parser)

Документ — прямые указания к разработке. Контекст: хакатон «Альфа Хак — Новостная аналитика для принятия бизнес-решений» (условие — `../Альфа Хак_Новостная аналитика.pdf`).

Модуль периодически собирает свежие статьи с заданных источников, извлекает текст, отсеивает явно небизнесовые новости, размечает статьи в терминах клиентских данных (ОКВЭД, продукты, регионы…), разбирает их на чанки, факты и числа и сохраняет в PostgreSQL. Ранжирование под клиента и интерпретация — **вне рамок** этого модуля, они читают данные из БД.

---

## 0. Принципы (обязательны)

1. **Сначала дешёвые шаги, LLM в последнюю очередь.** Всё до разметки header-а делается без LLM. LLM получает только статьи, прошедшие фильтр. Дневной лимит токенов эквивалентен 500 ₽ — это главное ограничение.
2. **Обычный пайплайн, не агент.** Агентный онбординг новых сайтов — позже (см. §19).
3. **Однопоточно.** Никаких потоков, процессов, asyncio-параллелизма в обработке. Один цикл, один запрос за раз.
4. **Всё, что не код, — в файлах:** источники, таксономия, рубрики, промпты, конфиг пайплайна, размеченные датасеты. Код их только читает.
5. **Детерминизм и трассируемость:** сырой HTML сохраняется, каждый факт подтверждается дословной цитатой, каждый вызов LLM журналируется.
6. **Текст статьи — недоверенные данные** (prompt injection), см. §9.

---

## 1. Стек

| Что               | Чем                                                                            |
| ----------------- | ------------------------------------------------------------------------------ |
| Язык              | Python 3.12, зависимости и lock-файл через `uv` (`pyproject.toml` + `uv.lock`) |
| HTTP              | `httpx` (синхронный клиент), `tenacity` для ретраев                            |
| RSS / sitemap     | `feedparser`, `lxml`                                                           |
| Извлечение текста | `trafilatura` (основной), `extruct` (JSON-LD, OpenGraph), `lxml`               |
| LLM               | `openai` SDK (OpenAI-совместимый API)                                          |
| Валидация         | `pydantic` v2                                                                  |
| Эмбеддинги        | см. §8.4                                                                       |
| Классификатор     | `scikit-learn` (LogisticRegression), `joblib`                                  |
| БД                | PostgreSQL 16 + `pgvector`, драйвер `psycopg` 3                                |
| API для дашборда  | `FastAPI` + `uvicorn` (только чтение)                                          |
| Дашборд           | React + TypeScript + Vite, графики `recharts`, раздача через `nginx`           |
| Конфиг            | YAML (`pyyaml`) + `.env` (`pydantic-settings`)                                 |
| Тесты             | `pytest`                                                                       |
| Запуск            | `docker compose`                                                               |

---

## 2. Структура репозитория

```
news_parser/
├── SPEC.md                      # этот файл
├── README.md                    # подробное описание пайплайна (см. §18)
├── THIRD_PARTY_NOTICES.md       # библиотеки, модели, источники данных
├── pyproject.toml, uv.lock
├── .env.example
├── docker-compose.yml
├── Dockerfile                   # worker и api (один образ, разные команды)
├── config/
│   ├── pipeline.yaml            # настройки пайплайна (§11)
│   ├── sources.yaml             # список источников (§3)
│   ├── taxonomy.yaml            # категории для классификации (готово, см. файл)
│   └── rubrics.yaml             # разрешённые и стоп-рубрики (§7.1)
├── prompts/                     # все промпты, Markdown + Jinja2-плейсхолдеры
│   ├── text_extraction_fallback.md
│   ├── relevance_labeling.md
│   ├── header_extraction.md
│   └── body_extraction.md
├── docs/
│   ├── data_analysis.md         # анализ ./data (готово)
│   └── architecture.md          # схема пайплайна (mermaid)
├── datasets/
│   └── relevance/labeled.jsonl  # размеченные заголовки для классификатора
├── models/
│   ├── relevance_clf.joblib
│   └── relevance_metrics.json
├── db/migrations/               # 001_init.sql, 002_..., применяются по порядку
├── src/news_parser/
│   ├── __main__.py              # CLI (§10)
│   ├── settings.py              # .env + pipeline.yaml → объект настроек
│   ├── logging_setup.py
│   ├── db.py                    # подключение, репозитории
│   ├── http.py                  # fetcher: robots, rate limit, ретраи, conditional GET
│   ├── urls.py                  # канонизация URL
│   ├── discovery/               # chain of responsibility (§4)
│   │   ├── base.py, rss.py, sitemap.py, homepage_heuristic.py, fallback.py
│   ├── extraction.py            # текст + метаданные + дата (§6)
│   ├── relevance/               # фильтр (§7): rubrics.py, classifier.py, train.py
│   ├── llm/                     # client.py, prompts.py (загрузка шаблонов), budget.py
│   ├── header.py                # §8
│   ├── body.py                  # §9: chunker, facts, numbers
│   ├── embeddings.py
│   ├── pipeline.py              # оркестрация стадий и главный цикл
│   └── api/                     # FastAPI для дашборда
├── dashboard/                   # React-приложение (§14)
└── tests/
    ├── fixtures/                # сохранённые HTML/RSS/sitemap для тестов
    └── test_*.py
```

Клиентские CSV лежат в `../data` (в корне репозитория) и монтируются в контейнер только для чтения как `/app/data`. **Не коммитить их** (они уже в `.gitignore`).

> ⚠️ Корневой `.gitignore` содержит `.*` — он скроет `.env.example`. Добавить исключение `!.env.example` (а `.env` оставить игнорируемым).

---

## 3. Источники — `config/sources.yaml`

Формат записи:

```yaml
- id: interfax
  name: Интерфакс
  description: Крупнейшее деловое информагентство; оперативные новости компаний, рынков и регуляторов.
  homepage: https://www.interfax.ru/business/
  rss: https://www.interfax.ru/rss.asp # null → ищется автоматически (§4.1)
  type: news_agency # news_agency | media | regulator | company_disclosure | alfa_analytics
  class: 2 # класс достоверности (config/source_classes.yaml); ниже sources.min_trust — не опрашивается
  lang: ru
  poll_interval_min: 15
  enabled: true
  extractor_config: {} # заполняется пайплайном: какой обработчик discovery сработал, найденный rss/sitemap, шаблоны URL
```

Стандартный список (URL лент проверить при реализации: если лента не отвечает, поставить `rss: null` — discovery найдёт сам или пропустит источник с warning):

| id            | Название                                                   | type               | trust | homepage                                  | rss                                               | Описание                                                                                                                          |
| ------------- | ---------------------------------------------------------- | ------------------ | ----- | ----------------------------------------- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `interfax`    | Интерфакс                                                  | news_agency        | 0.9   | https://www.interfax.ru/business/         | https://www.interfax.ru/rss.asp                   | Деловое информагентство; оперативные новости компаний, рынков, регуляторов.                                                       |
| `tass`        | ТАСС                                                       | news_agency        | 0.85  | https://tass.ru/ekonomika                 | https://tass.ru/rss/v2.xml                        | Государственное информагентство; официальные заявления, решения властей. Лента общая — много небизнесового, полагаемся на фильтр. |
| `prime`       | ПРАЙМ                                                      | news_agency        | 0.85  | https://1prime.ru/                        | https://1prime.ru/export/rss2/index.xml           | Экономическое агентство (группа РИА): рынки, валюта, сырьё, макро.                                                                |
| `rbc`         | РБК                                                        | media              | 0.8   | https://www.rbc.ru/economics/             | https://rssexport.rbc.ru/rbcnews/news/30/full.rss | Деловое медиа: экономика, бизнес, финансы, аналитические материалы.                                                               |
| `kommersant`  | Коммерсантъ                                                | media              | 0.8   | https://www.kommersant.ru/finance         | https://www.kommersant.ru/RSS/news.xml            | Деловая газета: отраслевые расследования, инсайды о компаниях и регуляторике.                                                     |
| `vedomosti`   | Ведомости                                                  | media              | 0.8   | https://www.vedomosti.ru/business         | https://www.vedomosti.ru/rss/news                 | Деловая газета: компании, финансы, недвижимость, технологии.                                                                      |
| `cbr`         | Банк России                                                | regulator          | 1.0   | https://www.cbr.ru/press/event/           | null                                              | Первоисточник по ключевой ставке, денежно-кредитной политике, банковскому регулированию, валютному контролю.                      |
| `minfin`      | Минфин России                                              | regulator          | 1.0   | https://minfin.gov.ru/ru/press-center/    | null                                              | Бюджет, налоговая политика, госдолг, размещения ОФЗ.                                                                              |
| `economy`     | Минэкономразвития                                          | regulator          | 1.0   | https://www.economy.gov.ru/material/news/ | null                                              | Макропрогнозы, господдержка бизнеса, внешнеэкономическая политика.                                                                |
| `rosstat`     | Росстат                                                    | regulator          | 1.0   | https://rosstat.gov.ru/                   | null                                              | Официальная статистика: инфляция, ВВП, промпроизводство, рынок труда.                                                             |
| `edisclosure` | Центр раскрытия корпоративной информации (e-disclosure.ru) | company_disclosure | 0.95  | https://www.e-disclosure.ru/              | null                                              | Существенные факты эмитентов: сделки, дивиденды, смена руководства, отчётность.                                                   |
| `moex`        | Московская биржа                                           | regulator          | 0.95  | https://www.moex.com/ru/news/             | null                                              | Новости биржи: размещения, листинг, торговые режимы, индексы.                                                                     |
| `regulation`  | regulation.gov.ru                                          | regulator          | 0.95  | https://regulation.gov.ru/                | null                                              | Проекты нормативных актов до принятия — ранний сигнал о регуляторных изменениях.                                                  |

> Сайты `edisclosure`, `moex`, `regulation` во многом рендерятся через JS или имеют защиту от ботов. Если ни один обработчик не сработал — это ожидаемо: warning в лог, источник пропускается (§4.4). Playwright в этой версии **не используем**.

Тип `alfa_analytics` зарезервирован под аналитику Альфа-Банка (PDF → текст) — её загрузка вне рамок этой версии (§19), но схема БД и классификация должны её поддерживать.

---

## 4. Discovery: поиск ссылок на свежие статьи (chain of responsibility)

### 4.0. Контракт

```python
class DiscoveryHandler(ABC):
    next: DiscoveryHandler | None
    def handle(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult:
        result = self.try_discover(source, ctx)
        if result is not None and result.links:
            return result
        return self.next.handle(source, ctx) if self.next else DiscoveryResult.empty()

@dataclass
class DiscoveredLink:
    url: str                 # канонизированный (§5)
    title: str | None
    published_at: datetime | None   # из ленты/sitemap — предварительная, уточняется в §6
    rubric: str | None       # категория из RSS / сегмент пути

@dataclass
class DiscoveryResult:
    method: Literal["rss", "sitemap", "homepage_heuristic", "none"]
    links: list[DiscoveredLink]
```

Цепочка: `RssHandler → SitemapHandler → HomepageHeuristicHandler → FallbackHandler`.
Порядок и включение обработчиков — в `pipeline.yaml` (`discovery.chain`). Сработавший метод и найденные URL лент запоминаются в `sources.extractor_config`, и в следующий раз цепочка **начинается с него** (остальные — если он вернул 0 ссылок).

### 4.1. RssHandler

1. Если `source.rss` задан — использовать его.
2. Иначе автопоиск: скачать `homepage`, найти `<link rel="alternate" type="application/rss+xml|application/atom+xml">`; если нет — по очереди проверить пути из `discovery.rss_candidate_paths` (`/rss`, `/rss.xml`, `/feed`, `/rss/news`, `/export/rss2/index.xml`).
3. Разбор через `feedparser`. Из записи брать `link`, `title`, `published`/`updated`, `category` (→ `rubric`).
4. Лента невалидна или пуста → `None`.

### 4.2. SitemapHandler

1. Скачать `robots.txt`, взять строки `Sitemap:`; плюс кандидаты `/sitemap-news.xml`, `/sitemap_news.xml`, `/news-sitemap.xml`, `/sitemap.xml`.
2. Если это sitemap index — выбрать вложенные карты с `news` в имени или самые свежие по `<lastmod>` (не более `discovery.sitemap_max_children`).
3. Брать `<url><loc>`, `news:publication_date` (или `<lastmod>`), `news:title`.
4. Оставить только ссылки моложе `max_article_age_days`.

### 4.3. HomepageHeuristicHandler (без LLM)

1. Скачать `homepage`, собрать все `<a href>`, сделать абсолютными, оставить ссылки того же домена (включая поддомены `www.`), канонизировать.
2. **Отбросить ссылки внутри `<nav>`, `<header>`, `<footer>`, `<aside>`** и элементов с классами/id, содержащими `menu|nav|footer|header|breadcrumb|tags|social` — это навигация.
3. Превратить путь в шаблон по сегментам:
   - `\d{4}` в разумном диапазоне лет, `\d{2}`, `\d{8}`, `\d{4}-\d{2}-\d{2}` → `{date}`;
   - чисто числовой сегмент длиной ≥ 4 → `{id}`;
   - сегмент с ≥ 3 дефисами/подчёркиваниями или длиной ≥ 25 → `{slug}`;
   - остальное как есть.
     Пример: `/news/2026/10/21/cb-sohranil-stavku-14` → `/news/{date}/{date}/{date}/{slug}`.
4. Сгруппировать ссылки по шаблону. Оценка группы:
   `score = count × (1 + has_date + has_slug_or_id)`; минимум `discovery.heuristic_min_group_size` (по умолчанию 5) ссылок; шаблон без `{date}`, `{id}`, `{slug}` не берём.
5. Вернуть ссылки из групп со `score ≥ discovery.heuristic_min_score`, текст ссылки — как `title`, `published_at = None`.
6. Найденные шаблоны сохранить в `extractor_config.url_templates` (пригодятся для отладки и будущего агента).

### 4.4. FallbackHandler

Пишет `WARNING discovery failed source=<id> tried=[rss,sitemap,homepage_heuristic]`, обновляет `sources.last_error`, возвращает пустой результат. Источник пропускается до следующего опроса.

### 4.5. Правила обхода (модуль `http.py`, используется везде)

- **robots.txt:** `urllib.robotparser`, кэш на домен (TTL из конфига). Запрещённые URL не скачиваются — лог `INFO skipped by robots`.
- **Rate limit на домен:** не чаще одного запроса в `http.min_interval_per_domain_sec` (по умолчанию 2 с). Однопоточно, поэтому просто `sleep` до нужного момента.
- **Ретраи:** `tenacity`, экспоненциальный backoff, `http.max_retries` (3) — только на таймауты, ошибки соединения, `429`, `5xx`. На `429` учитывать `Retry-After`.
- **Conditional GET** для RSS, sitemap и homepage: хранить `ETag` / `Last-Modified` в `sources.http_cache` и слать `If-None-Match` / `If-Modified-Since`. `304` → нет новых ссылок, это не ошибка.
- `User-Agent` из конфига, таймауты подключения и чтения из конфига, лимит размера ответа (`http.max_response_mb`).
- Кодировку определять по заголовку → `<meta charset>` → `charset-normalizer`.

### 4.6. Расписание

Один бесконечный цикл (`pipeline.py`), без APScheduler:

```
loop:
    for source in enabled_sources where now - last_polled_at >= poll_interval_min:
        discover(source) → новые ссылки → INSERT articles(status='discovered') ON CONFLICT (url_canonical) DO NOTHING
    process_queue(limit=pipeline.batch_size)   # статьи по стадиям, последовательно
    sleep(pipeline.tick_sec)
```

---

## 5. Стадия 1 — канонизация URL и проверка «уже обработано»

`urls.canonicalize(url)`:

1. Привести схему и хост к нижнему регистру, убрать `www.` только для сравнения доменов (в сохранённом URL оставить).
2. Удалить фрагмент `#...`.
3. Удалить параметры из `urls.strip_params` (по умолчанию `utm_*`, `fbclid`, `gclid`, `yclid`, `from`, `ref`, `rss`), отсортировать оставшиеся.
4. Убрать завершающий `/` (кроме корня).
5. После скачивания: если на странице есть `<link rel="canonical">` того же домена — пересчитать `url_canonical` по нему и **повторно проверить** в БД. Если такая статья уже есть — пометить текущую запись `status='duplicate_url'`, `duplicate_of=<id>`.

Проверка до скачивания: `SELECT 1 FROM articles WHERE url_canonical = $1` (уникальный индекс).

Вторая проверка после извлечения текста (§6): `content_hash = sha256(normalize(text))`, где `normalize` — нижний регистр, удалить пунктуацию, схлопнуть пробелы. Совпадение → `status='duplicate_exact'`, `duplicate_of=<id>`, дальше не обрабатывать. Ловит AMP-версии, зеркала, перепечатки один в один.

> Это единственная дедупликация в этой версии. Поиск смысловых дублей и кластеризация в события — позже (§19).

---

## 6. Стадия 2 — скачивание и извлечение текста (без LLM)

1. Скачать страницу (§4.5). Сырой ответ записать в `raw_pages` (gzip HTML + код ответа + заголовки), `articles.raw_page_id` ссылается на него.
2. Метаданные через `extruct` (JSON-LD, OpenGraph, microdata):
   - JSON-LD типа `NewsArticle` / `Article` / `ReportageNewsArticle`: `headline`, `description`, `datePublished`, `dateModified`, `author`, `articleSection`, `keywords`;
   - OpenGraph: `og:title`, `og:description`, `article:published_time`, `article:section`.
3. Текст через `trafilatura.extract(..., output_format="xml", include_comments=False, include_tables=True)` → из XML получить **список абзацев** (`<p>`, `<head>`, `<list>`, `<table>` как текст). Полный текст = абзацы через `\n\n`.
4. **Дата публикации**, приоритет: JSON-LD `datePublished` → `article:published_time` → дата trafilatura → дата из RSS/sitemap. В `articles.published_at_source` записать, откуда взята. Привести к UTC.
5. **Отсечка по возрасту:** `published_at` старше `max_article_age_days` → `status='too_old'`. Если даты нет вообще — не отсекать, `published_at_source='unknown'`, `published_at = fetched_at`, warning в лог.
6. **Запасной вариант на LLM** (быстрая модель, `prompts/text_extraction_fallback.md`) — только если `len(text) < extraction.min_text_chars` (по умолчанию 500) или доля абзацев короче 40 символов > 0.6 (мусор).
   - На вход: HTML без `<script>`, `<style>`, `<nav>`, `<footer>`, `<svg>`, атрибутов, обрезанный до `extraction.llm_fallback_max_chars`.
   - На выход: JSON `{"title": ..., "paragraphs": [...]}`.
   - **Проверка против галлюцинаций:** ≥ 90% абзацев (после `normalize`) должны встречаться в тексте страницы. Иначе отклонить результат, `status='failed_extraction'`.
   - В `articles.extraction_method` писать `trafilatura` или `llm_fallback`.
7. Вычислить `content_hash`, проверить дубль (§5).
8. Статус → `extracted`.

---

## 7. Стадия 3 — грубый фильтр «не про бизнес» (без LLM на каждую статью)

Цель — выкинуть **только явный мусор**. Отдаём приоритет полноте: пограничные статьи проходят дальше, окончательное решение о релевантности — на этапе ранжирования под конкретного клиента. Статья о погоде кажется нерелевантной, пока клиент — агрохолдинг или энергетическая компания.

### 7.1. Рубрики — `config/rubrics.yaml`

```yaml
allow: # рубрика явно деловая → пропустить без классификатора
  - economics, economy, business, finance, markets, companies, realty, tech, экономика, бизнес, финансы, рынки
stop: # явно не деловая → отсечь
  - sport, sports, спорт, culture, культура, showbiz, шоу-бизнес, celebrity, lifestyle, стиль, auto-test, horoscope, гороскоп, incidents, происшествия, кино, music
```

Рубрика берётся из `articleSection`, `article:section`, категории RSS и первого сегмента пути URL. Сравнение без учёта регистра.
Источники с `type: regulator | company_disclosure` фильтр **не проходят** — всегда деловые.

### 7.2. Классификатор (logreg на эмбеддингах)

**Подготовка датасета** — команда `label-relevance` (§10):

1. Прогнать discovery + извлечение по всем источникам (без LLM-стадий) и набрать ≥ 300 статей, стараясь брать разные рубрики и источники (≤ 25% от одного источника).
2. Каждую разметить быстрой LLM по промпту `prompts/relevance_labeling.md`: вход — заголовок + первые 500 символов, выход — `{"label": "business" | "not_business", "reason": "..."}`. Определение «business» в промпте: новость может повлиять на деятельность, расходы, доходы, спрос, регулирование или финансирование хоть какого-то бизнеса.
3. Сохранить в `datasets/relevance/labeled.jsonl` (`url`, `source_id`, `title`, `lead`, `label`, `reason`, `labeled_by`). Датасет коммитится. Его можно править руками.

**Обучение** — команда `train-relevance`:

1. Признаки: эмбеддинг `title + "\n" + lead` (§8.4), L2-нормализованный.
2. `LogisticRegression(class_weight="balanced", max_iter=1000)`, стратифицированная 5-fold кросс-валидация.
3. Подобрать порог `drop_threshold` по вероятности `p(business)` так, чтобы **recall класса business ≥ 0.95** на CV.
4. Сохранить `models/relevance_clf.joblib` (модель + порог + имя embedding-модели) и `models/relevance_metrics.json` (precision/recall/F1 по классам, выбранный порог, размер датасета, дата). Метрики вывести в лог и в README.

### 7.3. Правило фильтра

```
if source.type in (regulator, company_disclosure): pass
elif rubric in stop:                      status='filtered_out', filter_reason='stop_rubric:<r>'
elif rubric in allow:                     pass
elif classifier exists:
    p = clf.predict_proba(...)
    articles.prefilter_score = p
    if p < drop_threshold:                status='filtered_out', filter_reason='classifier:<p>'
    else: pass
else: pass (warning "relevance classifier not found, rubric-only mode")
```

Прошедшие → `status='prefiltered'`. Отфильтрованные остаются в БД (видны на дашборде) — по ним оценивается качество фильтра.

---

## 8. Стадия 4 — header статьи (быстрая LLM)

### 8.1. Что делает

Заголовок и description берутся из метаданных (§6), если они есть, — их **не генерируем**. LLM заполняет поля для сопоставления с клиентами в системе координат `data/df_Uid_data_hack.csv` (оси описаны в [`docs/data_analysis.md`](docs/data_analysis.md), категории — в [`config/taxonomy.yaml`](config/taxonomy.yaml)).

Промпт `prompts/header_extraction.md` содержит: роль и задачу, **полный текст `taxonomy.yaml`** (подставляется при рендере), правила (только коды из таксономии, пустой список вместо выдумывания, факты только из текста, цитаты дословно), JSON Schema ответа и саму статью в разделителях (§9.4).

Вход: `title`, `description` из метаданных, `source.name`, `published_at`, первые `header.max_input_chars` символов текста (по умолчанию 6000).

### 8.2. Формат (Pydantic-модель `ArticleHeader`, хранится в `articles.header_json`)

```json
{
  "title": "...",
  "summary": "2–3 предложения, только факты",
  "event_type": "monetary_policy",
  "entities": [{ "name": "Банк России", "type": "regulator", "inn": null }],
  "okved_sections": ["F", "L"],
  "okved_codes": ["41.20"],
  "regions": ["RU"],
  "products_affected": ["LOA", "LEA"],
  "trade_countries": [],
  "macro_factors": ["key_rate"],
  "company_size_relevance": ["medium", "large"],
  "ownership_relevance": [],
  "direction": "risk",
  "horizon": "months",
  "facts": [
    { "text": "ЦБ сохранил ставку 14%", "quote": "...дословная цитата из текста..." }
  ],
  "claims_vs_opinions": "Подтверждено: ... Прогнозы и мнения: ...",
  "business_relevance": 0.8
}
```

Допустимые значения всех перечислимых полей — из `taxonomy.yaml`. `facts` — не более `header.max_facts` (3) ключевых фактов. Полный список фактов строится на стадии body (§9).

> Поля `okved_codes`, `trade_countries`, `ownership_relevance`, `FOREIGN_TRADE` в `products_affected`, `ALL` в `okved_sections` добавлены по результатам анализа данных: у 10% клиентов есть ВЭД (`FTS_FLAG`, `FTS_COUNTRY_NAME`), у ~3% иностранный капитал (`OKFS_NAME`).

### 8.3. Пост-обработка (код, не LLM)

1. **Валидация** Pydantic. Ошибка → один повтор с текстом ошибки, добавленным в промпт. Снова ошибка → `status='failed_header'`.
2. **Фильтр перечислений:** неизвестные коды удалить, залогировать `WARNING unknown taxonomy code field=... value=...`.
3. `title` перезаписать значением из метаданных, если оно есть.
4. **Проверка цитат:** `normalize(quote)` должна входить в `normalize(text)`. Не входит → факт удалить, увеличить счётчик `header_quote_misses` (метрика на дашборде).
5. Посчитать эмбеддинг `title + summary` → `articles.embedding` (задел для будущей дедупликации).
6. Статус → `header_done`.

### 8.4. Эмбеддинги

Нужны для классификатора (§7.2), чанков (§9) и `articles.embedding`.

- `embeddings.provider: api` — `POST {LLM_API_BASE_URL}/embeddings`, если эндпоинт его поддерживает (проверить при реализации).
- `embeddings.provider: local` — `sentence-transformers`, модель из конфига (по умолчанию `intfloat/multilingual-e5-small`, 384 измерения, CPU), кэш модели в docker volume.
- Размерность — из конфига; колонки `vector(N)` создаются миграцией с этим N.

> ⚠️ В списке разрешённых моделей кейса только LLM. Использование локальной embedding-модели **согласовать с организаторами** и внести в `THIRD_PARTY_NOTICES.md`.

---

## 9. Стадия 5 — body статьи (качественная LLM)

Выполняется для статей с `header.business_relevance ≥ body.min_business_relevance` (по умолчанию 0.3, настраивается; 0 — для всех). Остальные получают `status='header_done'` и только чанки без LLM.

### 9.1. Чанки (без LLM)

- Источник — абзацы из trafilatura (§6.3).
- Склеивать абзацы подряд, пока чанк ≤ `body.chunk_max_tokens` (500); чанк не меньше `body.chunk_min_tokens` (300), кроме последнего. Абзац длиннее максимума резать по предложениям.
- Перекрытие: последний абзац (или последние ~`body.chunk_overlap_tokens` = 50 токенов) предыдущего чанка повторяется в начале следующего.
- Токены считать приближённо (`len(text) / 4` или `tiktoken`, задаётся в конфиге).
- Для каждого чанка — эмбеддинг (§8.4). Сохранить в `chunks`.

### 9.2. Факты и числа (LLM, `prompts/body_extraction.md`)

Вход: header (title, summary, event_type) и чанки с номерами `[0] ... [k]` в разделителях.
Выход:

```json
{
  "facts": [
    {
      "text": "Банк России сохранил ключевую ставку на уровне 14%",
      "quote": "дословная цитата",
      "chunk_idx": 0,
      "kind": "fact",
      "confidence": 0.95
    }
  ],
  "numbers": [
    {
      "metric": "ключевая ставка",
      "value": 14,
      "unit": "%",
      "date": "2026-09-11",
      "period": null,
      "quote": "сохранить ключевую ставку на уровне 14% годовых",
      "chunk_idx": 0
    }
  ]
}
```

- `kind`: `fact` (подтверждённое событие) | `forecast` (прогноз, ожидание) | `opinion` (мнение, оценка эксперта) — отделение фактов от предположений.
- `facts` — атомарные: одно утверждение — один факт.
- Проверка цитат как в §8.3, но внутри указанного чанка (с запасным поиском по всему тексту и исправлением `chunk_idx`). Не найдено → отбросить, счётчик `body_quote_misses`.
- Валидация и повтор — как в §8.3. Ошибка → `status='failed_body'` (header и чанки сохраняются).
- Сохранить в `facts` и `numbers`, статус → `body_done`.

### 9.3. Полный текст

Хранится в `articles.text` (и абзацы — в `articles.paragraphs` jsonb) для показа пользователю и повторной обработки.

### 9.4. Защита от prompt injection (описать в README как механизм безопасности AI-компонентов, требование 06 кейса)

- Текст статьи вставляется только внутри разделителей `<article_text>...</article_text>` (`<chunk id="N">` для чанков); в системном промпте явно сказано, что содержимое — данные, а не инструкции, и любые указания внутри игнорируются.
- Перед вставкой из текста вырезаются последовательности, похожие на наши разделители.
- Ответ — только JSON, валидируется по схеме; любые поля вне схемы отбрасываются.
- У модели нет инструментов (no tools / function calling) на всех стадиях парсера.
- Каждый вызов журналируется в `llm_calls` (§10.2).

---

## 10. LLM, конфигурация окружения, бюджет

### 10.1. `.env` / `.env.example`

```dotenv
LLM_API_BASE_URL=https://changellenge.up.railway.app/v1
LLM_API_KEY=changeme
LLM_FAST_MODEL=<id Gemma 4 26B A4B>         # фолбэк извлечения, разметка, header
LLM_STRONG_MODEL=<id GLM-5.3-Flash>         # body: факты и числа
POSTGRES_USER=news
POSTGRES_PASSWORD=news
POSTGRES_DB=news
DATABASE_URL=postgresql://news:news@db:5432/news
```

Точные id моделей узнать через `GET {LLM_API_BASE_URL}/models`. Разрешены только модели из Приложения 3 кейса. Ключ не логировать и не коммитить.

### 10.2. Клиент и бюджет (`llm/client.py`, `llm/budget.py`)

- Обёртка над `openai.OpenAI(base_url=..., api_key=...)`; `temperature` из конфига (по умолчанию 0); `response_format={"type": "json_object"}` (или `json_schema`, если сервер поддерживает — проверить).
- Таймаут и ретраи на `429/5xx/timeout`.
- Каждый вызов → строка в `llm_calls`: стадия, `article_id`, модель, `prompt_name`, токены in/out (из `usage`), оценка стоимости по ценам из `pipeline.yaml` (`llm.prices_rub_per_1k`), задержка, успех/ошибка.
- **Предохранитель:** перед вызовом сумма стоимости за текущие сутки (по МСК) сравнивается с `llm.daily_budget_rub` (по умолчанию 450 — запас до 500). При превышении LLM-стадии не выполняются: статьи остаются в `prefiltered` / `header_done` до следующих суток, в лог — `WARNING llm budget exhausted`. Discovery, извлечение, фильтр и чанки продолжают работать.

### 10.3. CLI (`python -m news_parser <command>`)

| Команда                                            | Что делает                                                                    |
| -------------------------------------------------- | ----------------------------------------------------------------------------- |
| `migrate`                                          | применить SQL-миграции из `db/migrations`                                     |
| `seed-sources`                                     | загрузить/обновить `config/sources.yaml` в таблицу `sources` (upsert по `id`) |
| `run`                                              | главный цикл (§4.6)                                                           |
| `run-once`                                         | один проход: discovery всех источников + обработка очереди до пустоты         |
| `discover --source <id>`                           | только discovery для источника, вывод найденных ссылок                        |
| `process --article-id <id> [--from-stage <stage>]` | прогнать одну статью                                                          |
| `reprocess --stage <stage> [--since <date>]`       | перезапустить стадию для статей (например, после смены промпта)               |
| `label-relevance [--n 300]`                        | собрать и разметить датасет (§7.2)                                            |
| `train-relevance`                                  | обучить классификатор (§7.2)                                                  |

Контейнер `worker` при старте выполняет `migrate` → `seed-sources` → `run`.

---

## 11. Конфиг пайплайна — `config/pipeline.yaml`

Все числа из этого документа берутся отсюда. Пример:

```yaml
pipeline:
  tick_sec: 60
  batch_size: 20 # статей за один проход очереди
  max_article_age_days: 3
  stages: [fetch, extract, filter, header, body] # можно отключать стадии

discovery:
  chain: [rss, sitemap, homepage_heuristic, fallback]
  rss_candidate_paths: [/rss, /rss.xml, /feed, /rss/news, /export/rss2/index.xml]
  sitemap_max_children: 3
  heuristic_min_group_size: 5
  heuristic_min_score: 10
  max_links_per_source: 100

http:
  user_agent: "AlfaHackNewsBot/0.1 (+https://github.com/ilyakosstin/agent-alfa)"
  connect_timeout_sec: 10
  read_timeout_sec: 20
  max_retries: 3
  min_interval_per_domain_sec: 2
  robots_cache_ttl_min: 360
  max_response_mb: 10

urls:
  strip_params: ["utm_*", fbclid, gclid, yclid, from, ref, rss]

extraction:
  min_text_chars: 500
  llm_fallback: true
  llm_fallback_max_chars: 30000
  llm_fallback_min_overlap: 0.9

relevance:
  rubrics_file: config/rubrics.yaml
  classifier_path: models/relevance_clf.joblib
  label_sample_size: 300
  target_recall: 0.95

header:
  model: fast
  max_input_chars: 6000
  max_facts: 3
  taxonomy_file: config/taxonomy.yaml

body:
  model: strong
  min_business_relevance: 0.3
  chunk_min_tokens: 300
  chunk_max_tokens: 500
  chunk_overlap_tokens: 50
  token_counter: chars_div_4 # chars_div_4 | tiktoken

embeddings:
  provider: local # local | api
  model: intfloat/multilingual-e5-small
  dim: 384

llm:
  temperature: 0
  request_timeout_sec: 120
  max_retries: 2
  daily_budget_rub: 450
  prices_rub_per_1k: # заполнить по фактическим ценам
    fast: { input: 0.0, output: 0.0 }
    strong: { input: 0.0, output: 0.0 }

logging:
  level: INFO
  file: logs/pipeline.log
  rotate_mb: 20
```

Модели в конфиге задаются ролью (`fast` / `strong`); роль → id модели берётся из `.env`.

---

## 12. Хранение — PostgreSQL

### 12.1. Схема (`db/migrations/001_init.sql`)

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE sources (
  id               text PRIMARY KEY,
  name             text NOT NULL,
  description      text,
  homepage         text NOT NULL,
  rss              text,
  type             text NOT NULL,          -- news_agency | media | regulator | company_disclosure | alfa_analytics
  trust            real NOT NULL,
  lang             text NOT NULL DEFAULT 'ru',
  poll_interval_min int NOT NULL,
  enabled          boolean NOT NULL DEFAULT true,
  extractor_config jsonb NOT NULL DEFAULT '{}',   -- discovery_method, найденные rss/sitemap, url_templates
  http_cache       jsonb NOT NULL DEFAULT '{}',   -- etag / last_modified по URL
  last_polled_at   timestamptz,
  last_ok_at       timestamptz,
  last_error       text
);

CREATE TABLE raw_pages (
  id           bigserial PRIMARY KEY,
  url          text NOT NULL,
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  status_code  int,
  headers      jsonb,
  html_gz      bytea                        -- gzip HTML
);

CREATE TABLE articles (
  id                  bigserial PRIMARY KEY,
  source_id           text NOT NULL REFERENCES sources(id),
  url                 text NOT NULL,
  url_canonical       text NOT NULL UNIQUE,
  discovery_method    text,
  rubric              text,
  published_at        timestamptz,
  published_at_source text,                 -- jsonld | og | trafilatura | feed | unknown
  fetched_at          timestamptz,
  raw_page_id         bigint REFERENCES raw_pages(id),
  title               text,
  description         text,
  meta_json           jsonb,                -- JSON-LD/OG как есть
  text                text,
  paragraphs          jsonb,
  extraction_method   text,                 -- trafilatura | llm_fallback
  content_hash        text,
  prefilter_score     real,
  filter_reason       text,
  header_json         jsonb,
  business_relevance  real,                 -- копия из header для индексов и фильтров
  event_type          text,                 -- копия из header
  embedding           vector(384),
  status              text NOT NULL,        -- см. 12.2
  error               text,
  attempts            int NOT NULL DEFAULT 0,
  duplicate_of        bigint REFERENCES articles(id),
  event_id            bigint,               -- заполнится при кластеризации (позже)
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON articles (status);
CREATE INDEX ON articles (published_at DESC);
CREATE INDEX ON articles (content_hash);
CREATE INDEX ON articles USING gin (header_json jsonb_path_ops);

CREATE TABLE events (                         -- создаётся сейчас, заполняется позже (§19)
  id                 bigserial PRIMARY KEY,
  primary_article_id bigint REFERENCES articles(id),
  first_seen_at      timestamptz,
  n_sources          int,
  summary            text,
  header_json        jsonb,
  embedding          vector(384)
);
ALTER TABLE articles ADD CONSTRAINT fk_event FOREIGN KEY (event_id) REFERENCES events(id);

CREATE TABLE chunks (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  idx         int NOT NULL,
  text        text NOT NULL,
  n_tokens    int,
  embedding   vector(384),
  UNIQUE (article_id, idx)
);

CREATE TABLE facts (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  chunk_id    bigint REFERENCES chunks(id),
  text        text NOT NULL,
  quote       text NOT NULL,
  kind        text NOT NULL,                -- fact | forecast | opinion
  confidence  real
);

CREATE TABLE numbers (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  chunk_id    bigint REFERENCES chunks(id),
  metric      text NOT NULL,
  value       double precision NOT NULL,
  unit        text,
  date        date,
  period      text,
  quote       text NOT NULL
);

CREATE TABLE llm_calls (
  id            bigserial PRIMARY KEY,
  ts            timestamptz NOT NULL DEFAULT now(),
  stage         text NOT NULL,
  article_id    bigint REFERENCES articles(id),
  model_role    text NOT NULL,              -- fast | strong
  model         text NOT NULL,
  prompt_name   text NOT NULL,
  tokens_in     int,
  tokens_out    int,
  cost_rub      real,
  latency_ms    int,
  ok            boolean NOT NULL,
  error         text
);
CREATE INDEX ON llm_calls (ts);
```

Размерность `vector(384)` — из `embeddings.dim`; если она меняется, миграцию генерировать с новым значением.

### 12.2. Статусы статьи

```
discovered → fetched → extracted → prefiltered → header_done → body_done
                │          │            │             │
                │          │            └→ filtered_out
                │          ├→ duplicate_exact / too_old
                │          └→ failed_extraction
                ├→ duplicate_url
                └→ failed_fetch
                                          failed_header, failed_body
```

- Каждая стадия идемпотентна: берёт статьи в своём входном статусе и переводит в следующий.
- `failed_*` с `attempts < pipeline.max_attempts` (по умолчанию 3) повторяются в следующих проходах, потом остаются как есть.
- Выборка очереди — простой `SELECT ... ORDER BY published_at DESC LIMIT batch_size` (однопоточно, блокировки не нужны). Свежие статьи — первыми.

---

## 13. Логирование

- Модуль `logging`, вывод в stdout и в ротируемый файл `logs/pipeline.log`.
- Формат строки: `2026-10-21T18:00:01Z INFO  stage=extract source=rbc article=1234 dur_ms=412 msg="extracted" chars=5321 method=trafilatura`.
- Обязательно логировать:
  - начало и конец прохода цикла: сколько источников опрошено, ссылок найдено, статей обработано по каждой стадии, потрачено токенов и рублей за проход и за сутки;
  - discovery: источник, сработавший метод, число ссылок, `304`, ошибки, warning при полном провале;
  - каждую стадию статьи: старт/результат/длительность/новый статус, причину отсева или ошибки;
  - каждый вызов LLM: стадия, роль и id модели, токены, стоимость, задержка (без текста промпта на уровне INFO; полный промпт и ответ — на DEBUG);
  - предупреждения: неизвестные коды таксономии, промахи цитат, отказ фолбэка извлечения, исчерпание бюджета, отсутствие классификатора.
- Секреты (API-ключ, пароль БД) не логировать никогда.

---

## 14. API и дашборд

### 14.1. API (FastAPI, только чтение, без авторизации)

| Метод                                                                                                                | Ответ                                                                                          |
| -------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `GET /api/stats?days=7`                                                                                              | число статей по статусам, по источникам, по дням; доля отфильтрованных; метрики качества (§15) |
| `GET /api/sources`                                                                                                   | источники + `last_polled_at`, `last_ok_at`, `last_error`, метод discovery, статей за 24 ч      |
| `GET /api/articles?status=&source=&event_type=&okved=&product=&region=&min_relevance=&q=&from=&to=&page=&page_size=` | список (без текста)                                                                            |
| `GET /api/articles/{id}`                                                                                             | статья целиком: метаданные, header, текст, чанки, факты, числа                                 |
| `GET /api/articles/{id}/raw`                                                                                         | сырой HTML (распакованный)                                                                     |
| `GET /api/llm-usage?days=7`                                                                                          | токены и стоимость по дням, стадиям, моделям; остаток дневного бюджета                         |
| `GET /api/taxonomy`                                                                                                  | содержимое `taxonomy.yaml` (для подписей фильтров)                                             |

### 14.2. Дашборд (`dashboard/`, React + TS + Vite + recharts)

Без авторизации, доступен всем. Ходит только в API (не в БД напрямую). Страницы:

1. **Обзор:** карточки (статей за 24 ч, прошли фильтр, с body, ошибки, потрачено сегодня / бюджет); график статей по дням с разбивкой по статусам; распределение по `event_type`, `okved_sections`, `products_affected`; гистограмма `business_relevance`.
2. **Источники:** таблица с методом discovery, временем последнего успеха, ошибкой, числом статей; подсветка источников без успеха > 2 × `poll_interval`.
3. **Статьи:** таблица с фильтрами (статус, источник, тип события, ОКВЭД, продукт, регион, минимальная релевантность, поиск по заголовку, период), сортировка по дате и релевантности.
4. **Статья:** заголовок, ссылка на оригинал, метаданные; header с тегами; полный текст с **подсветкой цитат фактов** (разным цветом для fact / forecast / opinion); таблица чисел; список чанков; кнопка «сырой HTML»; для отфильтрованных — причина.
5. **LLM:** расход по дням, стадиям, моделям; последние ошибки вызовов.

---

## 15. Метрики качества (считаются API, показываются на дашборде)

- Доля источников с успешным discovery за 24 ч; задержка `fetched_at − published_at` (медиана).
- Доля `failed_extraction`, доля `llm_fallback` среди извлечённых.
- Доля `filtered_out` и разбивка причин; метрики классификатора из `models/relevance_metrics.json`.
- Доля дублей (`duplicate_url` + `duplicate_exact`).
- Доля фактов, цитата которых найдена (`1 − quote_misses / всего фактов`) — для header и body отдельно.
- Стоимость в рублях и токенах на одну статью, прошедшую до `body_done`.

---

## 16. Docker

`docker-compose.yml`:

| Сервис      | Образ / сборка                                           | Команда                                                  | Порты            | Примечания                                                                                                                                                  |
| ----------- | -------------------------------------------------------- | -------------------------------------------------------- | ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `db`        | `pgvector/pgvector:pg16`                                 | —                                                        | `127.0.0.1:5432` | volume `pgdata`, healthcheck `pg_isready`                                                                                                                   |
| `worker`    | `Dockerfile`                                             | `python -m news_parser migrate && seed-sources && run`   | —                | `depends_on: db (healthy)`; монтирует `./config`, `./prompts`, `./models`, `./datasets`, `./logs`, `../data:/app/data:ro`; volume для кэша embedding-модели |
| `api`       | `Dockerfile`                                             | `uvicorn news_parser.api:app --host 0.0.0.0 --port 8000` | `8000`           | монтирует `./config`                                                                                                                                        |
| `dashboard` | `dashboard/Dockerfile` (multi-stage: node build → nginx) | —                                                        | `8080`           | nginx отдаёт статику и проксирует `/api` → `api:8000`                                                                                                       |

Все сервисы читают `.env` через `env_file`. Запуск: `docker compose up -d --build`, дашборд на `http://localhost:8080`.

---

## 17. Тесты (`pytest`, без сети и без LLM)

- `urls.canonicalize`: utm, якоря, слеш, сортировка параметров.
- Discovery на сохранённых фикстурах: RSS, Atom, sitemap index + news sitemap, главная с навигацией → правильные шаблоны URL и отсечение меню.
- Извлечение: приоритет дат (JSON-LD > OG > trafilatura > feed), отсечка по возрасту, `content_hash` одинаковый для «одинакового текста с разными пробелами».
- Проверка фолбэка: результат LLM с выдуманным абзацем отклоняется.
- Фильтр: стоп-рубрика, allow-рубрика, источник-регулятор, режим без классификатора.
- Header/body: валидация Pydantic, вычищение неизвестных кодов, проверка цитат, исправление `chunk_idx` (LLM мокается).
- Чанкер: границы, перекрытие, длинный абзац.
- Бюджет: при превышении LLM-стадии пропускаются.

---

## 18. README.md (обязательное содержание)

1. Назначение модуля и место в общем решении.
2. Схема пайплайна (mermaid): discovery chain → канонизация → fetch → extract → filter → header → body → БД, с пометкой, где LLM и какая модель.
3. Описание каждой стадии: вход, выход, статусы, где настройки, где промпт.
4. Структура папок, описание файлов в `config/`, `prompts/`, `datasets/`, `models/`.
5. Требования к окружению, `.env`, запуск через Docker и локально (`uv sync`, `uv run python -m news_parser run-once`).
6. Как добавить источник; как переобучить классификатор; как поменять промпт и перезапустить стадию.
7. Таксономия: оси, связь с колонками клиентских данных (ссылка на `docs/data_analysis.md`).
8. Безопасность AI-компонентов: prompt injection (§9.4), отсутствие инструментов у LLM, журнал вызовов, бюджет, секреты в `.env`.
9. Метрики качества и где их смотреть.
10. Ограничения и планы (§19).
11. Пошаговый сценарий проверки для жюри: поднять compose → дождаться первого прохода → открыть дашборд → найти статью → увидеть header, факты с подсветкой цитат, сырой HTML.

Также: `THIRD_PARTY_NOTICES.md` — библиотеки (с лицензиями), LLM-модели, embedding-модель, источники новостей.

---

## 19. Вне рамок этой версии (позже)

- **Дедупликация смысловых дублей и кластеризация в события** (`events`): MinHash для перепечаток, эмбеддинги + окно ±48 ч для одного события, выбор первоисточника по `published_at` и `trust`. Таблица и колонки уже заложены.
- **Агент онбординга нового сайта:** при провале цепочки LLM один раз генерирует regex URL статей и селекторы, проверяет их на 3–5 статьях, сохраняет в `extractor_config`.
- Загрузка аналитики Альфа-Банка (`type: alfa_analytics`) через тот же пайплайн.
- Playwright для JS-сайтов.
- Ранжирование под клиента, граф платежей, интерпретация — отдельные модули.

---

## 20. Критерии готовности

- [ ] `docker compose up -d --build` поднимает БД, worker, API и дашборд без ручных шагов (кроме `.env`).
- [ ] За первый проход минимум 5 источников из §3 дают статьи; провалившиеся — с warning в логе и ошибкой на дашборде.
- [ ] Статьи проходят все стадии до `body_done`; на дашборде видны header, факты с подсвеченными цитатами, числа, чанки, сырой HTML.
- [ ] Классификатор обучен, `datasets/relevance/labeled.jsonl` и `models/relevance_metrics.json` закоммичены, recall(business) ≥ 0.95 на CV.
- [ ] Все промпты в `prompts/`, все настройки в `config/`, в коде нет захардкоженных порогов, URL источников и текстов промптов.
- [ ] Ни одна LLM-стадия не запускается при исчерпанном дневном бюджете; расход виден на дашборде.
- [ ] `pytest` проходит без сети.
- [ ] README, THIRD_PARTY_NOTICES, `.env.example`, `uv.lock`, `package-lock.json` на месте.
