"""RssHandler (SPEC §4.1)."""
from __future__ import annotations

from datetime import datetime, timezone

import feedparser
from lxml import html as lhtml

from ..http import FetchError
from ..urls import absolute, canonicalize
from .base import DiscoveredLink, DiscoveryContext, DiscoveryHandler, DiscoveryResult, Source

FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/feed+json")


def parse_feed(content: bytes | str, strip_params: list[str], base_url: str) -> list[DiscoveredLink]:
    feed = feedparser.parse(content)
    links = []
    for e in feed.entries:
        url = absolute(e.get("link") or "", base_url)
        if not url:
            continue
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = datetime(*ts[:6], tzinfo=timezone.utc) if ts else None
        rubric = None
        if e.get("tags"):
            rubric = e.tags[0].get("term")
        elif e.get("category"):
            rubric = e.get("category")
        title = (e.get("title") or "").strip() or None
        links.append(DiscoveredLink(canonicalize(url, strip_params), title, published, rubric))
    return links


def find_feed_links(page_html: str, base_url: str) -> list[str]:
    try:
        doc = lhtml.fromstring(page_html)
    except Exception:
        return []
    out = []
    for el in doc.xpath("//link[@rel='alternate']"):
        if (el.get("type") or "").lower() in FEED_TYPES:
            u = absolute(el.get("href") or "", base_url)
            if u and u not in out:
                out.append(u)
    return out


class RssHandler(DiscoveryHandler):
    name = "rss"

    def try_discover(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult | None:
        candidates = []
        known = source.rss or source.extractor_config.get("rss")
        if known:
            candidates.append(known)
        else:
            try:
                page = ctx.fetcher.get(source.homepage)
                candidates += find_feed_links(page.text, page.url)
            except FetchError as e:
                ctx.errors.append(f"rss: homepage {e}")
            candidates += [absolute(p, source.homepage) for p in ctx.cfg.discovery.rss_candidate_paths]
        for url in filter(None, candidates):
            try:
                resp = ctx.fetcher.get(url, ctx.cache_for(source, url))
            except FetchError as e:
                ctx.errors.append(f"rss: {url} {e}")
                continue
            if resp.not_modified:
                source.extractor_config["rss"] = url
                return DiscoveryResult("rss", [], not_modified=True)
            if resp.status_code != 200:
                continue
            links = parse_feed(resp.content, ctx.cfg.urls.strip_params, resp.url)
            if links:
                source.extractor_config["rss"] = url
                return DiscoveryResult("rss", links[: ctx.cfg.discovery.max_links_per_source])
        return None
