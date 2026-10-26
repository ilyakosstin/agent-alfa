# news_rating — рейтинг сюжетов новостей под бизнес

Модуль отвечает на вопрос «насколько этот **сюжет** (событие из нескольких статей) важен для этой **компании**» числом 0..1 с полным объяснением: теги (фасеты + деревья + SPECIAL), векторы факторов риска (сила влияния сюжета × зависимость компании, **без знака**), инсайты и ИИ-проверка пары, которая решает, угроза это или возможность. Спецификация — [SPEC.md](SPEC.md), пояснения — [docs/](docs/README.md).

```
resources/   справочники (JSON): factors, tags, scales, questionnaire, scoring, industry_priors, event_type_hints
prompts/     шаблоны промптов (в них подставляются таблицы шкал из scales.json)
mock/        мок-данные (JSON): answers/B1–B6, articles (84), expectations (эталон 0–3), special_pairs, llm_stub (записанные ответы LLM)
src/news_rating/   resources, scales, tags, embeddings, llm, profile, sens, onboard, stories, impact, relevance, store, service, cli
tests/       54 теста без сети (в т.ч. весь конвейер на записанных ответах LLM)
scripts/     gen_* (стартовые справочники и моки), tune.py (подбор порогов), record_stub.py
analysis/, insights_searching/   исследования команды (не часть модуля)
```

## Установка и запуск
```bash
cd news_rating && uv sync                      # или: pip install -e .
python -m news_rating validate-resources
python -m pytest tests -q                      # 54 passed
python -m news_rating --llm replay onboard --answers mock/answers/B1.json     # без токенов, по записанным ответам
```
Ключ LLM берётся из единого `../.env` в корне репозитория (`LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_FAST_MODEL`, `LLM_STRONG_MODEL`), как в остальных модулях; разрешены только модели кейса.

## Где используется
- `news_parser` — стадия `stories`: события → сюжеты с карточкой и анализом влияния, API `/api/v1/stories`.
- `agent` — инструмент `rated_stories`, итоговая важность пунктов дайджеста, REST и страницы дашборда «Рейтинг сюжетов».
Подробности — [docs/integration.md](docs/integration.md).

## Результат на мок-данных (6 компаний × 40 сюжетов, настоящая LLM)
Склейка 84 статей: 40 сюжетов из 40, ошибок нет. Precision@5 = 0.93, nDCG@10 = 0.94, recall «важно» = 0.97, шум в показе 8 из 173 (4.6%), ИИ-проверка нужна 80% пар. См. [docs/quality.md](docs/quality.md).
Данные синтетические; на реальных сюжетах пороги и веса нужно пересмотреть.
