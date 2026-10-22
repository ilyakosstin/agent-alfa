from datetime import date
from pathlib import Path

import numpy as np

from news_parser.alfa import parse_date, parse_markdown
from news_parser.pipeline import Pipeline, filter_decision
from news_parser.relevance import RelevanceClassifier, Rubrics
from news_parser.relevance.train import pick_threshold, train
from news_parser.settings import ROOT

RUBRICS = Rubrics.load(ROOT / "config" / "rubrics.yaml")


def _art(source_type="media", rubric=None, url="https://e.ru/news/1", title="t", text="x"):
    return {"source_type": source_type, "rubric": rubric, "url": url, "title": title, "text": text, "meta_json": {}}


class StubClf:
    threshold = 0.3

    def __init__(self, p):
        self.p = p

    def p_business(self, text, embedder=None):
        return self.p


def test_filter_regulator_always_passes():
    assert filter_decision(_art("regulator", rubric="спорт"), RUBRICS, StubClf(0.0), None, 500)[0] == "pass"
    assert filter_decision(_art("alfa_analytics"), RUBRICS, StubClf(0.0), None, 500)[0] == "pass"


def test_filter_stop_and_allow_rubrics():
    d, reason, _ = filter_decision(_art(rubric="Спорт"), RUBRICS, None, None, 500)
    assert d == "drop" and reason == "stop_rubric:спорт"
    assert filter_decision(_art(url="https://e.ru/sport/123"), RUBRICS, None, None, 500)[0] == "drop"
    assert filter_decision(_art(rubric="Экономика"), RUBRICS, StubClf(0.0), None, 500)[0] == "pass"


def test_filter_classifier_and_rubric_only_mode():
    d, reason, p = filter_decision(_art(rubric="разное"), RUBRICS, StubClf(0.1), None, 500)
    assert d == "drop" and reason.startswith("classifier:") and p == 0.1
    assert filter_decision(_art(rubric="разное"), RUBRICS, StubClf(0.5), None, 500)[0] == "pass"
    assert filter_decision(_art(rubric="разное"), RUBRICS, None, None, 500) == ("pass", None, None)


def test_pick_threshold_meets_recall():
    y = np.array([1] * 20 + [0] * 20)
    p = np.concatenate([np.linspace(0.05, 0.95, 20), np.linspace(0.0, 0.5, 20)])
    t = pick_threshold(y, p, 0.95)
    assert ((p >= t) & (y == 1)).sum() / 20 >= 0.95


def test_train_tfidf_and_save(tmp_path: Path):
    biz = ["ЦБ сохранил ключевую ставку", "Минфин разместил ОФЗ", "Выручка компании выросла", "Цены на нефть упали",
           "Банк снизил ставки по кредитам", "Экспорт зерна вырос", "Налог на прибыль повысят", "Курс рубля укрепился"]
    non = ["Футболисты сыграли вничью", "Певица выпустила альбом", "Гороскоп на неделю", "Актёр женился",
           "Хоккеисты победили в овертайме", "Фильм собрал зрителей", "Рецепт пирога", "Звезда сериала отдохнула"]
    rows = [{"title": t, "lead": "", "label": "business"} for t in biz * 2] + \
           [{"title": t, "lead": "", "label": "not_business"} for t in non * 2]
    clf, m = train(rows, "tfidf", 0.95, None)
    assert m["cv_at_threshold"]["business"]["recall"] >= 0.95
    path = tmp_path / "clf.joblib"
    clf.save(path)
    loaded = RelevanceClassifier.load(path)
    assert 0 <= loaded.p_business("ЦБ повысил ключевую ставку") <= 1


def test_alfa_dates():
    assert parse_date("7 сентября 2026\n# Макро", "x.md") == (date(2026, 9, 7), "text")
    assert parse_date("2 марта 2026 года", "x.md") == (date(2026, 3, 2), "text")
    assert parse_date("15 мая 2026 г", "x.md") == (date(2026, 5, 15), "text")
    assert parse_date("без даты", "Бонд_Бриф_14092026.md") == (date(2026, 9, 14), "filename")
    assert parse_date("без даты", "Steels_15Apr2021.md") == (date(2021, 4, 15), "filename")
    assert parse_date("ОБЗОР РЫНКА ЗОЛОТА АВГУСТ 2026", "x.md") == (date(2026, 8, 1), "text_month")


def test_alfa_markdown_parsing(tmp_path: Path):
    md = tmp_path / "doc.md"
    md.write_text("![Логотип](<a.png>)\n\nА\n\n11 сентября 2026 г:\n\n# Ключевая ставка ЦБ РФ\n\n"
                  "# Ставка без изменения на 14,0%\n\nЦБ РФ принял решение.\n\n# Предисловие\n\n"
                  "![График ставки, 2025–2026](<b.png>)\n", "utf-8")
    doc = parse_markdown(md)
    assert doc.title == "Ключевая ставка ЦБ РФ. Ставка без изменения на 14,0%"
    assert doc.published == date(2026, 9, 11)
    assert "А" not in doc.paragraphs
    assert "[Изображение: График ставки, 2025–2026]" in doc.paragraphs


class _Budget:
    def exhausted(self):
        return True


def test_llm_stages_skipped_when_budget_exhausted(settings):
    p = Pipeline.__new__(Pipeline)
    p.cfg = settings.cfg
    p.llm = type("L", (), {"budget": _Budget()})()
    p._budget_warned = False
    called = []
    p._batch = lambda stage, limit: called.append(stage) or []
    assert p.run_stage("header", 10) == 0
    assert p.run_stage("body", 10) == 0
    assert called == []
    p.run_stage("filter", 10)                # не-LLM стадии продолжают работать
    assert called == ["filter"]
