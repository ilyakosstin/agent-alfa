"""Профиль компании из CSV кейса (company_import) на маленьком синтетическом датасете."""
from pathlib import Path

import pytest

from agent.company_import import _companies, import_company, list_dataset_companies
from agent.store import CompanyStore, StoreCompanyRepo

HEAD = ("SYNTHETIC_U;ORG_TYPE;OKFS_NAME;COMPANY_AGE_YEARS_GRADATION;ECO_MARK_LABEL;MAINOKVED_CODE;MAINOKVED_NAME;"
        "NEGATIVEMARK;AMOUNT_WORKERS_FNS_GRADATION;AMOUNT_WORKERS_SPARK_GRADATION;CL_TYPE;CL_PRODUCT_RKO_MARK;"
        "CL_PRODUCT_GAR_MARK;CL_PRODUCT_LOA_MARK;CL_PRODUCT_LEA_MARK;CL_PRODUCT_DEP_MARK;CL_PRODUCT_ZPP_MARK;FTS_FLAG;"
        "FTS_COUNTRY_NAME;FACTORING_MARK;REVENUE_COMPANY;GROUP_ID;CITY;REGION")
ROWS = [
    "U_1;КОММ_ОРГ;ЧАСТНАЯ СОБСТВЕННОСТЬ;8-15;Стремительный рост;46.49;Торговля оптовая прочими бытовыми товарами;0.0;"
    "Более 251;;CLIENT;1.0;0.0;1.0;0.0;1.0;0.0;1.0;КИТАЙ, ТУРЦИЯ;0.0;24100000000.0;g1;г. Москва;Москва",
    "U_2;КОММ_ОРГ;ЧАСТНАЯ СОБСТВЕННОСТЬ;16-25;Оптимизация;10.71;Производство хлеба;0.0;16-100;;CLIENT;0.0;0.0;0.0;0.0;"
    "0.0;0.0;0.0;;0.0;500000000.0;g1;г. Тула;Тульская область",
    "U_3;КОММ_ОРГ;ЧАСТНАЯ СОБСТВЕННОСТЬ;4-7;Рождение;49.41;Грузовые перевозки;0.0;Менее 15;;PROSPECT;0.0;0.0;0.0;0.0;"
    "0.0;0.0;1.0;КИТАЙ;0.0;90000000.0;g3;г. Казань;Республика Татарстан",
]


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    d.mkdir()
    (d / "df_Uid_data_hack.csv").write_text("\n".join([HEAD, *ROWS]) + "\n", encoding="utf-8")
    (d / "df_Uid_payment_hack.csv").write_text(
        "BENEFICIARY;PAYER;PAY_AMT;PAY_CNT\nU_3;U_1;300.0;3\nU_2;U_1;100.0;1\nU_1;U_2;50.0;1\nU_1;U_1;999.0;1\n", encoding="utf-8")
    (d / "df_Fid_Uid_link_hack.csv").write_text(
        "SYNTHETIC_F;CITY_NAME;RC_NAME;SYNTHETIC_U\nF_1;Москва;ЦЕНТР;U_1\nF_1;Казань;ПОВОЛЖЬЕ;U_3\n", encoding="utf-8")
    _companies.cache_clear()
    return d


def test_list_filters_target_segment(dataset):
    assert [r["id"] for r in list_dataset_companies(dataset)] == ["U_1"]
    assert len(list_dataset_companies(dataset, 0)) == 3


def test_import_builds_valid_profile(dataset, tmp_path):
    st = CompanyStore(sqlite_path=tmp_path / "agent.db")
    import_company(st, dataset, "U_1")
    repo = StoreCompanyRepo(st, tmp_path)
    b = repo.get("U_1")
    assert b.tags.okved_sections == ["G"] and "LOA" in b.tags.products and "FOREIGN_TRADE" in b.tags.products
    assert b.tags.trade_countries == ["КИТАЙ", "ТУРЦИЯ"] and "key_rate" in b.tags.drivers
    # самоплатёж не учитывается; поставщики U_3 (H, 300) и U_2 (C, 100)
    assert b.counterparties.suppliers_by_okved == {"H": 0.75, "C": 0.25}
    assert b.counterparties.buyers_by_okved == {"C": 1.0}
    text = " ".join(f.statement for f in b.facts)
    assert "группу компаний (1 других" in text and "общих физлиц связана ещё с 1" in text
    assert "депозиты" in text and "Чего не знаем" in b.narrative
    assert st.get("U_1")["synthetic_id"] == "U_1"


def test_import_refuses_unknown_and_existing(dataset, tmp_path):
    st = CompanyStore(sqlite_path=tmp_path / "agent.db")
    with pytest.raises(ValueError):
        import_company(st, dataset, "U_404")
    import_company(st, dataset, "U_2")
    with pytest.raises(FileExistsError):
        import_company(st, dataset, "U_2")
    st.set_roles("U_2", [{"preset": "owner"}])                    # свои роли задать нельзя: набор фиксирован
    import_company(st, dataset, "U_2", overwrite=True)
    assert [r["key"] for r in st.roles("U_2")][:2] == ["owner", "ceo"]      # пересборка профиля не трогает роли
