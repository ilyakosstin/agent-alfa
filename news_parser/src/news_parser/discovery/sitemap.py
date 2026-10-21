"""SitemapHandler (SPEC §4.2)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from dateutil import parser as dateparser
from lxml import etree

from ..http import FetchError
from ..urls import absolute, canonicalize
from .base import DiscoveredLink, DiscoveryContext, DiscoveryHandler, DiscoveryResult, Source


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = dateparser.parse(s.strip())
    except (ValueError, OverflowError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_sitemap(content: bytes) -> tuple[str, list[dict]]:
    """→ ("index", [{loc, lastmod}]) | ("urlset", [{loc, date, title}])."""
    root = etree.fromstring(content, parser=etree.XMLParser(recover=True, resolve_entities=False, no_network=True))
    if root is None:
        return "urlset", []
    kind = "index" if _local(root.tag) == "sitemapindex" else "urlset"
    items = []
    for node in root:
        if not isinstance(node.tag, str):
            continue
        rec: dict = {}
        for el in node.iter():
            if not isinstance(el.tag, str):
                continue
            name = _local(el.tag)
            text = (el.text or "").strip()
            if name == "loc" and "loc" not in rec:
                rec["loc"] = text
            elif name == "lastmod":
                rec["lastmod"] = text
            elif name == "publication_date":
                rec["publication_date"] = text
            elif name == "title":
                rec["title"] = text
        if rec.get("loc"):
            items.append(rec)
    return kind, items


class SitemapHandler(DiscoveryHandler):
    name = "sitemap"

    def try_discover(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult | None:
        dcfg = ctx.cfg.discovery
        known = source.extractor_config.get("sitemap")
        candidates = [known] if known else []
        if not known:
            candidates += ctx.fetcher.sitemaps_from_robots(source.homepage)
            candidates += [absolute(p, source.homepage) for p in dcfg.sitemap_candidate_paths]
        cutoff = datetime.now(timezone.utc) - timedelta(days=ctx.cfg.pipeline.max_article_age_days)
        seen = set()
        for url in filter(None, candidates):
            if url in seen:
                continue
            seen.add(url)
            links = self._collect(url, source, ctx, cutoff)
            if links:
                source.extractor_config["sitemap"] = url
                links.sort(key=lambda l: l.published_at or cutoff, reverse=True)
                return DiscoveryResult("sitemap", links[: dcfg.max_links_per_source])
        return None

    def _collect(self, url: str, source: Source, ctx: DiscoveryContext, cutoff: datetime) -> list[DiscoveredLink]:
        try:
            resp = ctx.fetcher.get(url)
        except FetchError as e:
            ctx.errors.append(f"sitemap: {url} {e}")
            return []
        if resp.status_code != 200 or not resp.content.lstrip().startswith(b"<"):
            return []
        kind, items = parse_sitemap(resp.content)
        if kind == "index":
            news = [i for i in items if "news" in i["loc"].lower()]
            if not news:
                news = sorted(items, key=lambda i: i.get("lastmod") or "", reverse=True)
            out: list[DiscoveredLink] = []
            for child in news[: ctx.cfg.discovery.sitemap_max_children]:
                out += self._collect(child["loc"], source, ctx, cutoff)
            return out
        links = []
        for i in items:
            date = _parse_date(i.get("publication_date") or i.get("lastmod"))
            if date is not None and date < cutoff:
                continue
            links.append(DiscoveredLink(canonicalize(i["loc"], ctx.cfg.urls.strip_params), i.get("title"), date, None))
        return links
