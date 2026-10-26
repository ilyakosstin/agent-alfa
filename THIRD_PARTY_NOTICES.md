# Third-party notices

Сводный перечень сторонних компонентов, моделей, датасетов, сервисов и смоделированных интеграций. Подробные таблицы по модулям:
[`agent/`](agent/THIRD_PARTY_NOTICES.md), [`news_parser/`](news_parser/THIRD_PARTY_NOTICES.md), [`alfa_web/`](alfa_web/THIRD_PARTY_NOTICES.md).
Точные версии библиотек зафиксированы lock-файлами (`agent/uv.lock`, `news_parser/uv.lock`, `news_rating/uv.lock`, `rag/uv.lock`).

## Библиотеки и среда выполнения

| Область | Компоненты | Лицензии |
|---|---|---|
| Агент | pydantic-ai-slim, openai, pydantic, pydantic-settings, PyYAML, rank-bm25, httpx, psycopg, FastAPI, uvicorn | MIT, Apache-2.0, BSD, LGPL-3.0 (psycopg) |
| Рейтинг сюжетов и теги (`news_rating`) | numpy, pymorphy3 и словари `pymorphy3-dicts-ru` (словарь OpenCorpora, CC BY-SA 3.0), openai, httpx, pydantic | MIT, BSD, Apache-2.0, CC BY-SA 3.0 (словарь) |
| База знаний (`rag`) | pymorphy3, numpy, openai, pydantic, PyYAML, python-dotenv; необязательно (extra `vectors`) sentence-transformers и torch | MIT, BSD, Apache-2.0 |
| Парсер новостей (`news_parser`) | trafilatura, feedparser, lxml, extruct, scikit-learn, FastAPI, psycopg и др. — см. таблицу модуля | Apache-2.0, BSD, MIT, LGPL-3.0 |
| Фронтенд (`alfa_web`) | фреймворк $mol (MAM, зафиксирован коммитом в `agent/Dockerfile.server`), иконки Material Design Icons (через `$mol_icon`) | MIT, Apache-2.0 |
| Образы и сервисы | python:3.12-slim, node:24, uv 0.5.11, PostgreSQL 16, pgvector | PSF, MIT, PostgreSQL License |

Нейросетевые эмбеддинги и NLI-модель из сборки **убраны**: теги считаются хешированными эмбеддингами лемм, классификатор релевантности — TF-IDF. Модели
sentence-transformers (например, `intfloat/multilingual-e5-base`) остаются только необязательными extras и по умолчанию не устанавливаются.

## Модели

Только разрешённые условиями кейса LLM (Приложение 3) через OpenAI-совместимый API кейса, id задаются в `.env`: Gemma 4 26B A4B (быстрые шаги, карточки),
GLM-5.3-Flash (агент, факты и ответы), Qwen3-VL (описание графиков при подготовке PDF), DeepSeek-V4.1-Flash / Qwen (оценка качества). Без ключа система
работает на детерминированной заглушке и заранее посчитанной аналитике.

## Данные

| Что | Происхождение |
|---|---|
| Данные кейса (`data/*.csv`, PDF аналитики Альфа-Банка) | предоставлены организаторами; в репозиторий не входят |
| `agent/mock_data/companies/*` | обезличенные строки данных кейса; названия компаний вымышленные |
| `agent/mock_data/news`, `web`, `alfa_kb`, `macro` | **синтетические** тексты и показатели для тестов и eval; организации и факты вымышлены |
| `agent/seed/seed.tar.gz` | **готовая аналитика мок-компаний** (теги, оценки, быстрый анализ), посчитанная нашим пайплайном по реальной ленте новостей и аналитике кейса |
| `alfa_parser/clean/*` | очищенный Markdown аналитических материалов кейса |
| `news_parser/datasets/relevance/labeled.jsonl` | разметка «бизнес / не бизнес» по новостям, сделанная командой с помощью LLM |

## Смоделированные интеграции

Интернет-банк Альфа-Бизнеса: главная страница и меню воспроизведены по макетам организаторов, разделы-заглушки никуда не ведут, суммы и заявки на главной —
вымышленные. Вход без пароля по выбору компании и роли. Веб-поиск агента и часть лент в тестах заменены файловыми моками (`agent/src/agent/repos/mock.py`).
