"""Загрузка документов (blocks.jsonl после bank_parser3) и чанкинг по секциям."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from .text import n_tokens

MONTHS = {"январ": 1, "феврал": 2, "март": 3, "апрел": 4, "мая": 5, "май": 5, "июн": 6, "июл": 7, "август": 8,
          "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12}
_DMY = re.compile(r"\b(\d{1,2})\s+([а-я]+)\s+(20\d{2})", re.I)
_FN = re.compile(r"(?<!\d)(\d{2})(\d{2})(20\d{2})(?!\d)")
CAPTION = re.compile(r"^(Рис\.?|Рисунок|Таблица|График|Диаграмма|Динамика)\b", re.I)


@dataclass
class Block:
    kind: str                 # heading | text | list | table | image
    text: str
    page: int | None
    headings: list[str]


@dataclass
class Document:
    doc_id: str
    title: str
    date: str | None
    blocks: list[Block]
    source_file: str


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    doc_date: str | None
    idx: int
    text: str
    headings: list[str]
    pages: list[int]
    kinds: list[str]
    markup: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def hash(self) -> str:
        return hashlib.sha1(self.text.encode("utf-8")).hexdigest()[:16]

    def cite(self) -> str:
        pages = f", с. {self.pages[0]}" if len(self.pages) == 1 else (f", с. {self.pages[0]}–{self.pages[-1]}" if self.pages else "")
        return f"{self.doc_title} ({self.doc_date or 'без даты'}{pages})"


def _month(word: str) -> int | None:
    w = word.lower()
    for k, v in MONTHS.items():
        if w.startswith(k):
            return v
    return None


def doc_date(blocks: list[Block], filename: str) -> str | None:
    head = " ".join(b.text for b in blocks[:6])
    m = _DMY.search(head)
    if m and _month(m.group(2)):
        try:
            return date(int(m.group(3)), _month(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    m = _FN.search(filename)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    return None


def load_documents(blocks_dir: Path) -> list[Document]:
    docs = []
    for path in sorted(blocks_dir.glob("*.blocks.jsonl")):
        blocks = [Block(**json.loads(line)) for line in path.read_text("utf-8").splitlines() if line.strip()]
        doc_id = path.name.removesuffix(".blocks.jsonl")
        titles = [b.text.lstrip("#").strip() for b in blocks[:8] if b.kind == "heading"]
        docs.append(Document(doc_id, titles[0] if titles else doc_id, doc_date(blocks, path.name), blocks, path.name))
    return docs


def _split_long(text: str, max_tokens: int, sep: str) -> list[str]:
    parts, cur = [], ""
    for piece in text.split(sep):
        if cur and n_tokens(cur + sep + piece) > max_tokens:
            parts.append(cur)
            cur = piece
        else:
            cur = f"{cur}{sep}{piece}" if cur else piece
    if cur:
        parts.append(cur)
    return parts


def chunk_document(doc: Document, max_tokens: int = 380, min_tokens: int = 80, table_max_tokens: int = 900) -> list[Chunk]:
    """Чанки внутри одной секции (одинаковый путь заголовков); таблица и график — отдельными чанками
    вместе с ближайшей подписью; в начало текста чанка добавляется путь заголовков (контекст для поиска и LLM)."""
    chunks: list[Chunk] = []
    cur: list[Block] = []

    def emit(blocks: list[Block], text: str | None = None) -> None:
        if not blocks:
            return
        body = text if text is not None else "\n\n".join(b.text for b in blocks if b.kind != "heading")
        if not body.strip():
            return
        hs = blocks[-1].headings
        pages = sorted({b.page for b in blocks if b.page})
        cid = f"{doc.doc_id}#{len(chunks)}"
        head = " / ".join(hs)
        full = f"[{head}]\n{body}" if head else body
        chunks.append(Chunk(cid, doc.doc_id, doc.title, doc.date, len(chunks), full, hs, pages,
                            sorted({b.kind for b in blocks})))

    def flush() -> None:
        nonlocal cur
        emit(cur)
        cur = []

    for b in doc.blocks:
        if b.kind == "heading":
            # маленький хвост секции не отрываем от неё; новая секция — новый чанк
            flush()
            continue
        if b.kind in ("table", "image"):
            caption = [c for c in cur[-1:] if c.kind == "text" and (CAPTION.match(c.text) or n_tokens(c.text) < 25)]
            if caption:
                cur = cur[:-1]
            flush()
            if b.kind == "table" and n_tokens(b.text) > table_max_tokens:
                lines = b.text.split("\n")
                header = "\n".join(lines[:2])
                for part in _split_long("\n".join(lines[2:]), table_max_tokens, "\n"):
                    emit([*caption, b], "\n\n".join([*(c.text for c in caption), header + "\n" + part]))
            else:
                emit([*caption, b])
            continue
        if cur and cur[-1].headings != b.headings:
            flush()
        if cur and n_tokens("\n\n".join(x.text for x in cur) + b.text) > max_tokens:
            flush()
        if n_tokens(b.text) > max_tokens:
            for part in _split_long(b.text, max_tokens, ". "):
                emit([Block(b.kind, part, b.page, b.headings)])
            continue
        cur.append(b)
    flush()

    # Склеить слишком маленькие соседние текстовые чанки одной секции
    merged: list[Chunk] = []
    for c in chunks:
        p = merged[-1] if merged else None
        if (p and c.kinds == ["text"] and p.kinds == ["text"] and p.headings == c.headings
                and n_tokens(p.text) < min_tokens and n_tokens(p.text + c.text) <= max_tokens):
            body = c.text.split("\n", 1)[1] if c.text.startswith("[") and "\n" in c.text else c.text
            p.text = p.text + "\n\n" + body
            p.pages = sorted(set(p.pages) | set(c.pages))
            continue
        merged.append(c)
    for i, c in enumerate(merged):
        c.idx = i
        c.chunk_id = f"{doc.doc_id}#{i}"
    return merged
