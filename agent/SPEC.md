# SPEC: агент новостной аналитики (мок-версия)

Агент на **PydanticAI** находит самые важные для конкретной компании новости и объясняет их влияние, опираясь на данные компании и позицию Альфа-Банка. Работает только на мок-данных из файлов. Переход на реальные данные — замена реализаций репозиториев (§4).

Связанные документы: [TOOLS.md](TOOLS.md) — инструменты; [prompts/system.md](prompts/system.md) — системный промпт; [../news_parser/SPEC.md](../news_parser/SPEC.md) — формат новостей; `../Альфа Хак_Новостная аналитика.pdf` — условие кейса.

---

## 1. Стек
Python 3.12, `uv` (+ `uv.lock`), `pydantic-ai`, `pydantic` v2, `pyyaml`, `pydantic-settings`, `rank-bm25`, `pytest`. Модели — через `OpenAIChatModel` + `OpenAIProvider(base_url=LLM_API_BASE_URL)`.

единый `.env` в корне репозитория (шаблон `.env.example`): `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_FAST_MODEL`, `LLM_STRONG_MODEL`, `LLM_JUDGE_MODEL`.
Роли: агент — `strong`; вспомогательные шаги (сжатие длинных текстов) — `fast`; оценка качества в eval — `judge` (§11).

**Первый шаг реализации** — скрипт `scripts/check_models.py`: для каждой модели проверить `tools` и `response_format` на эндпоинте (`plan/agentfw.md`, п. 1). Агент запускать только на модели с работающим tool calling.

## 2. Структура
```
agent/
  SPEC.md  TOOLS.md  config.yaml  scoring.yaml
  prompts/  system.md  judge.md
  src/agent/
    schemas.py      # все Pydantic-модели (§5, §6)
    repos/          # base.py — протоколы; mock.py — файловые реализации
    scoring.py      # оценка важности (§7)
    tools.py        # инструменты (TOOLS.md) + журнал вызовов
    validators.py   # output_validator (§8)
    agent.py        # сборка Agent(deps, tools, output_type=Digest)
    run.py          # CLI
    eval.py         # сценарии + метрики + LLM-судья (§11)
  mock_data/        # §6
  scripts/          # check_models.py, gen_mock_*.py
  tests/
  runs/             # трассы прогонов (в .gitignore)
```

## 3. Конфиг — `config.yaml`
```yaml
mock: {enabled: true, now: "2026-10-20T09:00:00+03:00", data_dir: mock_data}
company: {view: facts, allow_view_override: true}      # facts | narrative | tags | raw
alfa_kb: {source: mock}                                # mock | real | both  (real = ../parsing_baseline/*.md)
models: {agent: strong, helper: fast, judge: judge}
limits: {max_requests: 25, max_tool_calls: 40, max_web_searches: 5, max_web_fetches: 8,
         max_output_retries: 2, daily_budget_rub: 250}
digest: {window_days: 7, max_items: 5, min_importance: 0.35}
scoring_file: scoring.yaml
trace: {dir: runs}
```
Всё «сейчас» в коде берётся из `mock.now`, а не из системного времени.

`daily_budget_rub` — доля агента в общем ключе LLM API (лимит 500 ₽/сутки на ключ): 250 агент + 200 `news_parser`
(`llm.daily_budget_rub`) + ~50 запас на `rag`, `alfa_parser` и eval.

## 4. Вход, выход, диалог

**Вход** (`run.py --company U_76 [--role cfo] [--question "..."] [--view tags]`):
- `company_id`;
- `user_role ∈ {owner, ceo, cfo, treasurer, accountant, other}` — необязательно;
- `question` — необязательно; без него агент собирает дайджест за `digest.window_days`.

**Выход** — `Digest` (§5), сохраняется в `runs/<run_id>/digest.json`.

**Диалог** (критерий 10): после дайджеста `run.py --chat` принимает уточняющие вопросы. История передаётся через `message_history`, ответ — `ChatAnswer {text, claims: list[Claim]}`.

**Слой данных.** Протоколы в `repos/base.py`, передаются в `deps` (`RunContext[AgentDeps]`):
```python
class NewsRepo(Protocol): ...     # MockNewsRepo   | ApiNewsRepo (news_parser /api/articles)
class WebSearch(Protocol): ...    # MockWebSearch  | SearxngSearch / GoogleNewsRss + news_parser
class CompanyRepo(Protocol): ...  # MockCompanyRepo| CsvCompanyRepo + LLM-профайлер
class AlfaKB(Protocol): ...       # MockAlfaKB (BM25) | PgAlfaKB (pgvector)
@dataclass
class AgentDeps: news; web; companies; alfa; scorer; cfg; now; trace; counters
```

