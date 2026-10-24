from datetime import datetime, timedelta, timezone

from news_parser.events import Item, best_event, primary_key, similarity, stem_counts
from news_parser.settings import EventsCfg

T0 = datetime(2026, 10, 16, 13, 30, tzinfo=timezone.utc)
CFG = EventsCfg()


def item(i, title, summary="", event_type="monetary_policy", entities=(), hours=0.0, source="interfax",
         stype="news_agency", trust=0.9, event_id=None):
    return Item(id=i, title=title, summary=summary, event_type=event_type, entities=list(entities),
                published_at=T0 + timedelta(hours=hours), source_id=source, source_type=stype, trust=trust,
                event_id=event_id)


CBR = item(1, "Банк России сохранил ключевую ставку на уровне 14% годовых",
           "Совет директоров Банка России 16 октября сохранил ключевую ставку 14%, вторая пауза подряд.",
           entities=["Банк России"], source="cbr", stype="regulator", trust=1.0, event_id=100)
RBC = item(2, "ЦБ второй раз подряд оставил ключевую ставку 14%",
           "Банк России сохранил ставку на уровне 14% годовых; аналитики ждали паузы.",
           entities=["Банк России", "ЦБ"], hours=0.5, source="rbc", stype="media", trust=0.85)
FED = item(3, "ФРС сохранила базовую ставку в диапазоне 4,25–4,5%",
           "Федеральная резервная система США оставила ставку без изменений.",
           entities=["ФРС"], hours=2, source="prime")
OIL = item(4, "Нефть Brent подорожала до 82 долларов за баррель",
           "Цены на нефть выросли после сокращения добычи ОПЕК+.", event_type="commodities",
           entities=["ОПЕК+"], hours=1, source="prime")


def test_stems_drop_stopwords_and_inflections():
    s = stem_counts("Банк России сохранил ключевую ставку, ставки по кредитам")
    assert "ставку"[:6] in s and s["ставки"[:6]] >= 1
    assert "по" not in s and "россии" not in s


def test_same_event_from_regulator_and_media_joins():
    eid, score, parts = best_event(RBC, [CBR], CFG)
    assert eid == 100, (score, parts)


def test_other_central_bank_is_different_event():
    eid, score, _ = best_event(FED, [CBR], CFG)
    assert eid is None and score < CFG.join_threshold


def test_different_topic_does_not_join():
    assert best_event(OIL, [CBR], CFG)[0] is None


def test_window_is_respected():
    late = item(5, RBC.title, RBC.summary, entities=RBC.entities, hours=CFG.window_hours + 1)
    assert best_event(late, [CBR], CFG)[0] is None


def test_similarity_parts_are_explainable():
    s, parts = similarity(CBR, RBC, CFG.weights)
    assert set(parts) == {"text", "entities", "event_type"} and 0 <= s <= 1


def test_embeddings_help_when_words_differ():
    a = item(6, "Регулятор не стал менять стоимость денег", event_id=None)
    b = item(7, "ЦБ сохранил ключевую ставку", event_id=200)
    assert best_event(a, [b], CFG)[0] is None
    a.embedding, b.embedding = [1.0, 0.0, 0.1], [0.98, 0.05, 0.1]
    assert best_event(a, [b], CFG)[0] == 200


def test_primary_prefers_regulator_then_trust_then_earliest():
    ordered = sorted([RBC, CBR, FED], key=primary_key)
    assert ordered[0] is CBR
    early = item(8, "x", hours=-1, trust=0.85, source="vedomosti", stype="media")
    assert sorted([RBC, early], key=primary_key)[0] is early
