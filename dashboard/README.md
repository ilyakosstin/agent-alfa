# $bog_agentalfa_dashboard

Админский дашборд новостного парсера (хакатон «Альфа Хак — Новостная аналитика»). Только чтение, ходит в API `news_parser` (контракт: `../news_parser/docs/api.md`).

Имя класса без дефиса: идентификатор `$bog_agent-alfa_dashboard` в JS невозможен, поэтому все классы модуля называются `$bog_agentalfa_dashboard_*`, а лежат плоско в `bog/agent-alfa/dashboard/`.

## Запуск

Дев-сервер MAM из корня `mam`:

```sh
npm start
```

Открыть `http://localhost:9080/bog/agent-alfa/dashboard/-/index.html`.

По умолчанию работают мок-данные, сгенерированные по контракту. Реальный API включается переключателем «Реальный API» внизу меню или параметрами в адресе:

```
#!data=live/api=http%3A%2F%2Flocalhost%3A8000
```

`api` — базовый URL, по умолчанию `http://localhost:8000`.

## Страницы

- `page=overview` — карточки, статьи по дням и статусам, распределения по `event_type`, `okved_sections`, `products_affected`, гистограмма `business_relevance`.
- `page=sources` — источники, строки без успеха дольше `2 × poll_interval_min` (`stale`) подсвечены.
- `page=articles` — список с фильтрами, сортировкой и пагинацией; `article=<id>` открывает статью справа.
- `page=llm` — расход по дням, стадиям, моделям, остаток бюджета, последние ошибки.

## Файлы

- `api.ts` — клиент API и переключатель мок/реальный.
- `mock.ts`, `taxonomy.ts` — детерминированный мок-сервер по контракту, копия `config/taxonomy.yaml`.
- `format.ts` — форматирование чисел, рублей, дат, построение query.
- `highlight.ts` — разбиение текста на сегменты по `start`/`end` цитат с перекрытиями.

## Тесты

```sh
curl -s -o /dev/null localhost:9080/bog/agent-alfa/dashboard/-/node.test.js && node bog/agent-alfa/dashboard/-/node.test.js
```

## Дизайн

Визуал повторяет UI-кит [core-components](https://github.com/core-ds/core-components) (`@alfalab/core-components-*`, лицензия MIT). Токены кита перенесены в `dashboard.view.css`: они переопределяют `--mol_theme_*` под палитру кита для светлой и тёмной схем, задают статусные и графические цвета, радиусы, тени и системный стек шрифтов. Стили кнопок, тегов, полей ввода, таблиц и плашек повторены по CSS кита в `*.view.css` и `*.view.css.ts`.

Проприетарные шрифты (Styrene UI, Alfa Interface Sans), логотипы и товарные знаки не используются. Атрибуция и текст лицензии — в `THIRD_PARTY_NOTICES.md`.
