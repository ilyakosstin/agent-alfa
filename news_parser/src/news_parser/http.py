"""Fetcher: robots.txt, rate limit на домен, ретраи, conditional GET, лимит размера, кодировка (SPEC §4.5)."""
from __future__ import annotations

import ipaddress
import re
import socket
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
from charset_normalizer import from_bytes
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from .logging_setup import get_logger
from .robots import Robots
from .settings import HttpCfg

log = get_logger(__name__)

_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.I)


@dataclass
class Response:
    url: str                       # итоговый URL после редиректов
    status_code: int
    headers: dict[str, str]
    content: bytes
    not_modified: bool = False
    text: str = field(default="", repr=False)


class FetchError(Exception):
    pass


class RobotsDisallowed(FetchError):
    pass


class BlockedAddress(FetchError):
    pass


def ensure_public(url: str) -> None:
    """Запрещает запросы на localhost, частные, link-local и служебные адреса (SSRF через /api/v1/parse)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise BlockedAddress(f"unsupported url {url}")
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise FetchError(f"dns: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_multicast:
            raise BlockedAddress(f"blocked non-public address {ip} for {parts.hostname}")


class _Retryable(Exception):
    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.retry_after = retry_after


def decode(content: bytes, content_type: str | None) -> str:
    """Кодировка: заголовок → <meta charset> → charset-normalizer."""
    candidates = []
    if content_type and "charset=" in content_type.lower():
        candidates.append(content_type.lower().split("charset=")[-1].split(";")[0].strip(" \"'"))
    m = _META_CHARSET.search(content[:4096])
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))
    for enc in candidates:
        try:
            return content.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    best = from_bytes(content).best()
    return str(best) if best else content.decode("utf-8", "replace")


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except Exception:
            return None


class Fetcher:
    def __init__(self, cfg: HttpCfg, client: httpx.Client | None = None):
        self.cfg = cfg
        self.client = client or httpx.Client(
            headers={"User-Agent": cfg.user_agent, "Accept-Language": "ru,en;q=0.8"},
            timeout=httpx.Timeout(cfg.read_timeout_sec, connect=cfg.connect_timeout_sec),
            follow_redirects=True,
            event_hooks={"request": [lambda req: ensure_public(str(req.url))]} if cfg.block_private_networks else {},
        )
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, tuple[float, Robots | None]] = {}
        self._cooldown: dict[str, float] = {}     # host → monotonic-время, до которого хост не трогаем
        self.sleep = time.sleep

    # --- политика обхода ---

    def _interval(self, host: str) -> float:
        h = host.split(":")[0].lower()
        for dom, sec in self.cfg.domain_intervals_sec.items():
            if h == dom or h.endswith("." + dom):
                return sec
        return self.cfg.min_interval_per_domain_sec

    def _wait_turn(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            delay = self._interval(host) - (time.monotonic() - last)
            if delay > 0:
                self.sleep(delay)
        self._last_request[host] = time.monotonic()

    def robots(self, url: str) -> Robots | None:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        cached = self._robots.get(base)
        if cached and time.monotonic() - cached[0] < self.cfg.robots_cache_ttl_min * 60:
            return cached[1]
        rp: Robots | None = None              # нет robots.txt (4xx) — разрешено всё
        try:
            resp = self._get(base + "/robots.txt", {})
            if resp.status_code == 200:
                rp = Robots.parse(resp.text)
        except FetchError as e:
            log.info("robots.txt unavailable", url=base, error=str(e))
        self._robots[base] = (time.monotonic(), rp)
        return rp

    def allowed(self, url: str) -> bool:
        rp = self.robots(url)
        return rp is None or rp.can_fetch(self.cfg.user_agent, url)

    def sitemaps_from_robots(self, url: str) -> list[str]:
        rp = self.robots(url)
        return list(rp.sitemaps) if rp else []

    # --- запросы ---

    def get(self, url: str, cache: dict | None = None) -> Response:
        """GET с проверкой robots. `cache` — словарь {etag, last_modified} для conditional GET; обновляется на месте."""
        if not self.allowed(url):
            log.info("skipped by robots", url=url)
            raise RobotsDisallowed(url)
        headers = {}
        if cache is not None:
            if cache.get("etag"):
                headers["If-None-Match"] = cache["etag"]
            if cache.get("last_modified"):
                headers["If-Modified-Since"] = cache["last_modified"]
        resp = self._get(url, headers)
        if cache is not None and resp.status_code == 200:
            cache.pop("etag", None)
            cache.pop("last_modified", None)
            if resp.headers.get("etag"):
                cache["etag"] = resp.headers["etag"]
            if resp.headers.get("last-modified"):
                cache["last_modified"] = resp.headers["last-modified"]
        return resp

    def _get(self, url: str, headers: dict[str, str]) -> Response:
        host = urlsplit(url).netloc
        until = self._cooldown.get(host)
        if until is not None and time.monotonic() < until:
            raise FetchError(f"host {host} is cooling down after failures")

        @retry(
            retry=retry_if_exception(lambda e: isinstance(e, _Retryable)),
            stop=stop_after_attempt(self.cfg.max_retries + 1),
            wait=self._wait,
            reraise=True,
        )
        def attempt() -> Response:
            self._wait_turn(host)
            limit = int(self.cfg.max_response_mb * 1024 * 1024)
            try:
                with self.client.stream("GET", url, headers=headers) as r:
                    if r.status_code == 429 or r.status_code >= 500:
                        raise _Retryable(f"http {r.status_code}", _retry_after(r.headers.get("retry-after")))
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > limit:
                            raise FetchError(f"response too large > {self.cfg.max_response_mb} MB")
                        chunks.append(chunk)
                    content = b"".join(chunks)
                    hdrs = {k.lower(): v for k, v in r.headers.items()}
                    resp = Response(str(r.url), r.status_code, hdrs, content, not_modified=r.status_code == 304)
                    if r.status_code != 304:
                        resp.text = decode(content, hdrs.get("content-type"))
                    return resp
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise _Retryable(f"{type(e).__name__}: {e}") from e

        try:
            resp = attempt()
        except _Retryable as e:
            self._cool(host, str(e))
            raise FetchError(str(e)) from e
        if resp.status_code in (403, 429):    # антибот — не долбим хост
            self._cool(host, f"http {resp.status_code}")
        return resp

    def _cool(self, host: str, reason: str) -> None:
        self._cooldown[host] = time.monotonic() + self.cfg.host_cooldown_min * 60
        log.warning("host cooldown", host=host, minutes=self.cfg.host_cooldown_min, reason=reason)

    def _wait(self, retry_state) -> float:
        exc = retry_state.outcome.exception() if retry_state.outcome else None
        if isinstance(exc, _Retryable) and exc.retry_after is not None:
            return min(exc.retry_after, 120.0)
        return wait_exponential(multiplier=1, min=1, max=30)(retry_state)

    def close(self) -> None:
        self.client.close()
