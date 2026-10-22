"""Загрузка аналитики Альфа-Банка (Markdown после PDF-парсера) в общий пайплайн как source.type = alfa_analytics.

Статья создаётся сразу в статусе `extracted`: дальше те же стадии filter (всегда проходит) → header → body.
Отсечка по возрасту к аналитике не применяется.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from psycopg.types.json import Jsonb

from .db import save_raw_page
from .logging_setup import get_logger
from .settings import Settings
from .textnorm import content_hash

log = get_logger(__name__)

MONTHS = {
    "январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6, "июл": 7, "август": 8,
    "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
}
EN_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

_DMY_RU = re.compile(r"\b(\d{1,2})\s+(январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]\w*|июн\w*|июл\w*|август\w*|"
                     r"сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\s+(20\d{2})", re.I)
_MY_RU = re.compile(r"\b(январ\w*|феврал\w*|март\w*|апрел\w*|ма[йя]\w*|июн\w*|июл\w*|август\w*|"
                    r"сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\s+(20\d{2})", re.I)
_FN_DMY = re.compile(r"(?<!\d)(\d{2})(\d{2})(20\d{2})(?!\d)")
_FN_DMONY = re.compile(r"(\d{1,2})(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(20\d{2})", re.I)
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_HEADING = re.compile(r"^#{1,6}\s+")
_GENERIC_HEADINGS = {"предисловие", "содержание", "оглавление", "ключевые выводы", "основные выводы"}


def _month(word: str) -> int | None:
    w = word.lower()
    for k, v in MONTHS.items():
        if k != "ма" and w.startswith(k):
            return v
    return 5 if w[:3] in ("мая", "май") else None


def parse_date(text_head: str, filename: str) -> tuple[date | None, str]:
    m = _DMY_RU.search(text_head)
    if m and _month(m.group(2)):
        try:
            return date(int(m.group(3)), _month(m.group(2)), int(m.group(1))), "text"
        except ValueError:
            pass
    m = _FN_DMY.search(filename)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), "filename"
        except ValueError:
            pass
    m = _FN_DMONY.search(filename)
    if m:
        try:
            return date(int(m.group(3)), EN_MONTHS[m.group(2).lower()], int(m.group(1))), "filename"
        except ValueError:
            pass
    m = _MY_RU.search(text_head)
    if m and _month(m.group(1)):
        return date(int(m.group(2)), _month(m.group(1)), 1), "text_month"
    return None, "unknown"


@dataclass
class AlfaDoc:
    path: Path
    title: str
    paragraphs: list[str]
    published: date | None
    published_source: str

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


def parse_markdown(path: Path, raw: str | None = None) -> AlfaDoc:
    raw = raw if raw is not None else path.read_text("utf-8")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", raw)]
    paragraphs, headings = [], []
    for b in blocks:
        if not b:
            continue
        b = _IMAGE.sub(lambda m: f"[Изображение: {m.group(1).strip()}]" if m.group(1).strip() else "", b).strip()
        lines = []
        for line in b.splitlines():
            if _HEADING.match(line):
                h = _HEADING.sub("", line).strip()
                if h:
                    headings.append((len(paragraphs), h))
                    lines.append(h)
            elif line.strip():
                lines.append(line.rstrip())
        b = "\n".join(lines).strip()
        if len(b) <= 2:          # артефакты логотипа («А»)
            continue
        paragraphs.append(b)
    useful = [(i, h) for i, h in headings[:4] if h.lower() not in _GENERIC_HEADINGS]
    title = path.stem
    if useful:
        (i0, first), rest = useful[0], useful[1:]
        title = first
        # Подзаголовок — только если идёт сразу за заголовком (иначе это уже раздел документа)
        if rest and rest[0][0] == i0 + 1 and len(rest[0][1]) >= 15 and not rest[0][1].endswith(":"):
            title = f"{first}. {rest[0][1]}"
    published, src = parse_date("\n".join(paragraphs[:8])[:2000], path.name)
    return AlfaDoc(path, title, paragraphs, published, src)


def ingest(conn, settings: Settings, paths: list[Path] | None = None, replace: bool = False) -> dict[str, int]:
    """Загрузить Markdown-файлы аналитики. Идемпотентно: по url_canonical и content_hash.

    replace=True: если файл с тем же именем уже загружен, но текст изменился (например, после новой очистки
    в bank_parser3), статья обновляется и заново проходит filter → header → body."""
    cfg = settings.cfg.alfa_analytics
    if paths is None:
        paths = []
        for d in cfg.dirs:
            paths += sorted(settings.path(d).glob(cfg.glob))
    stats = {"files": 0, "inserted": 0, "skipped": 0, "replaced": 0}
    for path in paths:
        stats["files"] += 1
        raw = path.read_text("utf-8")
        doc = parse_markdown(path, raw)
        url = f"alfa://analytics/{path.stem}"
        h = content_hash(doc.text)
        exists = conn.execute("SELECT id, content_hash FROM articles WHERE url_canonical = %s OR content_hash = %s "
                              "ORDER BY (url_canonical = %s) DESC LIMIT 1", (url, h, url)).fetchone()
        if exists and not (replace and exists["content_hash"] != h):
            stats["skipped"] += 1
            continue
        published = (datetime(doc.published.year, doc.published.month, doc.published.day, 9, tzinfo=timezone.utc)
                     if doc.published else datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc))
        raw_id = save_raw_page(conn, url, None, {"file": path.name}, raw.encode("utf-8"), "text/markdown")
        if exists:
            with conn.transaction():
                for t in ("facts", "numbers", "chunks"):
                    conn.execute(f"DELETE FROM {t} WHERE article_id = %s", (exists["id"],))
                conn.execute(
                    "UPDATE articles SET published_at = %s, raw_page_id = %s, title = %s, text = %s, paragraphs = %s, "
                    "content_hash = %s, status = 'extracted', header_json = NULL, business_relevance = NULL, "
                    "event_type = NULL, attempts = 0, error = NULL, updated_at = now() WHERE id = %s",
                    (published, raw_id, doc.title, doc.text, Jsonb(doc.paragraphs), h, exists["id"]))
            stats["replaced"] += 1
            log.info("alfa analytics replaced", stage="ingest", source=cfg.source_id, file=path.name, article=exists["id"])
            continue
        conn.execute(
            "INSERT INTO articles (source_id, url, url_canonical, discovery_method, published_at, published_at_source, "
            "fetched_at, raw_page_id, title, meta_json, text, paragraphs, extraction_method, content_hash, status) "
            "VALUES (%s, %s, %s, 'file', %s, %s, now(), %s, %s, %s, %s, %s, 'markdown', %s, 'extracted')",
            (cfg.source_id, url, url, published, f"file_{doc.published_source}" if doc.published else "unknown",
             raw_id, doc.title, Jsonb({"file": path.name}), doc.text, Jsonb(doc.paragraphs), h),
        )
        stats["inserted"] += 1
        log.info("alfa analytics ingested", stage="ingest", source=cfg.source_id, file=path.name,
                 chars=len(doc.text), published=str(doc.published), title=doc.title)
    conn.execute("UPDATE sources SET last_polled_at = now(), last_ok_at = now(), last_error = NULL WHERE id = %s",
                 (cfg.source_id,))
    return stats
