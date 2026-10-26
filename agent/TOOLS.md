# Инструменты агента

Общие правила (SPEC §10):
- Аргументы и ответы — Pydantic-модели из `schemas.py`.
- Каждый вызов пишется в `runs/<run_id>/trace.jsonl`.
- Ошибки возвращаются как `{"error": "<код>", "message": "..."}`, исключения наружу не бросаются, чтобы агент мог исправиться.
- Списки отдают только краткие поля. Полный текст — отдельным вызовом.
- Тексты из статей, страниц и документов Альфы обёрнуты в `<external_data source="<ref>">…</external_data>`.
- «Сейчас» = `mock.now`.

Формат ссылок (`ref`): `article:<id>`, `article:<id>#chunk:<idx>`, `web:<slug>`, `web:<slug>#chunk:<idx>`, `alfa:<doc_id>#<para_id>`, `company:<company_id>:<fact_id>`.

---

## Новости общей ленты

### `list_news`
Список новостей за период с фильтрами — обзор ленты.
- **Аргументы:** `since_hours=72`, `okved: str|None`, `product: str|None`, `region: str|None`, `macro_factor: str|None`, `event_type: str|None`, `min_relevance=0.3`, `sort: "relevance"|"published_at" = "relevance"`, `limit=30` (макс. 50), `cursor: str|None`.
- **Ответ:** `{items: [{ref, title, summary, published_at, source, trust, event_type, event_id, okved_sections, products_affected, macro_factors, regions, business_relevance}], next_cursor, total}`.
- **Мок:** фильтрация `_index.jsonl`.
- **Реальная версия:** `GET /api/articles` (`macro_factor` добавить в API).

### `prefilter_news`
Детерминированный отбор кандидатов для компании по эвристике важности (SPEC §7). Главный способ найти кандидатов дёшево.
- **Аргументы:** `company_id`, `since_hours = window_days·24`, `limit=20`, `profile: str|None` (профиль скоринга, по умолчанию — по роли).
- **Ответ:** `{items: [{ref, title, summary, published_at, source, event_id, importance, breakdown: {component: score}, reasons: ["okved:F", "product:LEA", "suppliers:C=0.41"]}]}`, отсортировано по `importance`. Дубли одного `event_id` свёрнуты в один пункт с `also_in: [refs]`.
- **Мок и реальная версия:** одинаково, `scoring.py` поверх `NewsRepo` и `CompanyRepo`.

### `search_news`
Полнотекстовый поиск по общей ленте, когда фильтров по тегам недостаточно («поставки зерна», «маркировка»).
- **Аргументы:** `query`, `since_hours=168`, `limit=10`.
- **Ответ:** как у `list_news` плюс `score`.
- **Мок:** BM25 по `title + summary + text`. **Реальная версия:** pgvector или полнотекстовый поиск Postgres.

### `get_article`
Статья по ссылке; по умолчанию только header, чтобы не тратить контекст.
- **Аргументы:** `ref` (`article:<id>` или `web:<slug>`), `part: "header"|"facts"|"chunks"|"full" = "header"`, `chunk_ids: list[int]|None`.
- **Ответ:**
  - `header` — header из `news_parser` плюс `source`, `trust`, `published_at`, `url`, `event_id`;
  - `facts` — `facts[]` с `kind`, `quote`, `chunk_idx`;
  - `chunks` — запрошенные чанки (или все, если `chunk_ids` не задан);
  - `full` — всё сразу.
- **Ошибки:** `not_found`; `not_fetched` — для `web:`, если страницу ещё не загружали через `fetch_article`.

### `get_event_cluster`
Все статьи об одном событии — для объединения и выбора первоисточника.
- **Аргументы:** `ref`.
- **Ответ:** `{event_id, primary: ref, items: [{ref, source, source_type, trust, published_at, title}]}`. Первоисточник — тип `regulator` / `company_disclosure`, иначе самая ранняя статья с максимальным `trust`.
- **Мок:** группировка по `event_id`. **Реальная версия:** таблица `events` (когда появится дедупликация).

---

## Интернет («нишевые» новости)

### `search_web`
Поиск в интернете по текстовому запросу — найти то, чего нет в ленте.
- **Аргументы:** `query`, `freshness_days=14`, `limit=8`.
- **Ответ:** `{results: [{ref: "web:<slug>", url, title, snippet, published_at, domain, trust}], searches_left}`. Полного текста нет.
- **Мок:** BM25 по `web/index.jsonl` + текстам страниц, фильтр по свежести. **Реальная версия:** SearXNG / Google News RSS (`plan/agentsurf.md`).
- **Лимит:** `max_web_searches`; после исчерпания — `{"error": "search_limit"}`.

### `fetch_article`
Загрузить найденную страницу и получить её в структуре статьи `news_parser`.
- **Аргументы:** `ref` (`web:<slug>`) или `url` из результатов поиска.
- **Ответ:** header статьи (как `get_article(part="header")`), дальше — через `get_article`. Либо `{"poison_pill": "paywall" | "captcha" | "not_found"}`. Плюс `fetches_left`.
- **Мок:** чтение `web/pages/<slug>.json`. **Реальная версия:** загрузка URL → бэкенд `news_parser` (extract → header → body).
- **Лимит:** `max_web_fetches`. Загружать можно только URL, которые вернул `search_web` в этом прогоне.

---

## Компания

### `get_company_profile`
Профиль компании в выбранном представлении.
- **Аргументы:** `company_id`, `view: "facts"|"narrative"|"tags"|"raw"|None` (None → из конфига; другое значение — только при `allow_view_override`).
- **Ответ:**
  - `facts` → `{facts: [CompanyFact]}`;
  - `narrative` → `{text}`;
  - `tags` → `{tags}`;
  - `raw` → как `get_company_raw`.
  - Всегда добавляются `{company_id, name, view}`.

