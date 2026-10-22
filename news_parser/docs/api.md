# API news_parser (только чтение)

Базовый URL: `http://localhost:8000`. Все ответы — JSON, UTF-8. Даты — ISO 8601 в UTC (`2026-10-21T18:00:01Z`).
CORS открыт для всех (`*`). Авторизации нет. OpenAPI: `GET /docs`, `GET /openapi.json`.

## `GET /api/health`

```json
{"ok": true, "db": true, "version": "0.1.0"}
```

## `GET /api/stats?days=7`

```json
{
  "days": 7,
  "totals": {"articles": 1234, "last_24h": 210, "prefiltered": 600, "header_done": 400, "body_done": 300,
             "filtered_out": 250, "failed": 12, "duplicates": 40},
  "by_status": {"discovered": 10, "extracted": 5, "body_done": 300, "...": 0},
  "by_source": [{"source_id": "rbc", "name": "РБК", "count": 120}],
  "by_day": [{"day": "2026-10-21", "by_status": {"body_done": 40, "filtered_out": 12}}],
  "by_event_type": [{"code": "monetary_policy", "count": 18}],
  "by_okved_section": [{"code": "F", "count": 30}],
  "by_product": [{"code": "LOA", "count": 44}],
  "relevance_histogram": [{"bin": 0.0, "count": 3}, {"bin": 0.1, "count": 5}],
  "quality": {
    "discovery_ok_share_24h": 0.85,
    "median_delay_sec": 1800,
    "failed_extraction_share": 0.02,
    "llm_fallback_share": 0.05,
    "filtered_out_share": 0.2,
    "filter_reasons": [{"reason": "stop_rubric", "count": 30}, {"reason": "classifier", "count": 20}],
    "duplicate_share": 0.03,
    "header_quote_hit_rate": 0.97,
    "body_quote_hit_rate": 0.95,
    "cost_rub_per_body_article": 0.21,
    "tokens_per_body_article": 5200,
    "classifier_metrics": {"...": "содержимое models/relevance_metrics.json или null"}
  }
}
```

## `GET /api/sources`

```json
[{
  "id": "rbc", "name": "РБК", "description": "...", "homepage": "https://...", "type": "media", "trust": 0.8,
  "enabled": true, "poll_interval_min": 15,
  "discovery_method": "rss",
  "last_polled_at": "...", "last_ok_at": "...", "last_error": null,
  "articles_24h": 37,
  "stale": false
}]
```

`stale = true`, если успеха не было дольше `2 × poll_interval_min`.

## `GET /api/articles`

Параметры (все необязательные): `status`, `source`, `type` (тип источника, например `alfa_analytics`), `event_type`,
`okved` (секция или код), `product`, `region`, `min_relevance`, `q` (поиск по заголовку), `from`, `to` (даты),
`sort` (`published_at` | `relevance`, по умолчанию `published_at`), `page` (с 1), `page_size` (по умолчанию 50, не больше 200).

```json
{
  "total": 1234, "page": 1, "page_size": 50,
  "items": [{
    "id": 42, "source_id": "rbc", "source_name": "РБК", "source_type": "media",
    "url": "https://...", "title": "...", "description": "...", "rubric": "economics",
    "published_at": "...", "fetched_at": "...", "status": "body_done",
    "event_type": "monetary_policy", "business_relevance": 0.8,
    "okved_sections": ["F", "L"], "products_affected": ["LOA"], "regions": ["RU"],
    "direction": "risk", "summary": "...", "filter_reason": null,
    "n_facts": 7, "n_numbers": 3
  }]
}
```

## `GET /api/articles/{id}`

Элемент списка плюс:

```json
{
  "...": "все поля элемента списка",
  "published_at_source": "jsonld", "discovery_method": "rss", "extraction_method": "trafilatura",
  "prefilter_score": 0.93, "error": null, "duplicate_of": null,
  "meta_json": {}, "header": {"...": "ArticleHeader, см. SPEC §8.2"},
  "text": "полный текст", "paragraphs": ["...", "..."],
  "chunks": [{"id": 1, "idx": 0, "text": "...", "n_tokens": 420}],
  "facts": [{"id": 1, "chunk_id": 1, "chunk_idx": 0, "text": "...", "quote": "...", "kind": "fact", "confidence": 0.9,
             "start": 120, "end": 180}],
  "numbers": [{"id": 1, "chunk_id": 1, "metric": "ключевая ставка", "value": 14, "unit": "%", "date": "2026-09-11",
               "period": null, "quote": "..."}],
  "header_facts": [{"text": "...", "quote": "...", "start": 0, "end": 40}]
}
```

`start` / `end` — смещения цитаты в `text` (символы), `null`, если позицию найти не удалось. Нужны для подсветки.

## `GET /api/articles/{id}/raw`

`text/html` — сырой HTML страницы (для `alfa_analytics` — исходный Markdown, `text/markdown`). 404, если нет.

## `GET /api/llm-usage?days=7`

```json
{
  "daily_budget_rub": 200, "spent_today_rub": 35.2, "remaining_today_rub": 164.8,
  "by_day": [{"day": "2026-10-21", "calls": 120, "tokens_in": 400000, "tokens_out": 30000, "cost_rub": 35.2}],
  "by_stage": [{"stage": "header", "calls": 80, "tokens_in": 300000, "tokens_out": 20000, "cost_rub": 20.1}],
  "by_model": [{"model": "gemma-...", "model_role": "fast", "calls": 90, "cost_rub": 10.0}],
  "recent_errors": [{"ts": "...", "stage": "body", "article_id": 42, "model": "...", "error": "..."}]
}
```

## `GET /api/taxonomy`

Содержимое `config/taxonomy.yaml` как JSON (`{"event_type": {"multi": false, "values": [{"code": ..., "description": ...}]}, ...}`).
