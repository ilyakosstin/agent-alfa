"""FallbackHandler — фиксирует провал цепочки (SPEC §4.4)."""
from __future__ import annotations

from ..logging_setup import get_logger
from .base import DiscoveryContext, DiscoveryHandler, DiscoveryResult, Source

log = get_logger(__name__)


class FallbackHandler(DiscoveryHandler):
    name = "fallback"

    def try_discover(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult | None:
        tried = [t for t in ctx.tried if t != self.name]
        log.warning("discovery failed", stage="discovery", source=source.id, tried="[" + ",".join(tried) + "]",
                    errors="; ".join(ctx.errors[-5:]))
        return None