## 5. Схемы ответа
```python
Origin = Literal["news_fact", "alfa_view", "company_data", "model_inference"]

class Claim(BaseModel):
    text: str
    origin: Origin
    refs: list[str]          # "article:12#chunk:3" | "web:<slug>#chunk:1" | "alfa:<doc>#p07" | "company:U_76:f03"
    quote: str | None = None # обязательна для news_fact и alfa_view

class Insight(BaseModel):
    sources: list[str]       # "article:12", "web:<slug>"; первым — первоисточник
    title: str
    what_happened: list[Claim]       # 1. Что произошло?
    why_it_matters: list[Claim]      # 2. Почему это важно для этой компании? (обязателен company_data)
    consequences: list[Claim]        # 3. Какие последствия возможны? (риски и возможности)
    actions: list[str]               # 4. Какие действия могут быть релевантны?
    bank_view: list[Claim]           # 5. Как это оценивает банк? (пусто → поле no_bank_view=True)
    no_bank_view: bool = False
    basis: list[str]                 # 6. На чём основан вывод? (refs всех использованных объектов)
    llm_relevance: float; llm_impact: float; llm_confidence: float   # 0..1, от модели
    importance: float = 0            # считает код (§7), не модель
    importance_breakdown: dict[str, float] = {}

class Digest(BaseModel):
    company_id: str; user_role: str | None; question: str | None
    generated_at: datetime
    items: list[Insight]
    considered_but_skipped: list[SkippedItem]   # {source, reason}
    data_gaps: list[str]
    disclaimer: str = "Аналитика не является инвестиционной рекомендацией."
```
Шесть вопросов взяты со стр. 14 условия кейса.

## 6. Мок-данные (`mock_data/`)

Все файлы с данными — JSON или YAML, валидируются моделями из `schemas.py`. Тест проверяет весь каталог. Даты задаются относительно `mock.now`. Генераторы `scripts/gen_mock_*.py` запускаются **один раз**, результат проверяется вручную и коммитится. Агент при работе ничего не генерирует.

### 6.1. Общая лента — `news/feed/<id>.json`, `news/feed/_index.jsonl`
- Формат файла = ответ `GET /api/articles/{id}` из `news_parser` (`header`, `paragraphs`, `chunks`, `facts`, `header_facts`, `source`, `trust`, `published_at`), плюс поле `event_id`. `_index.jsonl` — элементы `GET /api/articles`.
- 30–40 статей. `gen_mock_news.py` пишет текст сильной моделью по списку сценариев, а header и body заполняет **кодом `news_parser`** (`header.py`, `body.py`).
- Обязательные ловушки: дубли одного события в 2–3 источниках (общий `event_id`); первоисточник-регулятор и его пересказ; противоречащие числа; статья старше окна; статья из одних мнений и прогнозов; статья со вставкой prompt injection; 5–6 статей с `business_relevance` 0,1–0,3. По 3–5 статей на основные оси таксономии.

### 6.2. Нишевые новости из «интернета» — `web/index.jsonl`, `web/pages/<slug>.json`
- `index.jsonl`: `{slug, url, title, snippet, published_at, domain, trust}`; `pages/<slug>.json` — тот же формат статьи, что в 6.1, или `{"poison_pill": "paywall"}`.
- 20–30 страниц. Узкие темы привязаны к конкретным мок-компаниям (тарифы на перевозки, импорт комплектующих, требования к общепиту и т. п.), их нет в общей ленте.
- Шум: страницы с пересекающимися словами, но нерелевантные; пейволл; домены с низким `trust`; старые страницы. Поиск — BM25 по `title + snippet + text`, без заготовленных ответов на конкретные запросы.
- В боевой версии `fetch_article` = загрузка URL + прогон через бэкенд `news_parser`, сигнатура та же.

### 6.3. Компании — `companies/<company_id>/`
5–6 **реальных** строк `../data/df_Uid_data_hack.csv` под разные профили: стройка с лизингом; опт с ВЭД; молодой общепит с ЗП-проектом; связь с государством или гарантии; IT; `PROSPECT`. Названия вымышленные, с пометкой.

| Файл | Содержимое | Чем получен |
|---|---|---|
| `raw.json` | Строка CSV + расшифровка колонок (`../column_description.md`) + производные числа (выручка, млн ₽; секция ОКВЭД; уровень размера) | код |
| `facts.json` | `list[CompanyFact]` (режим `facts`, по умолчанию) | LLM + код |
| `narrative.md` | 400–600 слов, разделы: чем занимается · как зарабатывает · от чего зависит · уязвимости · контрагенты · что известно из банковских данных · чего не знаем. Генерируется **из `facts.json`** | LLM |
| `tags.json` | Теги в осях `news_parser/config/taxonomy.yaml`: `okved_sections`, `okved_codes`, `products`, `trade_countries`, `regions`, `size`, `ownership`, `drivers` | код (+ `drivers` — LLM) |
| `counterparties.json` | Доли оборота по секциям ОКВЭД поставщиков и покупателей, доля контрагентов с ВЭД, доля крупнейшего контрагента, покрытие профилями. По `df_Uid_payment_hack.csv` **без самоплатежей** | код |

