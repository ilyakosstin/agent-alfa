"""Discovery ссылок на свежие статьи (SPEC §4)."""
from __future__ import annotations

from .base import DiscoveredLink, DiscoveryContext, DiscoveryHandler, DiscoveryResult, Source
from .fallback import FallbackHandler
from .homepage_heuristic import HomepageHeuristicHandler
from .rss import RssHandler
from .sitemap import SitemapHandler

HANDLERS: dict[str, type[DiscoveryHandler]] = {
    "rss": RssHandler,
    "sitemap": SitemapHandler,
    "homepage_heuristic": HomepageHeuristicHandler,
    "fallback": FallbackHandler,
}


def build_chain(names: list[str], preferred: str | None = None) -> DiscoveryHandler:
    """Цепочка из `discovery.chain`; сработавший в прошлый раз метод — первым."""
    order = list(names)
    if preferred in order and preferred != "fallback":
        order.remove(preferred)
        order.insert(0, preferred)
    handlers = [HANDLERS[n]() for n in order]
    for a, b in zip(handlers, handlers[1:]):
        a.next = b
    return handlers[0]


def discover(source: Source, ctx: DiscoveryContext) -> DiscoveryResult:
    chain = build_chain(ctx.cfg.discovery.chain, source.extractor_config.get("discovery_method"))
    result = chain.handle(source, ctx)
    if result.method != "none":
        source.extractor_config["discovery_method"] = result.method
    return result


__all__ = ["DiscoveredLink", "DiscoveryContext", "DiscoveryResult", "Source", "build_chain", "discover"]
