from news_parser.robots import Robots
from news_parser.urls import canonicalize, same_site

STRIP = ["utm_*", "fbclid", "gclid", "yclid", "from", "ref", "rss"]


def test_canonicalize_strips_tracking_fragment_and_slash():
    url = "HTTPS://WWW.Example.RU/News/Item/?utm_source=x&b=2&a=1&fbclid=zz&from=main#comments"
    assert canonicalize(url, STRIP) == "https://www.example.ru/News/Item?a=1&b=2"


def test_canonicalize_keeps_root_and_default_port():
    assert canonicalize("https://example.ru:443/", STRIP) == "https://example.ru/"
    assert canonicalize("http://example.ru:8080/a/", STRIP) == "http://example.ru:8080/a"


def test_canonicalize_sorts_params():
    assert canonicalize("https://e.ru/a?z=1&y=2", STRIP) == canonicalize("https://e.ru/a?y=2&z=1", STRIP)


def test_same_site_ignores_www_and_subdomains():
    assert same_site("https://www.rbc.ru/a", "https://rbc.ru/")
    assert same_site("https://pro.rbc.ru/a", "https://www.rbc.ru/")
    assert not same_site("https://rbc.ru.evil.com/a", "https://rbc.ru/")


ROBOTS = """
User-agent: Yandex
Disallow: /

User-agent: *
Disallow: /?
Disallow: /*utm_
Disallow: /private/
Allow: /private/public$
Disallow: /*.pdf$

Sitemap: https://example.ru/sitemap.xml
"""


def test_robots_query_rule_does_not_block_whole_site():
    r = Robots.parse(ROBOTS)
    ua = "AlfaHackNewsBot/0.1"
    assert r.can_fetch(ua, "https://example.ru/finance")
    assert not r.can_fetch(ua, "https://example.ru/?page=2")
    assert not r.can_fetch(ua, "https://example.ru/doc/1?utm_source=x")


def test_robots_longest_match_and_anchor():
    r = Robots.parse(ROBOTS)
    ua = "AlfaHackNewsBot/0.1"
    assert not r.can_fetch(ua, "https://example.ru/private/x")
    assert r.can_fetch(ua, "https://example.ru/private/public")
    assert not r.can_fetch(ua, "https://example.ru/files/report.pdf")
    assert r.can_fetch(ua, "https://example.ru/files/report.pdf.html")


def test_robots_specific_agent_group_and_sitemaps():
    r = Robots.parse(ROBOTS)
    assert not r.can_fetch("YandexBot/3.0", "https://example.ru/finance")
    assert r.sitemaps == ["https://example.ru/sitemap.xml"]


def test_robots_empty_disallow_allows_everything():
    assert Robots.parse("User-agent: *\nDisallow:\n").can_fetch("x", "https://e.ru/anything")
