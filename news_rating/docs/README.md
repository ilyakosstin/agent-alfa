# news_rating — пояснения к реализации

Модуль считает, насколько каждый **сюжет** (событие, о котором написали разные издания) важен для конкретной **компании**. Спецификация — [`../SPEC.md`](../SPEC.md); здесь — что реально сделано и как этим пользоваться.

| Файл | О чём |
|---|---|
| [resources.md](resources.md) | справочники в JSON: факторы, теги, шкалы, анкета, параметры — как редактировать и заменять |
| [tags.md](tags.md) | теги по варианту C: фасеты + деревья + SPECIAL (эмбеддинги) |
| [factors_and_vectors.md](factors_and_vectors.md) | вектор сюжета и вектор зависимости компании (без знака), предсказание факторов по тексту |
| [stories.md](stories.md) | сюжет: что это, из чего состоит, как склеиваются статьи |
| [onboarding.md](onboarding.md) | анкета → профиль компании (теги, SPECIAL, зависимость от факторов) |
| [scoring.md](scoring.md) | каналы, формулы, пороги, примеры расчёта |
| [llm_scales.md](llm_scales.md) | дискретные шкалы оценок LLM и их таблицы |
| [integration.md](integration.md) | как модуль встроен в `news_parser`, `agent` и дашборд |
| [quality.md](quality.md) | метрики на эталонной разметке и подбор порогов |
| [assumptions.md](assumptions.md) | допущения и решения, принятые по ходу, и открытые вопросы |

## Поток данных

```
статьи (news_parser: заголовок, summary, факты с цитатами, числа)
   │  склейка: близость (эмбеддинг + сущности + тип) → LLM-судья в серой зоне
   ▼
сюжет (карточка: факты с цитатами, тип, достоверность)  ── LLM fast
   │  анализ влияния ── LLM strong, один раз на версию карточки
   ▼
вектор факторов риска (сила, без знака) + теги-адресат + SPECIAL-адресат + инсайты
   │                                   ┌── анкета компании → теги, SPECIAL, зависимость от факторов (правила → приор → LLM)
   ▼                                   ▼
R_factor, R_tag, R_ins  →  S_pre  →  (S_pre ≥ t_pre?)  →  ИИ-проверка пары «сюжет × компания»  →  S, tier, угроза/возможность
```

## Быстрый старт

```bash
cd news_rating
python -m news_rating validate-resources                      # проверка JSON-справочников
python -m news_rating --llm live onboard --answers mock/answers/B1.json
python -m news_rating --llm live ingest --articles mock/articles.json
python -m news_rating --llm live analyze-stories
python -m news_rating --llm live rate --company B1
python -m news_rating --llm off eval                          # метрики на эталонной разметке
python -m pytest tests -q                                     # 49 тестов без сети
```
`--llm`: `live` — настоящая модель (ключ из единого `../.env` в корне), `replay` — только записанные ответы (`mock/llm_stub`), `off` — без LLM (запасные карточки и анализ по подсказкам).
Артефакты (профили, сюжеты, оценки, кэш LLM) — в `var/`.
