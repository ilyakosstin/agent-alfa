# Third-party notices — news_parser

## Библиотеки Python (точные версии — `uv.lock`)

| Пакет | Назначение | Лицензия |
|---|---|---|
| httpx | HTTP-клиент | BSD-3-Clause |
| tenacity | ретраи | Apache-2.0 |
| feedparser | RSS / Atom | BSD-2-Clause |
| lxml, lxml-html-clean | HTML / XML | BSD-3-Clause |
| trafilatura | извлечение текста | Apache-2.0 |
| extruct | JSON-LD, OpenGraph, microdata | BSD-3-Clause |
| charset-normalizer | определение кодировки | MIT |
| python-dateutil | разбор дат | Apache-2.0 / BSD-3-Clause |
| openai | клиент OpenAI-совместимого API | Apache-2.0 |
| pydantic, pydantic-settings | валидация, настройки | MIT |
| PyYAML | конфиги | MIT |
| Jinja2 | шаблоны промптов | BSD-3-Clause |
| scikit-learn, numpy, joblib | классификатор релевантности | BSD-3-Clause |
| psycopg | драйвер PostgreSQL | LGPL-3.0 |
| FastAPI, uvicorn | API | MIT / BSD-3-Clause |
| pytest | тесты | MIT |
| sentence-transformers (опционально, `--extra local-embeddings`) | локальные эмбеддинги | Apache-2.0 |

## Сервисы и образы

| Компонент | Назначение | Лицензия |
|---|---|---|
| PostgreSQL 16 | хранилище | PostgreSQL License |
| pgvector (`pgvector/pgvector:pg16`) | векторы | PostgreSQL License |
| python:3.12-slim, uv | образ worker / api | PSF / MIT, Apache-2.0 |

## Модели

| Модель | Где используется | Источник |
|---|---|---|
| Gemma 4 26B A4B | фолбэк извлечения текста, разметка датасета релевантности, header | LLM API кейса (Приложение 3) |
| GLM-5.3-Flash | body: факты и числа | LLM API кейса (Приложение 3) |
| embedding-модель API кейса (`LLM_EMBEDDING_MODEL`) | эмбеддинги чанков и статей, если API их отдаёт | LLM API кейса |
| intfloat/multilingual-e5-small (MIT), опционально | `embeddings.provider: local` — **только после согласования с организаторами** | Hugging Face |

Внешние AI-сервисы и готовые агентные системы не используются.

## Данные

- Новостные источники (`config/sources.yaml`): Интерфакс, ТАСС, ПРАЙМ, РБК, Коммерсантъ, Ведомости, Банк России, Минфин России, Минэкономразвития, Росстат, e-disclosure.ru, Московская биржа, regulation.gov.ru. Собираются только публичные страницы с соблюдением robots.txt; тексты хранятся для анализа в рамках хакатона, права на материалы принадлежат правообладателям.
- Аналитические материалы Альфа-Банка (Приложение 2 кейса) — предоставлены организаторами.
- Клиентские данные (`../data/*.csv`) — обезличенный синтетический набор кейса; в репозиторий не коммитятся.
- `datasets/relevance/labeled.jsonl` — разметка заголовков, сделанная моделью Gemma 4 26B A4B (поле `labeled_by`); может правиться вручную.
