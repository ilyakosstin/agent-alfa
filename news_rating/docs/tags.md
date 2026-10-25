# Теги: SPEC_tags.md (эмбеддинги + NLI, без LLM в рантайме)

Источник правды — [`SPEC_tags.md`](../../SPEC_tags.md) в корне репозитория. Этот файл — короткая карта
реализации для news_rating; детали алгоритма, пороги и граничные случаи — в самой спецификации.

> **История.** До этого модуль использовал фасеты-деревья (INDUSTRY/REGION/COUNTRY/COMMODITY/PROPERTY) со
> сходством Ву-Палмера и SPECIAL по пороговому косинусу (`news_rating/src/news_rating/tags.py`,
> `resources/tags.json` — файлы оставлены для истории и покрыты тестами `tests/test_tags.py`, но в расчёт
> `R_tag` больше не входят). Он заменён модулем `tags_spec` целиком.

## Где лежит реализация

| Что | Файл |
|---|---|
| Словарь фиксированных тегов (~110, 9 фасетов) | `resources/tags_spec.json` (генератор — `scripts/gen_tags_spec.py`) |
| Эмбеддинги описаний тегов (считаются один раз) | `resources/tags_spec.embeddings.npz` (`scripts/build_tags_spec.py`) |
| Версии моделей | `resources/tags_spec.model_versions.json` |
| Ядро алгоритма (§3-§9 SPEC_tags.md) | `src/news_rating/tags_spec/` (dict, normalize, embed, nli, special_service, profile, news, compare, idf) |
| Интеграция с news_rating (мост старых тегов, кэш профилей/новостей) | `src/news_rating/tags_spec_runtime.py` |
| Канал тегов в скоринге (`R_tag`) | `relevance.py: Rater.tag_channel`, `Rater.insight_candidates` |

## Модели

- Эмбеддинги: `intfloat/multilingual-e5-base` (768, нормализованные векторы).
- NLI: `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli` (мультиязычный кросс-энкодер, XNLI, 3 класса).
- Обе — CPU по умолчанию (как остальные локальные модели репозитория; см. корневой README «Модели и бюджет»).
  Процесс-синглтон (`tags_spec/embed.py:get_shared_embedder`, `tags_spec/nli.py:get_shared_nli`) — одна копия
  модели на процесс независимо от числа `Resources`/`TagsSpecEngine`; вызовы сериализованы локами
  (конкурентный inference из `ThreadPoolExecutor` иначе нестабилен, особенно на MPS).

## Мост от старых тегов (`tags_spec/bridge.py`)

Анкету (`resources/questionnaire.json`) и промпт разметки сюжетов (`prompts/story_impact.md`) не переписывали —
это отдельная большая задача (~1600 строк бизнес-правил анкеты). Вместо этого `bridge.py` переводит уже
посчитанные старые теги (`PROPERTY.*`, `INDUSTRY.*`, `REGION.*`, `COUNTRY.*`, `COMMODITY.*`) в входы
SPEC_tags.md: часть — в фиксированные теги нового словаря, часть (включая весь COMMODITY — в новом словаре
нет такого фасета) — в тексты SPECIAL, которые дальше проходят нормализацию/дедуп/вывод тегов по §6 наравне
с «нативными» SPECIAL. Если анкета/промпт в будущем будут переписаны под новый словарь напрямую — мост
станет не нужен, вызовы `bridge_company_tags` можно будет убрать без изменений в `compare.py`.

## Проверки

- `tests/test_tags_spec.py` — все проверки §11 SPEC_tags.md (детерминированные, NLI подменяется заглушкой).
- `tests/test_impact_relevance.py` — интеграционные тесты канала тегов на реальных моделях.
- `scripts/eval_tags_spec.py` — эмпирическое качество (implied/dedup/сквозной R) и бенчмарк на реальных моделях,
  пишет `resources/tags_spec.eval_report.json`.
