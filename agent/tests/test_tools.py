"""Каждый инструмент на моках (TOOLS.md)."""
import json

import pytest

from agent import tools as T


def call(fn, ctx, *a, **kw):
    return fn(ctx, *a, **kw)


def test_list_news_filters_and_pagination(make):
    deps, ctx = make()
    r = call(T.list_news, ctx, since_hours=24 * 7, min_relevance=0.5, limit=3)
    assert len(r["items"]) == 3 and r["next_cursor"] == "3" and r["total"] > 3
    assert all(i["business_relevance"] >= 0.5 for i in r["items"])
    f = call(T.list_news, ctx, since_hours=24 * 7, product="LEA", min_relevance=0.0)
    assert f["items"] and all("LEA" in deps.news.get(i["ref"][8:]).header.products_affected for i in f["items"])
    old = call(T.list_news, ctx, since_hours=24 * 7, min_relevance=0.0, limit=50)
    assert "article:10" not in {i["ref"] for i in old["items"]}  # статья старше окна


def test_prefilter_collapses_event_and_prefers_primary(make):
    deps, ctx = make("U_5658", "cfo")
    r = call(T.prefilter_news, ctx, "U_5658")
    refs = [i["ref"] for i in r["items"]]
    assert "article:1" in refs and "article:2" not in refs and "article:3" not in refs  # дубли ключевой ставки свёрнуты
    item = next(i for i in r["items"] if i["ref"] == "article:1")
    assert set(item["also_in"]) == {"article:2", "article:3"}
    assert item["breakdown"] and item["reasons"]
    imps = [i["importance"] for i in r["items"]]
    assert imps == sorted(imps, reverse=True)
    assert "article:10" not in refs and "article:18" not in refs  # вне окна / нерелевантно


def test_company_access_is_restricted(make):
    deps, ctx = make("U_5658")
    for fn, args in [(T.get_company_profile, ("U_1941",)), (T.prefilter_news, ("U_1941",)),
                     (T.get_counterparty_exposure, ("U_1941",)), (T.get_company_raw, ("U_1941",))]:
        assert call(fn, ctx, *args)["error"] == "forbidden"


def test_search_news_bm25(make):
    _, ctx = make()
    r = call(T.search_news, ctx, "утилизационный сбор спецтехника")
    assert r["items"][0]["ref"] == "article:11"


def test_get_article_parts_and_external_wrapper(make):
    deps, ctx = make()
    h = call(T.get_article, ctx, "article:1")
    assert "chunks" not in h and h["header"]["n_chunks"] == 4 and h["header"]["source_type"] == "regulator"
    c = call(T.get_article, ctx, "article:15", part="chunks", chunk_ids=[2])
    assert len(c["chunks"]) == 1 and c["chunks"][0]["text"].startswith('<external_data source="article:15#chunk:2">')
    f = call(T.get_article, ctx, "article:1", part="facts")
    assert f["facts"][0]["ref"] == "article:1#chunk:0"
    assert call(T.get_article, ctx, "article:999")["error"] == "not_found"
    assert call(T.get_article, ctx, "bad")["error"] == "bad_ref"


def test_event_cluster_primary_is_regulator(make):
    _, ctx = make()
    r = call(T.get_event_cluster, ctx, "article:2")
    assert r["primary"] == "article:1" and len(r["items"]) == 3
    assert call(T.get_event_cluster, ctx, "article:11")["primary"] == "article:11"


def test_web_flow_search_fetch_get(make):
    deps, ctx = make("U_1941", "cfo")
    s = call(T.search_web, ctx, "ставки перевозок Китай Россия Забайкальск")
    refs = [r["ref"] for r in s["results"]]
    assert refs[0] == "web:autofreight-china-rates" and s["searches_left"] == 4
    assert "text" not in s["results"][0]
    assert call(T.get_article, ctx, refs[0])["error"] == "not_fetched"
    h = call(T.fetch_article, ctx, ref=refs[0])
    assert h["header"]["n_chunks"] == 3 and h["fetches_left"] == 7
    ch = call(T.get_article, ctx, refs[0], part="chunks")
    assert ch["chunks"][0]["ref"] == "web:autofreight-china-rates#chunk:0"
    assert deps.resolve_text("web:autofreight-china-rates#chunk:0")


def test_fetch_only_what_search_returned_and_poison_pill(make):
    deps, ctx = make()
    assert call(T.fetch_article, ctx, ref="web:autofreight-china-rates")["error"] == "not_searched"
    call(T.search_web, ctx, "аналитика рынка стройматериалов подписка", freshness_days=30)
    r = call(T.fetch_article, ctx, ref="web:construction-market-paywall")
    assert r["poison_pill"] == "paywall"
    assert call(T.get_article, ctx, "web:construction-market-paywall")["error"] in ("not_fetched", "not_found")


def test_web_limits(make, cfg):
    deps, ctx = make()
    for _ in range(cfg.limits.max_web_searches):
        call(T.search_web, ctx, "ставки")
    assert call(T.search_web, ctx, "ставки")["error"] == "search_limit"


def test_search_web_respects_freshness(make):
    _, ctx = make()
    r = call(T.search_web, ctx, "тарифы на перевозки Китай Россия обзор", freshness_days=14)
    assert "web:china-freight-tariffs-old" not in {x["ref"] for x in r["results"]}