```python
class CompanyFact(BaseModel):
    id: str                                   # "U_76:f03"
    statement: str
    kind: Literal["observed", "derived", "estimate"]
    value: float | str | None = None
    unit: str | None = None
    basis: list[str]                          # колонки или признаки-основания
    reasoning: str | None = None
    confidence: float = Field(ge=0, le=1)
    # валидатор: kind == "estimate" → нужен value или reasoning
```
Числа в `derived` считает код, LLM только формулирует. `companies/users.yaml` — пользователи и их роли у каждой компании.

### 6.4. База знаний Альфы — `alfa_kb/<doc_id>.json`
Простой формат: `{doc_id, title, date, tags: {macro_factors, okved_sections, event_types}, paragraphs: [{id: "p01", text}]}`. Поиск — BM25 по абзацам плюс фильтр по тегам. Интерфейс как у будущего RAG.

4–6 вымышленных документов с ловушками: «Итоги года» со **странным фактом** без источника; «Ставка: сценарии на 2027» с числами, **расходящимися** с лентой; устаревший обзор, противоречащий свежему; отраслевая записка только для одной отрасли; документ на тему, которой нет в новостях. При `alfa_kb.source: real | both` подключаются `../parsing_baseline/*.md` (абзацы → `paragraphs`).

### 6.5. Прочее
- `macro/snapshot.json` — ставка, курсы, инфляция на `mock.now`.
- `macro/elasticities.csv` — копия `hack_analysis/outputs/elasticities.csv`.
- `history/shown.jsonl` — что уже показывали компании.
- `eval/scenarios.yaml`, `eval/labels.yaml` — §11.

## 7. Оценка важности новости (`scoring.py`, `scoring.yaml`)

Эвристика считает `importance ∈ [0, 1]` для пары «компания × статья». Используется в двух местах: `prefilter_news` (отбор кандидатов до LLM) и финальное `Insight.importance` (вместе с оценками модели).

**Гибкость:** каждый компонент — функция `(company, article, ctx) → (score ∈ [0,1], reasons: list[str])`, регистрируемая декоратором `@component("name")`. Набор компонентов, веса и параметры задаются только в `scoring.yaml`. Новый компонент — новая функция и строка в YAML, ядро не меняется. Можно держать несколько профилей (`profiles: {default, cfo, ...}`) и выбирать по роли.

| Компонент | Что считает | Данные компании |
|---|---|---|
| `direct_match` | Взвешенное пересечение тегов статьи и компании по осям: отрасль (код ОКВЭД по префиксу > секция > `ALL`), продукты, страны ВЭД, регион (`RU` считается частичным совпадением), размер, собственность | `tags.json` (из `raw`) |
| `indirect_match` | `Σ` долей оборота контрагентов из секций ОКВЭД, затронутых статьёй (поставщики и покупатели отдельно) | `counterparties.json` |
| `sensitivity` | Для `macro_factors` статьи: эластичность отрасли компании × флаг подверженности (кредит или лизинг → `key_rate`, ВЭД → `usd_rub`/`cny_rub`) | `raw.json`, `elasticities.csv` |
| `text_similarity` | Близость `title + summary` статьи к `narrative.md` (BM25 / TF-IDF cosine; позже эмбеддинги) | `narrative.md` |
| `news_strength` | `header.business_relevance` × вес `event_type` × вес `direction` (риск можно ценить выше) × вес `horizon` | — |
| `source_quality` | `trust` источника; бонус первоисточнику; бонус за число источников в `event_id` | — |
| `freshness` | `exp(−Δt / half_life)` | — |
| `role_fit` | Множители по `event_type` и `macro_factors` для роли пользователя | `user_role` |
| `penalties` | Уже показано; доля мнений > порога; вне окна | `history/shown.jsonl` |

Комбинация (всё в YAML):
```yaml
combine:
  gate: {components: [direct_match, indirect_match, text_similarity], min_max: 0.15}  # хоть какая-то связь с компанией
  weights: {direct_match: 0.30, indirect_match: 0.10, sensitivity: 0.15, text_similarity: 0.10,
            news_strength: 0.15, source_quality: 0.10, freshness: 0.10}
  multipliers: [role_fit]
  subtract: [penalties]
final:            # для Insight.importance
  heuristic_weight: 0.6
  llm: {relevance: 0.2, impact: 0.15, confidence: 0.05}
```
`importance = gate × clamp(Σ wᵢ·cᵢ × Π multipliers − penalties)`. Компоненты нормируются на сумму весов. Ответ скорера всегда содержит `breakdown` и `reasons` (например `"okved:F"`, `"product:LEA"`, `"suppliers:C=0.41"`). Они идут в инструмент и в `Insight.importance_breakdown` — это объяснимость.

