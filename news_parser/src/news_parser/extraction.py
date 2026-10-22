"""Извлечение текста, метаданных и даты публикации из HTML без LLM (SPEC §6)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import extruct
import trafilatura
from dateutil import parser as dateparser
from lxml import etree
from lxml import html as lhtml

from .settings import ExtractionCfg
from .textnorm import normalize
from .urls import absolute, same_site

ARTICLE_TYPES = {"NewsArticle", "Article", "ReportageNewsArticle", "AnalysisNewsArticle", "BlogPosting", "Report"}


@dataclass
class Metadata:
    title: str | None = None
    description: str | None = None
    date_published: datetime | None = None
    date_published_source: str | None = None   # jsonld | og
    date_modified: datetime | None = None
    section: str | None = None
    keywords: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    canonical: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Extracted:
    title: str | None
    paragraphs: list[str]
    trafilatura_date: datetime | None

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


def parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, list):
        value = value[0]
    try:
        d = dateparser.parse(str(value).strip())
    except (ValueError, OverflowError, TypeError):
        return None
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)   # без зоны — считаем UTC
    return d.astimezone(timezone.utc)


def _as_list(v: Any) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _names(v: Any) -> list[str]:
    out = []
    for x in _as_list(v):
        if isinstance(x, dict):
            x = x.get("name")
        if isinstance(x, str) and x.strip():
            out.append(x.strip())
    return out


def _walk_jsonld(items: list) -> list[dict]:
    out = []
    for it in items:
        if isinstance(it, dict):
            if "@graph" in it:
                out += _walk_jsonld(_as_list(it["@graph"]))
            out.append(it)
        elif isinstance(it, list):
            out += _walk_jsonld(it)
    return out


def extract_metadata(page_html: str, url: str) -> Metadata:
    md = Metadata()
    try:
        data = extruct.extract(page_html, base_url=url, syntaxes=["json-ld", "opengraph", "microdata"], uniform=True,
                               errors="ignore")
    except Exception:
        data = {}
    md.raw = {k: v for k, v in data.items() if v}

    for item in _walk_jsonld(data.get("json-ld") or []) + list(data.get("microdata") or []):
        types = {t.rsplit("/", 1)[-1] for t in _as_list(item.get("@type")) if isinstance(t, str)}
        if not types & ARTICLE_TYPES:
            continue
        md.title = md.title or (item.get("headline") or None)
        md.description = md.description or (item.get("description") or None)
        if md.date_published is None:
            md.date_published = parse_dt(item.get("datePublished"))
            if md.date_published:
                md.date_published_source = "jsonld"
        md.date_modified = md.date_modified or parse_dt(item.get("dateModified"))
        md.section = md.section or (_names(item.get("articleSection")) or [None])[0]
        kw = item.get("keywords")
        if kw and not md.keywords:
            md.keywords = [k.strip() for k in kw.split(",")] if isinstance(kw, str) else _names(kw)
        md.authors = md.authors or _names(item.get("author"))

    for og in data.get("opengraph") or []:
        md.title = md.title or og.get("og:title")
        md.description = md.description or og.get("og:description")
        if md.date_published is None:
            md.date_published = parse_dt(og.get("article:published_time"))
            if md.date_published:
                md.date_published_source = "og"
        md.section = md.section or og.get("article:section")

    try:
        doc = lhtml.fromstring(page_html)
        for el in doc.xpath("//link[@rel='canonical']/@href")[:1]:
            u = absolute(el, url)
            if u and same_site(u, url):
                md.canonical = u
        if not md.title:
            t = doc.xpath("//title/text()")
            md.title = t[0].strip() if t else None
    except Exception:
        pass
    if isinstance(md.title, str):
        md.title = " ".join(md.title.split()) or None
    return md


def _xml_paragraphs(xml: str) -> list[str]:
    root = etree.fromstring(xml.encode("utf-8"), parser=etree.XMLParser(recover=True))
    if root is None:
        return []
    main = root.find(".//main")
    main = main if main is not None else root
    paras = []
    for el in main:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag == "list":
            items = [" ".join("".join(li.itertext()).split()) for li in el.iter("item")]
            text = "\n".join("• " + i for i in items if i)
        elif tag == "table":
            rows = []
            for row in el.iter("row"):
                cells = [" ".join("".join(c.itertext()).split()) for c in row.iter("cell")]
                rows.append(" | ".join(cells))
            text = "\n".join(r for r in rows if r.strip(" |"))
        else:
            text = " ".join("".join(el.itertext()).split())
        if text:
            paras.append(text)
    return paras


def extract_text(page_html: str, url: str) -> Extracted:
    xml = trafilatura.extract(page_html, url=url, output_format="xml", include_comments=False, include_tables=True,
                              with_metadata=True, favor_recall=True)
    if not xml:
        return Extracted(None, [], None)
    paras = _xml_paragraphs(xml)
    root = etree.fromstring(xml.encode("utf-8"), parser=etree.XMLParser(recover=True))
    title = root.get("title") if root is not None else None
    date = parse_dt(root.get("date")) if root is not None else None
    return Extracted(title, paras, date)


def is_junk(paragraphs: list[str], cfg: ExtractionCfg) -> bool:
    text_len = sum(len(p) for p in paragraphs) + 2 * max(0, len(paragraphs) - 1)
    if text_len < cfg.min_text_chars:
        return True
    short = sum(1 for p in paragraphs if len(p) < cfg.junk_paragraph_chars)
    return short / len(paragraphs) > cfg.junk_paragraph_share


def choose_published_at(md: Metadata, traf_date: datetime | None, feed_date: datetime | None) -> tuple[datetime | None, str]:
    """Приоритет: JSON-LD → OG → trafilatura → лента/sitemap (SPEC §6.4)."""
    if md.date_published:
        return md.date_published, md.date_published_source or "jsonld"
    if traf_date:
        return traf_date, "trafilatura"
    if feed_date:
        return feed_date, "feed"
    return None, "unknown"


# --- подготовка HTML для LLM-фолбэка ---------------------------------------

_STRIP_TAGS = ("script", "style", "nav", "footer", "svg", "noscript", "iframe", "form", "header", "aside")


def clean_html_for_llm(page_html: str, max_chars: int) -> str:
    doc = lhtml.fromstring(page_html)
    for el in doc.xpath("|".join(f"//{t}" for t in _STRIP_TAGS)):
        el.drop_tree()
    for el in doc.iter():
        if isinstance(el.tag, str):
            el.attrib.clear()
    body = doc.find("body")
    out = lhtml.tostring(body if body is not None else doc, encoding="unicode")
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"<(div|span)>\s*</\1>", "", out)
    return out[:max_chars]


def page_text_norm(page_html: str) -> str:
    """Весь видимый текст страницы (после normalize) — для проверки ответа фолбэка на галлюцинации."""
    try:
        doc = lhtml.fromstring(page_html)
        for el in doc.xpath("//script|//style|//noscript"):
            el.drop_tree()
        return normalize(doc.text_content())
    except Exception:
        return normalize(page_html)


def fallback_overlap(paragraphs: list[str], page_norm: str) -> float:
    paras = [p for p in paragraphs if normalize(p)]
    if not paras:
        return 0.0
    return sum(1 for p in paras if normalize(p) in page_norm) / len(paras)
