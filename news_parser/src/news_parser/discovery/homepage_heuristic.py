"""HomepageHeuristicHandler — ссылки на статьи по шаблонам URL, без LLM (SPEC §4.3)."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from urllib.parse import urlsplit

from lxml import html as lhtml

from ..http import FetchError
from ..urls import absolute, canonicalize, same_site
from .base import DiscoveredLink, DiscoveryContext, DiscoveryHandler, DiscoveryResult, Source

NAV_TAGS = {"nav", "header", "footer", "aside"}
NAV_ATTR = re.compile(r"menu|nav|footer|header|breadcrumb|tags|social", re.I)
_YEAR = re.compile(r"^\d{4}$")
_DATE_SEG = re.compile(r"^(\d{2}|\d{8}|\d{4}-\d{2}-\d{2})$")
_NUM = re.compile(r"^\d{4,}$")


def segment_kind(seg: str) -> str:
    if _YEAR.match(seg) and 1990 <= int(seg) <= datetime.now().year + 1:
        return "{date}"
    if _DATE_SEG.match(seg):
        return "{date}"
    if _NUM.match(seg):
        return "{id}"
    if seg.count("-") + seg.count("_") >= 3 or len(seg) >= 25:
        return "{slug}"
    return seg


def url_template(url: str) -> str:
    segs = [s for s in urlsplit(url).path.split("/") if s]
    # Расширение у последнего сегмента не влияет на шаблон: /news/123456.html → /news/{id}
    if segs and "." in segs[-1]:
        stem, _, ext = segs[-1].rpartition(".")
        segs[-1] = segment_kind(stem) + "." + ext if stem else segs[-1]
        return "/" + "/".join([segment_kind(s) for s in segs[:-1]] + [segs[-1]])
    return "/" + "/".join(segment_kind(s) for s in segs)


def _in_navigation(el) -> bool:
    for anc in el.iterancestors():
        if not isinstance(anc.tag, str):
            continue
        if anc.tag.lower() in NAV_TAGS:
            return True
        if NAV_ATTR.search((anc.get("class") or "") + " " + (anc.get("id") or "")):
            return True
    return False


def extract_article_links(page_html: str, base_url: str, strip_params: list[str], min_group: int,
                          min_score: float) -> tuple[list[DiscoveredLink], list[dict]]:
    doc = lhtml.fromstring(page_html)
    found: dict[str, str | None] = {}
    for a in doc.xpath("//a[@href]"):
        url = absolute(a.get("href"), base_url)
        if not url or not same_site(url, base_url) or _in_navigation(a):
            continue
        url = canonicalize(url, strip_params)
        title = " ".join(a.text_content().split()) or None
        if url not in found or (title and len(title) > len(found[url] or "")):
            found[url] = title
    groups: dict[str, list[str]] = defaultdict(list)
    for url in found:
        groups[url_template(url)].append(url)
    links, templates = [], []
    for tpl, urls in groups.items():
        has_date = "{date}" in tpl
        has_slug_or_id = "{slug}" in tpl or "{id}" in tpl
        if not (has_date or has_slug_or_id) or len(urls) < min_group:
            continue
        score = len(urls) * (1 + has_date + has_slug_or_id)
        if score < min_score:
            continue
        templates.append({"template": tpl, "count": len(urls), "score": score})
        links += [DiscoveredLink(u, found[u], None, None) for u in urls]
    templates.sort(key=lambda t: -t["score"])
    return links, templates


class HomepageHeuristicHandler(DiscoveryHandler):
    name = "homepage_heuristic"

    def try_discover(self, source: Source, ctx: DiscoveryContext) -> DiscoveryResult | None:
        try:
            page = ctx.fetcher.get(source.homepage)
        except FetchError as e:
            ctx.errors.append(f"homepage_heuristic: {e}")
            return None
        if page.status_code != 200 or not page.text:
            return None
        d = ctx.cfg.discovery
        links, templates = extract_article_links(page.text, page.url, ctx.cfg.urls.strip_params,
                                                 d.heuristic_min_group_size, d.heuristic_min_score)
        if templates:
            source.extractor_config["url_templates"] = templates
        return DiscoveryResult("homepage_heuristic", links[: d.max_links_per_source]) if links else None
