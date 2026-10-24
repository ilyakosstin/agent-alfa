"""Файловые реализации репозиториев поверх mock_data/ (SPEC §6)."""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path

import yaml

from ..schemas import (AlfaDoc, AlfaPara, AlfaTags, Article, CompanyBundle, CompanyFact, CompanyRaw, CompanyTags,
                       Counterparties, UserEntry, WebIndexItem)
from ..textnorm import Bm25Index


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


class MockNewsRepo:
    def __init__(self, data_dir: Path):
        d = data_dir / "news" / "feed"
        self._items = {a.id: a for a in (Article.model_validate_json(p.read_text(encoding="utf-8"))
                                         for p in sorted(d.glob("*.json")))}
        self._list = list(self._items.values())
        self._idx = Bm25Index([f"{a.title} {a.header.summary} {a.text}" for a in self._list])

    def all(self) -> list[Article]:
        return self._list

    def get(self, article_id: str) -> Article | None:
        return self._items.get(article_id)

    def by_event(self, event_id: str) -> list[Article]:
        return [a for a in self._list if a.event_id == event_id]

    def search(self, query: str, limit: int) -> list[tuple[Article, float]]:
        return [(self._list[i], s) for i, s in self._idx.search(query, limit)]


class MockWebSearch:
    def __init__(self, data_dir: Path):
        d = data_dir / "web"
        self._index = [WebIndexItem.model_validate(x) for x in _jsonl(d / "index.jsonl")]
        self._pages: dict[str, Article] = {}
        for it in self._index:
            f = d / "pages" / f"{it.slug}.json"
            if f.exists():
                self._pages[it.slug] = Article.model_validate_json(f.read_text(encoding="utf-8"))
        docs = [f"{it.title} {it.snippet} {self._pages[it.slug].text if it.slug in self._pages else ''}"
                for it in self._index]
        self._idx = Bm25Index(docs)

    def index(self) -> list[WebIndexItem]:
        return self._index

    def search(self, query: str, limit: int) -> list[tuple[WebIndexItem, float]]:
        return [(self._index[i], s) for i, s in self._idx.search(query, limit)]

    def page(self, slug: str) -> Article | None:
        return self._pages.get(slug)


class MockCompanyRepo:
    def __init__(self, data_dir: Path):
        self._dir = data_dir / "companies"
        self._cache: dict[str, CompanyBundle] = {}
        users = self._dir / "users.yaml"
        raw = yaml.safe_load(users.read_text(encoding="utf-8")) if users.exists() else {}
        self._users = {cid: [UserEntry.model_validate(u) for u in us] for cid, us in raw.items()}
        self._shown = _jsonl(data_dir / "history" / "shown.jsonl")

    def ids(self) -> list[str]:
        return sorted(p.name for p in self._dir.iterdir() if p.is_dir())

    def get(self, company_id: str) -> CompanyBundle | None:
        if company_id in self._cache:
            return self._cache[company_id]
        d = self._dir / company_id
        if not d.is_dir():
            return None
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        b = CompanyBundle(
            company_id=company_id, name=meta["name"],
            raw=CompanyRaw.model_validate_json((d / "raw.json").read_text(encoding="utf-8")),
            facts=[CompanyFact.model_validate(x) for x in json.loads((d / "facts.json").read_text(encoding="utf-8"))],
            narrative=(d / "narrative.md").read_text(encoding="utf-8"),
            tags=CompanyTags.model_validate_json((d / "tags.json").read_text(encoding="utf-8")),
            counterparties=Counterparties.model_validate_json((d / "counterparties.json").read_text(encoding="utf-8")),
        )
        self._cache[company_id] = b
        return b

    def users(self, company_id: str) -> list[UserEntry]:
        return self._users.get(company_id, [])

    def shown(self, company_id: str, since: datetime) -> list[dict]:
        return [x for x in self._shown if x["company_id"] == company_id
                and datetime.fromisoformat(x["shown_at"]) >= since]


class MockAlfaKB:
    def __init__(self, data_dir: Path, source: str = "mock", real_dir: Path | None = None):
        docs: list[AlfaDoc] = []
        if source in ("mock", "both"):
            docs += [AlfaDoc.model_validate_json(p.read_text(encoding="utf-8"))
                     for p in sorted((data_dir / "alfa_kb").glob("*.json"))]
        if source in ("real", "both"):
            docs += load_real_alfa(real_dir or data_dir.parent.parent / "parsing_baseline")
        self._docs = {d.doc_id: d for d in docs}
        self._paras = [(d, p) for d in docs for p in d.paragraphs]
        self._idx = Bm25Index([f"{d.title} {p.text}" for d, p in self._paras])

    def all(self) -> list[AlfaDoc]:
        return list(self._docs.values())

    def get(self, doc_id: str) -> AlfaDoc | None:
        return self._docs.get(doc_id)

    def search(self, query: str, tags: dict | None, top_k: int) -> list[dict]:
        out = []
        for i, s in self._idx.search(query, top_k * 6 if tags else top_k):
            d, p = self._paras[i]
            if tags and not _tags_ok(d, tags):
                continue
            out.append({"ref": f"alfa:{d.doc_id}#{p.id}", "doc_id": d.doc_id, "doc_title": d.title,
                        "doc_date": d.date, "text": p.text, "score": round(s, 3)})
        return out[:top_k]


def _tags_ok(d: AlfaDoc, tags: dict) -> bool:
    """Документ без тегов по оси проходит (реальные документы не размечены); с тегами — нужно пересечение."""
    for axis, want in tags.items():
        have = getattr(d.tags, axis, None)
        if have and want and not set(have) & set(want):
            return False
    return True


def load_real_alfa(directory: Path) -> list[AlfaDoc]:
    """parsing_baseline/*.md → AlfaDoc: абзацы по пустым строкам, короткие и заголовки пропускаются."""
    docs = []
    for p in sorted(directory.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        m = re.match(r"\s*(\d{1,2}\s+\w+\s+\d{4})", text)
        paras = [t.strip() for t in re.split(r"\n\s*\n", text) if len(t.strip()) >= 80 and not t.lstrip().startswith("#")]
        if paras:
            docs.append(AlfaDoc(doc_id=f"real_{p.stem}", title=p.stem, date=m.group(1) if m else "",
                                paragraphs=[AlfaPara(id=f"p{i:03d}", text=t) for i, t in enumerate(paras, 1)]))
    return docs


class MockMacroRepo:
    """Макро из mock_data/macro. Режимы — config.macro (эластичности: off | illustrative | verified; снимок: on/off)."""

    def __init__(self, data_dir: Path, elasticities: str = "illustrative", snapshot: bool = True):
        self._snap = json.loads((data_dir / "macro" / "snapshot.json").read_text(encoding="utf-8")) if snapshot else None
        self.elasticities_mode = elasticities
        self._el: list[dict] = []
        if elasticities != "off":
            name = "elasticities.csv" if elasticities == "illustrative" else "elasticities_verified.csv"
            with (data_dir / "macro" / name).open(encoding="utf-8") as f:
                self._el = list(csv.DictReader(f))

    def snapshot(self) -> dict | None:
        return self._snap

    def elasticities(self, okved_section: str) -> list[dict]:
        out = []
        for r in self._el:
            if r["okved_section"] == okved_section:
                out.append({"factor": r["factor"], "elasticity": float(r["elasticity"]),
                            "ci_low": float(r["ci_low"]), "ci_high": float(r["ci_high"]),
                            "significant": r["significant"].strip().lower() in ("1", "true")})
        return out
