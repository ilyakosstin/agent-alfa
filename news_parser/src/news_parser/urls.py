"""Канонизация URL (SPEC §5)."""
from __future__ import annotations

import fnmatch
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit


def canonicalize(url: str, strip_params: list[str]) -> str:
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower() or "https"
    host = (parts.hostname or "").lower()
    if parts.port and not ((scheme == "http" and parts.port == 80) or (scheme == "https" and parts.port == 443)):
        host = f"{host}:{parts.port}"
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not any(fnmatch.fnmatchcase(k.lower(), p.lower()) for p in strip_params)
    ]
    query.sort()
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    return urlunsplit((scheme, host, path, urlencode(query), ""))


def domain(url: str) -> str:
    """Домен для сравнения: без `www.` и порта."""
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def same_site(url: str, base: str) -> bool:
    d, b = domain(url), domain(base)
    return d == b or d.endswith("." + b) or b.endswith("." + d)


def absolute(href: str, base: str) -> str | None:
    href = (href or "").strip()
    if not href or href.startswith(("javascript:", "mailto:", "tel:", "#", "data:")):
        return None
    u = urljoin(base, href)
    return u if urlsplit(u).scheme in ("http", "https") else None
