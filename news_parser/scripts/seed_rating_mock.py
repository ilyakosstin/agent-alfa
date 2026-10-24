"""Заливка мок-статей news_rating (mock/articles.json) в БД парсера как обработанных (body_done): демонстрация и проверка стадий
events → stories без сети и без ключей. Использование: DATABASE_URL=... python scripts/seed_rating_mock.py [--clear]"""
import hashlib
import json
import sys
from pathlib import Path

from psycopg.types.json import Jsonb

from news_parser import db
from news_parser.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT.parent / "news_rating" / "mock" / "articles.json"
HORIZON = {"operative": "immediate", "tactical": "months", "strategic": "long_term"}


def main() -> None:
    s = get_settings()
    conn = db.connect(s)
    db.migrate(conn, s)
    if "--clear" in sys.argv:
        conn.execute("UPDATE articles SET event_id = NULL")
        conn.execute("DELETE FROM events")
        conn.execute("DELETE FROM numbers")
        conn.execute("DELETE FROM facts")
        conn.execute("DELETE FROM articles WHERE discovery_method = 'file' AND url LIKE 'https://%.example.test/%'")
    arts = json.loads(MOCK.read_text("utf-8"))
    for a in arts:
        src = a["source"]
        db.upsert_source(conn, {"id": src["id"], "name": src["name"], "description": "мок", "homepage": f"https://{src['id']}.example.test",
                                "rss": None, "type": src["type"], "trust": src["trust"], "lang": "ru", "poll_interval_min": 60, "enabled": False})
    n = 0
    for a in arts:
        header = {"title": a["title"], "summary": a["summary"], "event_type": a["event_type"], "direction": "neutral",
                  "horizon": HORIZON.get(a["horizon"], "months"), "business_relevance": 0.8, "entities": a["entities"],
                  "okved_sections": [], "okved_codes": [], "regions": ["RU"], "products_affected": [], "trade_countries": [],
                  "macro_factors": [], "company_size_relevance": [], "ownership_relevance": [], "facts": []}
        row = conn.execute(
            "INSERT INTO articles (source_id, url, url_canonical, discovery_method, published_at, published_at_source, fetched_at, title, description, "
            "text, paragraphs, extraction_method, content_hash, header_json, business_relevance, event_type, status) "
            "VALUES (%s,%s,%s,'file',%s,'feed',%s,%s,%s,%s,%s,'markdown',%s,%s,0.8,%s,'body_done') ON CONFLICT (url_canonical) DO NOTHING RETURNING id",
            (a["source"]["id"], a["url"], a["url"], a["published_at"], a["published_at"], a["title"], a["description"], a["text"],
             Jsonb([a["text"]]), hashlib.sha256(a["text"].encode()).hexdigest(), Jsonb(header), a["event_type"])).fetchone()
        if not row:
            continue
        n += 1
        for f in a["facts"]:
            conn.execute("INSERT INTO facts (article_id, text, quote, kind, confidence) VALUES (%s,%s,%s,%s,%s)",
                         (row["id"], f["text"], f["quote"], f["kind"], f.get("confidence")))
        for m in a["numbers"]:
            conn.execute("INSERT INTO numbers (article_id, metric, value, unit, quote) VALUES (%s,%s,%s,%s,%s)",
                         (row["id"], m["metric"], m["value"], m.get("unit"), m.get("quote") or m["metric"]))
    print(json.dumps({"inserted": n, "total_mock": len(arts)}))


if __name__ == "__main__":
    main()
