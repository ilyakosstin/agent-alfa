import pytest

from agent.agent import make_deps
from agent.repos.rag import RagAlfaKB, rag_available

pytestmark = pytest.mark.skipif(not rag_available(), reason="нет ../rag (индекс или пакет alfa-rag)")


def test_rag_kb_search_and_get():
    kb = RagAlfaKB(use_llm=False, rerank=False)
    res = kb.search("прогноз ключевой ставки", {"macro_factors": ["key_rate"]}, 3)
    assert res and all(r["ref"].startswith("alfa:") and r["cite"] for r in res)
    doc = kb.get(res[0]["doc_id"])
    para = next(p for p in doc.paragraphs if p.id == res[0]["ref"].split("#")[1])
    assert para.text == res[0]["text"]               # ссылка разрешается в тот же текст (нужно для проверки цитат)
    assert kb.get("нет-такого") is None and len(kb.all()) >= 9


def test_agent_tools_use_rag(cfg, tmp_path):
    from agent import tools as T
    c = cfg.model_copy(update={"alfa_kb": cfg.alfa_kb.model_copy(update={"source": "rag_bm25"})})
    deps = make_deps(c, "U_5658", "cfo", run_dir=tmp_path / "r")
    ctx = type("C", (), {"deps": deps})()
    r = T.search_alfa_kb(ctx, "ключевая ставка")
    ref = r["results"][0]["ref"]
    assert ref in deps.trace.seen and deps.ref_error(ref) is None
    doc_id = r["results"][0]["doc_id"]
    assert "paragraphs" in T.get_alfa_doc(ctx, doc_id)
