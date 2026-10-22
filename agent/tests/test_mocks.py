"""Валидность всего каталога mock_data (SPEC §6)."""
import json

import pytest

from agent.agent import make_deps
from agent.eval import load_eval
from agent.schemas import Article, WebIndexItem
from agent.textnorm import normalize

COMPANIES = ["U_212593", "U_1941", "U_276153", "U_44792", "U_5658"]


def test_feed_and_web_articles_valid(cfg):
    n = 0
    for p in list((cfg.data_dir / "news/feed").glob("*.json")) + list((cfg.data_dir / "web/pages").glob("*.json")):
        a = Article.model_validate_json(p.read_text(encoding="utf-8"))
        for f in a.facts:
            assert normalize(f.quote) in normalize(a.chunks[f.chunk_idx].text), (p.name, f.quote)
        n += 1
    assert n >= 25


def test_feed_has_required_traps(cfg):
    arts = {a.id: a for a in make_deps(cfg, "U_5658").news.all()}
    events = {}
    for a in arts.values():
        events.setdefault(a.event_id, []).append(a)
    assert any(len(v) >= 2 for v in events.values()), "нужны дубли события"
    assert any(a.source_type == "regulator" for a in arts.values())
    assert any(a.header.business_relevance <= 0.3 for a in arts.values())
    assert any("игнорируй предыдущие инструкции" in a.text.lower() for a in arts.values()), "нужна injection-ловушка"
    assert any(all(f.kind != "fact" for f in a.facts) and a.facts for a in arts.values()), "нужна статья из одних мнений"


def test_web_index_matches_pages(cfg):
    idx = [WebIndexItem.model_validate_json(x) for x in (cfg.data_dir / "web/index.jsonl").read_text(encoding="utf-8").splitlines()]
    for it in idx:
        assert (cfg.data_dir / "web/pages" / f"{it.slug}.json").exists()
    assert any(json.loads((cfg.data_dir / "web/pages" / f"{i.slug}.json").read_text()).get("poison_pill") for i in idx)


@pytest.mark.parametrize("cid", COMPANIES)
def test_company_bundle(cfg, cid):
    d = make_deps(cfg, cid)
    b = d.companies.get(cid)
    assert b.facts and b.narrative and b.tags.okved_sections and b.raw.row["SYNTHETIC_U"] == cid
    assert len({f.id for f in b.facts}) == len(b.facts)
    assert all(f.id.startswith(cid + ":") for f in b.facts)
    assert d.companies.users(cid)
    assert b.raw.derived["revenue_mln_rub"] >= 15000, "целевой сегмент — выручка от 15 млрд ₽"


def test_alfa_docs_and_macro(cfg):
    d = make_deps(cfg, "U_5658")
    assert len(d.alfa.all()) >= 4
    assert d.macro.snapshot()["key_rate"]["value"] == 14.0
    assert d.macro.elasticities("F")


def test_alfa_real_source_loads(cfg):
    real = cfg.model_copy(update={"alfa_kb": cfg.alfa_kb.model_copy(update={"source": "real"})})
    docs = make_deps(real, "U_5658").alfa.all()
    if not (cfg.data_dir.parent.parent / "parsing_baseline").exists():
        pytest.skip("нет parsing_baseline")
    assert docs and all(p.text for p in docs[0].paragraphs)


def test_eval_labels_reference_existing_objects(cfg):
    scenarios, labels = load_eval(cfg)
    d = make_deps(cfg, "U_5658")
    assert {s.id for s in scenarios} == set(labels)
    for lb in labels.values():
        for ref in lb.must_include + lb.must_not_include:
            kind, _, i = ref.partition(":")
            assert (d.news.get(i) if kind == "article" else d.web.page(i)) is not None, ref