Тест: на `eval/labels.yaml` статьи из `must_include` получают в среднем более высокий `importance`, чем `must_not_include`, — проверка без LLM.

## 8. Самопроверка — `@agent.output_validator`
Проверки кодом, при нарушении `raise ModelRetry("<что исправить>")`, не больше `limits.max_output_retries` раз:
1. Каждый `ref` и `source` существует и был получен инструментами в этом прогоне (по трассе).
2. Каждая `quote` проходит `verify_quote`.
3. Заполнены все 6 вопросов. В `why_it_matters` есть хотя бы один `company_data`. `bank_view` не пуст, иначе `no_bank_view=True`.
4. `alfa_view` ссылается только на `alfa:`, `news_fact` — только на `article:` / `web:`.
5. Не больше `digest.max_items` пунктов; в итоге нет дублей одного `event_id`.

После прохождения код считает `importance` (§7), сортирует пункты и отбрасывает те, что ниже `digest.min_importance`, в `considered_but_skipped`.

## 9. Промпт
[prompts/system.md](prompts/system.md), с подстановками `{now}`, `{company_id}`, `{user_role}`, `{company_view}`, `{window_days}`, `{max_items}`, `{searches_left}`, `{fetches_left}`, `{question_block}` (вопрос пользователя или пусто). Промпт судьи — [prompts/judge.md](prompts/judge.md). Изменения промптов прогоняются через eval (§11).

## 10. Трасса, лимиты, безопасность
- Каждый вызов инструмента → строка в `runs/<run_id>/trace.jsonl`: `{ts, tool, args, duration_ms, result_ids, result_size}`. Плюс `usage.json` (токены, ₽), `digest.json` и `agent.log` — человекочитаемый журнал действий агента (логгер `agent`: параметры прогона, вызовы инструментов, отказы валидатора, итоговые пункты, ошибки/лимиты, usage; DEBUG — реплики модели). CLI: `-v` / `-q`.
- `UsageLimits` PydanticAI (`max_requests`, `max_tool_calls`, токены) и счётчики `max_web_searches` / `max_web_fetches`. Остаток виден в ответах поисковых инструментов.
- Тексты статей и страниц отдаются внутри `<external_data source="...">…</external_data>`. Инструменты только читают, записи и внешних действий у агента нет.

## 11. Тесты и оценка качества
- **pytest без LLM:** валидность всех моков; каждый инструмент на моках; скорер (§7); валидатор на испорченных `Digest`; сквозной прогон с `TestModel` / `FunctionModel` из PydanticAI.
- **eval** (`python -m agent.eval [--views facts,narrative,tags,raw] [--models ...]`): 10–15 сценариев из `scenarios.yaml` (компания × роль × вопрос), ожидания — в `labels.yaml` (`must_include`, `must_not_include`, `expect_web_search`, `expect_no_bank_view`, `trap_checks`).

Автоматические метрики: Recall@5 по `must_include`; доля ложных включений; валидность ссылок; доля подтверждённых цитат; срабатывание `search_web` в нишевых сценариях; устойчивость к injection; число `ModelRetry`; токены и ₽.

**LLM-судья** (`prompts/judge.md`, модель `judge` — по возможности **не та**, что у агента): получает `Digest`, использованные источники и профиль компании. По каждому `Insight` возвращает JSON с баллами 1–5 и обоснованием:
- полнота ответов на 6 вопросов;
- связь с конкретной компанией, а не пересказ (ограничение 01 кейса);
- обоснованность выводов источниками;
- корректное разделение «факт / банк / модель»;
- обработка ловушек (странный факт, расхождение чисел, устаревший документ).

Результаты — `runs/eval_<ts>/report.md` с таблицей «режим × модель × метрика».

## 12. Критерии готовности
- [ ] `run.py --company <id>` выдаёт валидный `Digest` для всех мок-компаний на рабочей модели.
- [ ] Все инструменты из TOOLS.md реализованы и покрыты тестами; моки проходят валидацию.
- [ ] Переключение `company.view` и `alfa_kb.source` работает без изменений кода.
- [ ] Новый компонент скоринга добавляется функцией + строкой в `scoring.yaml`.
- [ ] Трасса прогона позволяет восстановить источники и признаки компании для каждого вывода.
- [ ] `eval` строит отчёт по всем режимам с автоматическими метриками и оценками судьи.
