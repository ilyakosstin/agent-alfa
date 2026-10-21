from datetime import datetime, timedelta, timezone

from conftest import FakeFetcher, fixture

from news_parser.discovery import DiscoveryContext, Source, discover
from news_parser.discovery.homepage_heuristic import extract_article_links, url_template
from news_parser.discovery.rss import find_feed_links, parse_feed
from news_parser.discovery.sitemap import parse_sitemap

STRIP = ["utm_*"]


def _source(**kw) -> Source:
    return Source(id="ex", name="Example", homepage="https://example.ru/", type="media", **kw)


def test_parse_rss():
    links = parse_feed(fixture("rss.xml"), STRIP, "https://example.ru/")
    assert [l.url for l in links] == ["https://example.ru/news/2026/10/21/cb-sohranil-stavku-14",
                                      "https://example.ru/sport/123456"]
    assert links[0].title == "ЦБ сохранил ставку"
    assert links[0].rubric == "Экономика"
    assert links[0].published_at == datetime(2026, 10, 21, 7, 30, tzinfo=timezone.utc)


def test_parse_atom():
    links = parse_feed(fixture("atom.xml"), STRIP, "https://example.ru/")
    assert len(links) == 1 and links[0].rubric == "finance"
    assert links[0].published_at == datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)


def test_find_feed_links_in_homepage():
    html = '<html><head><link rel="alternate" type="application/rss+xml" href="/rss.xml"></head></html>'
    assert find_feed_links(html, "https://example.ru/") == ["https://example.ru/rss.xml"]


def test_url_template():
    assert url_template("https://e.ru/news/2026/10/21/cb-sohranil-stavku-14") == "/news/{date}/{date}/{date}/{slug}"
    assert url_template("https://e.ru/news/123456") == "/news/{id}"
    assert url_template("https://e.ru/news/123456.html") == "/news/{id}.html"
    assert url_template("https://e.ru/about") == "/about"


def test_homepage_heuristic_skips_navigation_and_foreign_links():
    links, templates = extract_article_links(fixture("homepage.html").decode(), "https://example.ru/", STRIP, 5, 10)
    urls = {l.url for l in links}
    assert len(urls) == 7
    assert all("novost-pro-ekonomiku" in u for u in urls)
    assert templates[0]["template"] == "/news/{date}/{date}/{date}/{slug}"
    assert templates[0]["count"] == 7


def test_sitemap_index_and_news():
    kind, items = parse_sitemap(fixture("sitemap_index.xml"))
    assert kind == "index" and len(items) == 2
    kind, items = parse_sitemap(fixture("sitemap_news.xml"))
    assert kind == "urlset" and items[0]["title"] == "Свежая статья"


def test_chain_falls_through_rss_to_sitemap(settings):
    fresh = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    news = fixture("sitemap_news.xml").replace(b"__FRESH__", fresh.encode())
    fetcher = FakeFetcher({
        "https://example.ru/": b"<html><body>no feeds</body></html>",
        "https://example.ru/sitemap.xml": fixture("sitemap_index.xml"),
        "https://example.ru/sitemap-news.xml": news,
    }, sitemaps=["https://example.ru/sitemap.xml"])
    src = _source()
    res = discover(src, DiscoveryContext(fetcher, settings.cfg))
    assert res.method == "sitemap"
    assert [l.url for l in res.links] == ["https://example.ru/news/fresh-article-about-rates"]   # старая отсечена
    assert src.extractor_config["discovery_method"] == "sitemap"
    assert src.extractor_config["sitemap"] == "https://example.ru/sitemap.xml"


def test_chain_starts_from_remembered_method(settings):
    fetcher = FakeFetcher({"https://example.ru/": fixture("homepage.html")})
    src = _source(extractor_config={"discovery_method": "homepage_heuristic"})
    res = discover(src, DiscoveryContext(fetcher, settings.cfg))
    assert res.method == "homepage_heuristic"
    assert fetcher.requested == ["https://example.ru/"]       # rss и sitemap не трогали


def test_chain_not_modified_is_not_failure(settings):
    fetcher = FakeFetcher({"https://example.ru/rss": 304})
    res = discover(_source(rss="https://example.ru/rss"), DiscoveryContext(fetcher, settings.cfg))
    assert res.method == "rss" and res.not_modified and res.links == []


def test_chain_total_failure(settings):
    ctx = DiscoveryContext(FakeFetcher({}), settings.cfg)
    res = discover(_source(), ctx)
    assert res.method == "none" and res.links == []
    assert ctx.tried == ["rss", "sitemap", "homepage_heuristic", "fallback"]
