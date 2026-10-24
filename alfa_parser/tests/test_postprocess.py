import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ocr_fix import FixReport, acceptable, fix_homoglyphs, llm_fix, suspicious_words  # noqa: E402
from postprocess import Stats, clean_elements, render, render_table  # noqa: E402


def el(type_, page, box, **kw):
    return {"type": type_, "page number": page, "bounding box": box, **kw}


def doc(kids, pages=2):
    return {"number of pages": pages, "kids": kids}


CHART = [50, 200, 580, 560]


def test_logo_and_small_images_removed():
    kids = [el("image", 1, [46, 1547, 116, 1648], alt="LOGO"),
            el("image", 1, [46, 1547, 116, 1648], alt="Красная буква А с горизонтальной чертой под ней."),
            el("image", 1, [10, 10, 30, 30], alt="иконка"),
            el("image", 1, CHART, alt="График показывает инфляцию", source="a.png")]
    s = Stats()
    out = clean_elements(doc(kids), s)
    assert [k["alt"] for k in out] == ["График показывает инфляцию"]
    assert s.logos == 2 and s.small_images == 1


def test_text_inside_and_near_chart_removed_but_captions_kept():
    kids = [el("image", 1, CHART, alt="График", source="a.png"),
            el("paragraph", 1, [100, 300, 140, 312], content="0,35"),
            el("list", 1, [555, 400, 580, 440], **{"list items": [{"content": "-0,15"}, {"content": "-0,25"}]}),
            el("paragraph", 1, [60, 180, 200, 195], content="июл 25"),                 # подпись оси под картинкой
            el("paragraph", 1, [60, 170, 400, 195], content="Источники: Росстат, Альфа-Банк"),
            el("heading", 1, [60, 565, 400, 580], content="Недельная инфляция, % н/н"),
            el("paragraph", 1, [60, 600, 580, 700], content="Обычный абзац текста про инфляцию, который не трогаем.")]
    s = Stats()
    out = clean_elements(doc(kids), s)
    texts = [k.get("content") or k.get("alt") for k in out]
    assert texts == ["График", "Источники: Росстат, Альфа-Банк", "Недельная инфляция, % н/н",
                     "Обычный абзац текста про инфляцию, который не трогаем."]
    assert s.chart_text_inside == 2 and s.chart_labels_near == 1


def test_disclaimer_removed_and_rest_of_last_page():
    kids = [el("paragraph", 1, [0, 0, 500, 100], content="Текст отчёта."),
            el("paragraph", 2, [0, 900, 500, 1000], content="Выводы на последней странице."),
            el("paragraph", 2, [0, 500, 500, 600],
               content="Настоящий отчёт являются исключительной собственностью Альфа-Банка."),
            el("paragraph", 2, [0, 300, 500, 400], content="Аналитический департамент, тел. 123"),
            el("footer", 2, [0, 0, 500, 20], content="стр. 2")]
    s = Stats()
    out = clean_elements(doc(kids), s)
    assert [k["content"] for k in out] == ["Текст отчёта.", "Выводы на последней странице."]
    assert s.disclaimer == 2 and s.page_furniture == 1


def test_render_table_and_blocks():
    table = {"type": "table", "rows": [{"cells": [{"content": "Показатель"}, {"content": "2025"}]},
                                       {"cells": [{"content": "Инфляция"}, {"content": "5,6%"}]}]}
    assert render_table(table) == "| Показатель | 2025 |\n|---|---|\n| Инфляция | 5,6% |"
    blocks = render([{"type": "heading", "heading level": 2, "content": "Итоги"},
                     {"type": "image", "alt": "График [1]", "source": "x.png"}, table])
    assert blocks[0] == ("heading", "## Итоги")
    assert blocks[1] == ("image", "![График [1)](<x.png>)")


def test_homoglyphs():
    assert fix_homoglyphs("после инфляции Hа 0,01% н/н")[0] == "после инфляции На 0,01% н/н"
    assert fix_homoglyphs("отчёт И содержащаяся B нём")[0] == "отчёт И содержащаяся В нём"
    assert fix_homoglyphs("остается повышенным; a его динамика")[0] == "остается повышенным; а его динамика"
    assert fix_homoglyphs("курсивная mема и pынок")[0] == "курсивная тема и рынок"
    assert fix_homoglyphs("нефть Brent, индекс S&P 500 и RGBI")[0] == "нефть Brent, индекс S&P 500 и RGBI"


