from news_parser.body import make_chunks, split_sentences
from news_parser.settings import BodyCfg


def _cfg(**kw) -> BodyCfg:
    base = dict(chunk_min_tokens=30, chunk_max_tokens=50, chunk_overlap_tokens=10, token_counter="chars_div_4")
    return BodyCfg(**(base | kw))


def para(n_chars: int, word: str = "слово") -> str:
    out, s = [], ""
    while len(s) < n_chars:
        out.append(word)
        s = " ".join(out)
    return s + "."


def test_short_text_single_chunk():
    chunks = make_chunks(["Короткий абзац.", "Ещё один."], _cfg())
    assert len(chunks) == 1 and chunks[0].idx == 0
    assert chunks[0].text == "Короткий абзац.\n\nЕщё один."


def test_chunks_respect_max_and_min_except_last():
    paragraphs = [para(60) for _ in range(12)]            # ~15 токенов каждый
    chunks = make_chunks(paragraphs, _cfg(chunk_overlap_tokens=0))
    assert len(chunks) > 2
    for c in chunks[:-1]:
        assert 30 <= c.n_tokens <= 50
    assert [c.idx for c in chunks] == list(range(len(chunks)))


def test_overlap_repeats_last_paragraph():
    paragraphs = [f"Абзац {i}. " + para(20) for i in range(12)]   # ~8 токенов — помещается в перекрытие
    chunks = make_chunks(paragraphs, _cfg())
    for prev, nxt in zip(chunks, chunks[1:]):
        assert nxt.text.split("\n\n")[0] == prev.text.split("\n\n")[-1]


def test_overlap_takes_tail_of_long_paragraph():
    paragraphs = [para(150) for _ in range(6)]           # ~38 токенов — больше перекрытия
    chunks = make_chunks(paragraphs, _cfg())
    head = chunks[1].text.split("\n\n")[0]
    assert len(head) // 4 <= 10 and chunks[0].text.endswith(head)


def test_long_paragraph_split_by_sentences():
    long_par = " ".join(f"Предложение номер {i} рассказывает о ключевой ставке." for i in range(40))
    chunks = make_chunks([long_par], _cfg(chunk_overlap_tokens=0))
    assert len(chunks) > 1
    assert all(c.n_tokens <= 50 * 1.5 for c in chunks)
    joined = " ".join(c.text for c in chunks)
    assert "Предложение номер 39" in joined and "Предложение номер 0 " in joined


def test_split_sentences():
    assert split_sentences("Первое. Второе! Третье? «Четвёртое».") == ["Первое.", "Второе!", "Третье?", "«Четвёртое»."]
    assert split_sentences("Ставка 14.5% годовых.") == ["Ставка 14.5% годовых."]
