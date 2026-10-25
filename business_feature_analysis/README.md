# business_feature_analysis

Извлечение максимума информации о бизнесе из табличных данных кейса + формы клиента, выражение в виде тегов
словаря [SPEC_tags.md](../SPEC_tags.md) (`news_rating/resources/tags_spec.json`), включая SPECIAL. Агент
решает, опираясь на экономические знания (RAG) и приоры по ОКВЭД.

## Файлы по задачам

| № | Задача | Файл |
|---|---|---|
| 1 | Какие данные спрашивать у клиента | [`FORM_DESIGN.md`](FORM_DESIGN.md) (обоснование) + [`form_schema.json`](form_schema.json) (форма, core + ветки по ОКВЭД) |
| 2 | Справочник ОКВЭД | [`okved.json`](okved.json) (21 раздел + 88 классов, генератор — [`gen_okved.py`](gen_okved.py)) |
| 3 | Агент-экономист с RAG | [`tag_agent.py`](tag_agent.py) (PydanticAI) + [`economic_kb/`](economic_kb) (12 заметок, РФ) + [`kb_search.py`](kb_search.py) (индекс и поиск) |
| 4 | Графовые признаки | [`graph_features.py`](graph_features.py) — концентрация контрагентов, группа компаний, связи через физлиц |
| 5 | Свойства ОКВЭД-групп | [`okved_properties.json`](okved_properties.json) (37 самых частых классов, генератор — [`gen_okved_properties.py`](gen_okved_properties.py)) |
| 6 | Агентный пайплайн | [`tag_agent.py`](tag_agent.py): `build_context()` собирает таблицу+описания полей+форму+ОКВЭД+граф, `assign_tags()` вызывает агента |
| 7 | Тестовая выборка → результат | [`run_test_sample.py`](run_test_sample.py) (генерация контекста) + [`_build_results.py`](_build_results.py) → [`result.md`](result.md) |

Дополнительно: [`field_descriptions.json`](field_descriptions.json) — задача 6, описания полей таблиц для промпта.

## Как запустить

```bash
cd business_feature_analysis
uv venv --python 3.12 .venv && uv pip install -p .venv pydantic pydantic-ai openai numpy sentence-transformers pyyaml
.venv/bin/python kb_search.py                      # построить индекс RAG (один раз)
.venv/bin/python gen_okved.py && .venv/bin/python gen_okved_properties.py   # пересобрать справочники (не обязательно, уже собраны)

# Реальный вызов агента (нужен LLM_API_KEY — см. agent/.env.example, те же переменные):
LLM_API_KEY=... LLM_API_BASE_URL=... .venv/bin/python tag_agent.py U_1941 form_answers.json
```

**`result.md`** — реальные ответы `z-ai/glm-5.3-flash` на 9 тестовых компаниях (`build_live_result.py`, сырые
ответы в `_live_results.json`, получены `run_live.py`). Ранняя версия (по ключу, которого тогда не было,
решение принято вручную по тем же правилам) сохранена в `_build_results.py`/`_result_header.md` для сравнения
подхода — см. [`WORK_REPORT.md`](WORK_REPORT.md) §3-4 про инцидент с зависанием при первом реальном прогоне
и как он исправлен.

**Откуда взята RAG-база `economic_kb/`.** Это **не выгрузка из реальных источников** (ЦБ, Росстат,
СберИндекс и т.п.) — 12 заметок написаны мной по общим знаниям об экономике РФ (как работает ключевая ставка,
валютный риск, санкции/импортозамещение и т.д.), без парсинга конкретных докладов или API. Механизмы и связи
в заметках фактически корректны, но там нет актуальных цифр/дат и нет ссылок на первоисточники. Для
реального использования это нужно заменить или дополнить настоящими данными — см. `ECONOMIC_AGENT.md`
(обзор источников: API ЦБ, ЕМИСС/Росстат, СберИндекс, e-disclosure) — он описывает, откуда брать реальные
данные, но ни один из этих источников здесь не интегрирован.

## Что не реализовано (честно)

- `okved.json` — уровень раздел+класс (2 знака), не полные ~2600 подклассов ОКВЭД-2 (сверено: покрывает 100%
  классов, реально встречающихся в `data/df_Uid_data_hack.csv`).
- `okved_properties.json` — приоры для 37 самых частых классов (~96% компаний по выручке), не для всех 88.
- `form_schema.json` ветвится по 9 укрупнённым группам + `generic`, не по каждому из 88 классов ОКВЭД.
- `graph_features.py` — счёт для одной компании линейным проходом по `df_Uid_payment_hack.csv` (~1-2 сек на
  компанию); для батч-обработки всех ~85 тыс. компаний сразу потребовалась бы предагрегация (не делали — вне
  объёма задачи).