### `get_company_slice`
Только нужная часть профиля.
- **Аргументы:** `company_id`, `topic ∈ {products, foreign_trade, ownership, size, region, counterparties, group, risks}`.
- **Ответ:** `{topic, facts: [CompanyFact относящиеся к теме], tags: {подмножество}}`. Для `counterparties` — то же, что `get_counterparty_exposure`.

### `get_company_raw`
Сырая строка таблицы кейса с расшифровкой.
- **Аргументы:** `company_id`, `columns: list[str]|None`.
- **Ответ:** `{row: {колонка: значение}, dictionary: {колонка: описание}, derived: {revenue_mln_rub, okved_section, size_tier, ownership}}`.

### `get_counterparty_exposure`
Срез графа платежей: эффекты второго порядка.
- **Аргументы:** `company_id`.
- **Ответ:** `{suppliers_by_okved: {C: 0.41, …}, buyers_by_okved: {…}, share_counterparties_with_fts, top_counterparty_share, profile_coverage, n_suppliers, n_buyers}`. Самоплатежи исключены.

### `get_shown_history`
Что уже показывали этой компании.
- **Аргументы:** `company_id`, `days=14`.
- **Ответ:** `{items: [{ref, event_id, shown_at}]}`.

---

## База знаний Альфа-Банка

### `search_alfa_kb`
Найти позицию банка по теме.
- **Аргументы:** `query`, `tags: {macro_factors?, okved_sections?, event_types?}|None`, `top_k=5`.
- **Ответ:** `{results: [{ref: "alfa:<doc>#<para>", doc_id, doc_title, doc_date, text, score}]}`.
- **Мок:** BM25 по абзацам + фильтр по тегам. **Реальная версия:** pgvector по статьям `alfa_analytics`.

### `get_alfa_doc`
Документ целиком или нужные абзацы — для контекста и точной цитаты.
- **Аргументы:** `doc_id`, `para_ids: list[str]|None`.
- **Ответ:** `{doc_id, title, date, tags, paragraphs: [{id, text}]}`.

---

## Макро и чувствительность

### `get_macro_snapshot`
Ключевые показатели на «сейчас».
- **Аргументы:** нет.
- **Ответ:** `{as_of, key_rate, usd_rub, cny_rub, eur_rub, inflation_yoy, …}` с источником каждого значения.

### `get_sector_sensitivity`
Насколько отрасль реагирует на ставку и курс — для количественных последствий.
- **Аргументы:** `okved_section`.
- **Ответ:** `{okved_section, factors: [{factor: "rate"|"fx", elasticity, ci_low, ci_high, significant}], note}`. Если для секции нет индекса — `{"error": "no_data"}`.
- **Данные:** `macro/elasticities.csv`.

---

## Проверка

### `verify_quote`
Есть ли цитата дословно в источнике. Тот же метод, что в валидаторе ответа.
- **Аргументы:** `ref` (статья, чанк, страница, абзац Альфы или факт компании), `quote`.
- **Ответ:** `{found: bool, normalized_match: bool, span: [start, end]|None, closest: str|None}`. Сравнение после нормализации пробелов, кавычек и регистра (как `textnorm` в `news_parser`).

### `rated_stories`
Сюжеты (события из нескольких статей), отранжированные под компанию модулем `../news_rating`: теги (фасеты + деревья + SPECIAL), векторы факторов риска (сила влияния сюжета × зависимость компании, без знака) и инсайты. Главный источник кандидатов для дайджеста.
- **Аргументы:** `company_id`, `limit=8` (макс. 20), `tiers: list[str]|None` (по умолчанию `critical`, `shown`; ещё `below_floor`).
- **Ответ:** `{company_id, dataset, degraded, note, thresholds, total_rated, tiers, items: [{story_id, title, lead, tier, S, S_pre, direction, direction_note, channels: {R_factor, R_tag, R_ins}, freshness, rank, certainty, n_outlets, drivers: [{factor, name, shock_level, dep_level, applicability, direction, why, company_basis, quote}], tags_matched, insights: [{content, grade, action, conditions}], article_refs, last_updated, flags, llm_checked}]}`.
- **`direction`:** `threat | opportunity | mixed | neutral` — метка ИИ-проверки пары «сюжет × компания» (в числах знака нет); `degraded: true` — LLM была недоступна, `S` предварительная, `direction` не определён.
- **Ошибки:** `no_profile` (нет анкеты рейтинга), `no_rating_data` (конвейер ещё не запускали), `disabled`.
- **Данные:** набор `rating.tool_dataset` (`agent` — сюжеты из ленты агента; `parser` — готовые сюжеты news_parser); оценки строит конвейер в дашборде (Рейтинг) или CLI `python -m news_rating`.
- **Ссылки:** `article_refs` — статьи сюжета, первая главная; читать через `get_article`, цитаты проверять `verify_quote`.

### `report_progress`
Сообщить пользователю ход глубокого анализа (agent run): процент завершённости и текущий этап — они показываются под лентой действий агента.
- **Аргументы:** `percent: int` (0–99; 100 ставит система), `stage: str` — короткая понятная фраза, без технических терминов; `finding: str` — промежуточный результат одной фразой (показывается пользователю).
- **Ответ:** `{ok, percent, stage, finding}`. Данных не читает и не меняет.

### `score_news`
Объяснить оценку важности конкретных статей для компании, в том числе найденных в вебе.
- **Аргументы:** `company_id`, `refs: list[str]`.
- **Ответ:** `{items: [{ref, importance, breakdown, reasons}]}` — то же ядро, что у `prefilter_news`.