def test_suspicious_words_skip_legit_periods():
    assert suspicious_words("рост в 1П26 и 4К26, июн26, янв.25, Н2") == []
    got = suspicious_words("ставка ОФ3, проценто6 и зопрещено")
    assert got == ["ОФ3", "проценто6", "зопрещено"]


def test_acceptable_limits_llm():
    assert acceptable("зопрещено", "запрещено")
    assert acceptable("ОФ3", "ОФЗ")
    assert acceptable("CO", "со")
    assert not acceptable("проинфляционные", "инфляционные")     # слишком сильная правка
    assert not acceptable("ОФЗ", "ОФ3")                           # LLM не добавляет цифры
    assert not acceptable("зопрещено", "зопрещено")
    assert not acceptable("млро", "миллиардов рублей")


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.reply)))],
                               usage=SimpleNamespace(cost=0.01, model_extra={}))


def test_llm_fix_applies_only_valid_fixes():
    paragraphs = ["Копирование зопрещено, ставка ОФ3 выросла на 5%.", "Обычный правильный абзац."]
    llm = FakeLLM({"fixes": [{"p": 1, "wrong": "зопрещено", "right": "запрещено"},
                             {"p": 1, "wrong": "ОФ3", "right": "ОФЗ"},
                             {"p": 1, "wrong": "выросла", "right": "упала"},          # не подозрительное — игнор
                             {"p": 1, "wrong": "5", "right": "7"}]})
    rep = FixReport()
    out = llm_fix(paragraphs, llm, "m", rep)
    assert out == ["Копирование запрещено, ставка ОФЗ выросла на 5%.", "Обычный правильный абзац."]
    assert rep.llm_fixes == 2 and len(rep.rejected) == 2 and rep.llm_calls == 1
    assert "Обычный правильный абзац" not in llm.calls[0]["messages"][1]["content"]   # без подозрительных — не шлём


def test_period_ratio_fix():
    assert fix_homoglyphs("рост 5,4% rlг и 3% гэг")[0] == "рост 5,4% г/г и 3% г/г"
    assert fix_homoglyphs("выросла на 2% г/г")[0] == "выросла на 2% г/г"
    assert fix_homoglyphs("город rг тут")[0] == "город rг тут"          # без процента не трогаем


def test_garbled_disclaimer_furniture_and_stray_letters():
    kids = [el("heading", 1, [0, 1500, 500, 1520], content="Макростатистика 7М26"),
            el("paragraph", 1, [0, 1400, 500, 1420], content="А"),
            el("paragraph", 1, [0, 1300, 500, 1320], content="Альфа-Банк; 2026 Bce права защuщены: Генерапьная"),
            el("paragraph", 1, [0, 1200, 500, 1220], content="Центр макроэкономического анализа"),
            el("paragraph", 1, [0, 1000, 500, 1100], content="Текст первой страницы."),
            el("heading", 2, [0, 1500, 500, 1520], content="Макростатистика 7М26"),
            el("paragraph", 2, [0, 1200, 500, 1220], content="Центр макроэкономического анализа"),
            el("paragraph", 2, [0, 1000, 500, 1100], content="Текст второй страницы."),
            el("heading", 2, [0, 900, 500, 920], content="Контакты и дисклейме Контакты и дисклеймер"),
            el("paragraph", 2, [0, 800, 500, 880], content="Аналитики: Иванов, тел. 123"),
            el("image", 2, CHART, alt="График X", source="a.png"),
            el("image", 3, CHART, alt="График X", source="b.png")]
    s = Stats()
    out = clean_elements(doc(kids, pages=3), s)
    assert [k.get("content") or k.get("alt") for k in out] == [
        "Макростатистика 7М26", "Центр макроэкономического анализа", "Текст первой страницы.", "Текст второй страницы."]
    assert s.stray_letters == 1 and s.page_furniture == 2 and s.disclaimer >= 3
