from datetime import datetime, timezone

from conftest import fixture

from news_parser.extraction import (Metadata, choose_published_at, extract_metadata, extract_text, fallback_overlap,
                                    is_junk, page_text_norm)
from news_parser.settings import ExtractionCfg
from news_parser.textnorm import content_hash, find_span, normalize, quote_in

URL = "https://example.ru/news/cb-rate?utm_source=x"


def test_metadata_jsonld_wins_over_og():
    md = extract_metadata(fixture("article.html").decode(), URL)
    assert md.title == "ЦБ сохранил ключевую ставку на уровне 14%"
    assert md.date_published == datetime(2026, 10, 21, 10, 30, tzinfo=timezone.utc)
    assert md.date_published_source == "jsonld"
    assert md.section == "Экономика"
    assert md.canonical == "https://example.ru/news/cb-rate"


def test_extract_text_paragraphs():
    ex = extract_text(fixture("article.html").decode(), URL)
    assert len(ex.paragraphs) >= 7
    assert all("Банк России" in p for p in ex.paragraphs if p.startswith("Абзац"))
    assert "© Пример" not in ex.text


def test_date_priority():
    jsonld = datetime(2026, 10, 21, tzinfo=timezone.utc)
    traf = datetime(2026, 10, 20, tzinfo=timezone.utc)
    feed = datetime(2026, 10, 19, tzinfo=timezone.utc)
    assert choose_published_at(Metadata(date_published=jsonld, date_published_source="jsonld"), traf, feed) == (jsonld, "jsonld")
    assert choose_published_at(Metadata(date_published=jsonld, date_published_source="og"), traf, feed) == (jsonld, "og")
    assert choose_published_at(Metadata(), traf, feed) == (traf, "trafilatura")
    assert choose_published_at(Metadata(), None, feed) == (feed, "feed")
    assert choose_published_at(Metadata(), None, None) == (None, "unknown")


def test_content_hash_ignores_whitespace_case_punctuation():
    assert content_hash("ЦБ  сохранил\nставку, 14%!") == content_hash("цб сохранил ставку 14")
    assert content_hash("Ёлка") == content_hash("елка")
    assert content_hash("a") != content_hash("b")


def test_is_junk():
    cfg = ExtractionCfg()
    assert is_junk([], cfg)
    assert is_junk(["коротко"] * 3, cfg)
    assert not is_junk(["Длинный абзац текста. " * 10] * 3, cfg)
    assert is_junk(["Длинный абзац текста. " * 30] + ["меню"] * 5, cfg)   # доля мусорных > 0.6


def test_fallback_rejects_invented_paragraph():
    page = page_text_norm(fixture("article.html").decode())
    real = ["Абзац номер 1: Банк России сохранил ключевую ставку на уровне 14% годовых, отметив устойчивое "
            "инфляционное давление и высокий спрос в экономике."]
    assert fallback_overlap(real, page) == 1.0
    invented = real + ["Глава ЦБ пообещал снизить ставку до нуля уже завтра."]
    assert fallback_overlap(invented, page) < 0.9


def test_quote_helpers():
    text = "Банк России сохранил ключевую ставку на уровне 14,0% годовых. Это первая пауза."
    assert quote_in("сохранил ключевую ставку на уровне 14,0%", normalize(text))
    assert not quote_in("снизил ставку", normalize(text))
    start, end = find_span("ставку на уровне 14,0 %", text)
    assert text[start:end] == "ставку на уровне 14,0"
    assert find_span("нет такого", text) is None