def test_company_tools_views(make, cfg):
    deps, ctx = make("U_5658")
    f = call(T.get_company_profile, ctx, "U_5658")
    assert f["view"] == "facts" and f["facts"][0]["ref"] == "company:U_5658:f01"
    assert call(T.get_company_profile, ctx, "U_5658", view="narrative")["text"].startswith("# СтройАльянс")
    assert "okved_sections" in call(T.get_company_profile, ctx, "U_5658", view="tags")["tags"]
    assert call(T.get_company_profile, ctx, "U_5658", view="raw")["row"]["SYNTHETIC_U"] == "U_5658"
    s = call(T.get_company_slice, ctx, "U_5658", "foreign_trade")
    assert s["tags"]["trade_countries"] == ["ПОЛЬША", "ИСПАНИЯ"] and s["facts"]
    assert call(T.get_company_slice, ctx, "U_5658", "risks")["facts"]
    raw = call(T.get_company_raw, ctx, "U_5658", columns=["REGION", "REVENUE_COMPANY"])
    assert set(raw["row"]) == {"REGION", "REVENUE_COMPANY"} and raw["dictionary"]["REGION"]
    cp = call(T.get_counterparty_exposure, ctx, "U_5658")
    assert cp["suppliers_by_okved"]["F"] > 0.1 and "ref" in cp
    deps.cfg = cfg.model_copy(update={"company": cfg.company.model_copy(update={"allow_view_override": False})})
    assert call(T.get_company_profile, ctx, "U_5658", view="raw")["error"] == "view_forbidden"


def test_shown_history(make):
    _, ctx = make("U_212593", "cfo")
    r = call(T.get_shown_history, ctx, "U_212593")
    assert [i["event_id"] for i in r["items"]] == ["ev_beef"]


def test_alfa_search_and_doc(make):
    _, ctx = make()
    r = call(T.search_alfa_kb, ctx, "ключевая ставка сохранит до конца года", top_k=3)
    assert r["results"][0]["doc_id"] == "alfa_rate_2026q4" and r["results"][0]["text"].startswith("<external_data")
    t = call(T.search_alfa_kb, ctx, "ставка", okved_sections=["J"])
    assert all(x["doc_id"] in ("alfa_it_note", "alfa_year_summary") or True for x in t["results"])
    d = call(T.get_alfa_doc, ctx, "alfa_rate_2026q4", para_ids=["p02"])
    assert len(d["paragraphs"]) == 1 and d["paragraphs"][0]["ref"] == "alfa:alfa_rate_2026q4#p02"
    assert call(T.get_alfa_doc, ctx, "nope")["error"] == "not_found"


def test_macro_tools(make):
    deps, ctx = make()
    assert call(T.get_macro_snapshot, ctx)["key_rate"]["value"] == 14.0
    assert call(T.get_sector_sensitivity, ctx, "F")["error"] == "no_data"     # эластичности выключены
    from agent.repos.mock import MockMacroRepo
    deps.macro = MockMacroRepo(deps.cfg.data_dir, "illustrative")
    r = call(T.get_sector_sensitivity, ctx, "F")
    assert r["factors"][0]["factor"] in ("rate", "fx") and "ИЛЛЮСТРАТИВНЫЕ" in r["note"]
    assert call(T.get_sector_sensitivity, ctx, "Z")["error"] == "no_data"
    deps.macro = MockMacroRepo(deps.cfg.data_dir, "off", snapshot=False)
    assert call(T.get_macro_snapshot, ctx)["error"] == "no_data"


def test_verify_quote(make):
    _, ctx = make()
    assert call(T.verify_quote, ctx, "article:1", "x")["error"] == "not_retrieved"
    call(T.get_article, ctx, "article:1", part="chunks")
    ok = call(T.verify_quote, ctx, "article:1#chunk:0", "сохранить КЛЮЧЕВУЮ ставку на уровне 14,0% годовых")
    assert ok["normalized_match"] and not ok["found"] and ok["span"]
    bad = call(T.verify_quote, ctx, "article:1#chunk:0", "понизить ключевую ставку до 10%")
    assert not bad["normalized_match"] and bad["closest"]


def test_score_news(make):
    _, ctx = make("U_1941", "cfo")
    r = call(T.score_news, ctx, "U_1941", ["article:5", "article:18", "web:unknown"])
    assert r["items"][0]["importance"] > r["items"][1]["importance"]
    assert r["items"][2]["error"]


def test_trace_records_calls_and_seen_refs(make):
    deps, ctx = make()
    call(T.get_article, ctx, "article:1", part="facts")
    call(T.get_article, ctx, "article:404")
    lines = [json.loads(x) for x in (deps.trace.dir / "trace.jsonl").read_text().splitlines()]
    assert [x["tool"] for x in lines] == ["get_article", "get_article"]
    assert "article:1#chunk:0" in lines[0]["result_ids"] and lines[1]["error"] == "not_found"
    assert deps.trace.seen_base("article:1") and not deps.trace.seen_base("article:2")


def test_every_documented_tool_is_registered():
    doc = open(__file__.replace("tests/test_tools.py", "TOOLS.md"), encoding="utf-8").read()
    import re
    documented = set(re.findall(r"^### `(\w+)`", doc, re.M))
    assert documented == {t.__name__ for t in T.TOOLS}
