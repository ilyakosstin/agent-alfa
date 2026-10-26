"""REST компаний, ролей, регистрации и входа (/api/companies, /api/roles, /api/register, /api/auth). Данные — база компаний (store.py).

Вход — логин компании и роль, без пароля: экран клиента хранит пару в браузере и дальше работает от её имени.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ValidationError

from .company_builder import NewCompany, create_company
from .config import Config, Env
from .registration import check_answers, clean_answers, prefill, resources, summary, with_description
from .store import ROLE_PRESETS, bundle_model, get_store

router = APIRouter(prefix="/api", tags=["accounts"])
_cfg: Config | None = None


def init(cfg: Config) -> None:
    global _cfg
    _cfg = cfg


def cfg() -> Config:
    assert _cfg is not None
    return _cfg


def store():
    return get_store(cfg())


def _llm_configured() -> bool:
    e = Env()
    return bool(e.llm_api_key and e.llm_api_key != "changeme" and e.llm_strong_model and e.llm_api_base_url)


def _res():
    return resources(str(cfg().rating_resources))


def _brief(rec: dict) -> dict:
    b = rec["bundle"]
    return {"id": rec["id"], "login": rec["login"], "name": rec["name"], "description": rec["description"], "origin": rec["origin"],
            "synthetic_id": rec["synthetic_id"], "okved": b["raw"]["row"].get("MAINOKVED_NAME"), "size": b["tags"].get("size"),
            "revenue_mln_rub": b["raw"]["derived"].get("revenue_mln_rub"), "client_type": b["raw"]["row"].get("CL_TYPE"),
            "products": b["tags"].get("products", []), "drivers": b["tags"].get("drivers", []), "has_answers": bool(rec["answers"]),
            "updated_at": rec["updated_at"], "users": _users(rec["id"])}


def _users(cid: str) -> list[dict]:
    """Роли компании в старом формате users (role = ключ, name = название) + описание и пресет."""
    return [{"user_id": f"{cid}:{r['key']}", "role": r["key"], "name": r["title"], "description": r["description"], "preset": r["preset"]}
            for r in store().roles(cid)]


def _launch(cid: str) -> None:
    """Новая или изменённая анкета — сразу цикл фоновой обработки для этой компании (если обработка включена и свободна)."""
    try:
        from .pipeline_api import pl
        p = pl()
        if p.settings().enabled and p.state != "running":
            p.launch(trigger="company", companies=[cid])
    except Exception:  # noqa: BLE001 — фоновая обработка опциональна
        pass


# --------------------------------------------------------------------------- компании

@router.get("/companies")
def companies():
    return [_brief(r) for r in store().list()]


@router.get("/companies/{cid}")
def company(cid: str):
    rec = store().get(cid)
    if not rec:
        raise HTTPException(404, "компания не найдена")
    return {**bundle_model(cid, rec).model_dump(mode="json"), "login": rec["login"], "description": rec["description"],
            "origin": rec["origin"], "synthetic_id": rec["synthetic_id"], "answers": rec["answers"], "users": _users(cid),
            "roles": store().roles(cid), "updated_at": rec["updated_at"]}


@router.post("/companies", status_code=201)
def add_company(body: NewCompany):
    try:
        return {"id": create_company(store(), body)}
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class CompanyPatch(BaseModel):
    name: str | None = None
    login: str | None = None
    description: str | None = None
    narrative: str | None = None
    facts: list[dict] | None = None
    tags: dict | None = None
    counterparties: dict | None = None
    answers: dict | None = None
    roles: list[dict] | None = None


@router.put("/companies/{cid}")
def edit_company(cid: str, body: CompanyPatch):
    """Правка любой части компании: название, логин, описание, профиль (narrative, facts, tags, counterparties), анкета, роли."""
    st = store()
    rec = st.get(cid)
    if not rec:
        raise HTTPException(404, "компания не найдена")
    bundle = dict(rec["bundle"])
    for k in ("narrative", "facts", "tags", "counterparties"):
        v = getattr(body, k)
        if v is not None:
            bundle[k] = v
    if body.description is not None and body.narrative is None:
        bundle = with_description(bundle, body.description)
    name = (body.name or rec["name"]).strip()
    bundle["meta"] = {**bundle.get("meta", {}), "name": name}
    answers: Any = ...
    if body.answers is not None:
        answers = clean_answers(body.answers) or None
        errs = check_answers(_res(), answers or {}) if answers else []
        if errs:
            raise HTTPException(422, "; ".join(errs[:6]))
    try:
        bundle_model(cid, {"name": name, "bundle": bundle})
        st.save(cid, name=name, bundle=bundle, login=body.login, description=body.description, answers=answers, roles=body.roles)
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e
    if answers is not ...:
        _launch(cid)
    return company(cid)


class RolesIn(BaseModel):
    roles: list[dict]


@router.put("/companies/{cid}/roles")
def edit_roles(cid: str, body: RolesIn):
    try:
        return store().set_roles(cid, body.roles)
    except KeyError as e:
        raise HTTPException(404, "компания не найдена") from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.delete("/companies/{cid}")
def delete_company(cid: str):
    if not store().delete(cid):
        raise HTTPException(404, "компания не найдена")
    return {"ok": True}


class SeedIn(BaseModel):
    overwrite: bool = True


@router.post("/companies/seed")
def reseed(body: SeedIn):
    """Вернуть стандартные компании из mock_data/companies (overwrite — перезаписать изменённые)."""
    return {"seeded": store().seed(overwrite=body.overwrite)}


class ImportCompany(BaseModel):
    company_id: str
    llm: bool = False
    overwrite: bool = False


@router.get("/dataset/companies")
def dataset_companies(min_revenue_bln: float = 15, q: str = "", limit: int = 200):
    """Компании из CSV кейса для выбора Synthetic ID (по умолчанию — целевой сегмент от 15 млрд ₽)."""
    from .company_import import dataset_available, list_dataset_companies

    if not dataset_available(cfg().dataset_dir):
        raise HTTPException(404, f"нет данных кейса в {cfg().dataset_dir}")
    existing = {r["synthetic_id"] or r["id"] for r in store().list()}
    return [r | {"imported": r["id"] in existing} for r in list_dataset_companies(cfg().dataset_dir, min_revenue_bln * 1e9, q, limit)]


@router.post("/companies/import", status_code=201)
def import_from_dataset(body: ImportCompany):
    """Профиль любой компании датасета: признаки, контрагенты, группа и связи считает код (LLM — только формулировки)."""
    from .company_import import import_company

    try:
        return {"id": import_company(store(), cfg().dataset_dir, body.company_id, llm=body.llm and _llm_configured(), overwrite=body.overwrite)}
    except FileExistsError as e:
        raise HTTPException(409, str(e)) from e
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(422, str(e)) from e


# --------------------------------------------------------------------------- роли

@router.get("/roles/presets")
def role_presets():
    return [{"preset": k, **v} for k, v in ROLE_PRESETS.items()]


# --------------------------------------------------------------------------- регистрация

@router.get("/register/questionnaire")
def questionnaire():
    """Анкета свойств бизнеса и теги для её вопросов (как в «Рейтинге сюжетов»)."""
    r = _res()
    return {"questions": r.questionnaire["questions"], "tiers": r.questionnaire.get("tiers", {}),
            "tags": [{"id": t["id"], "facet": t["facet"], "name": t["name"], "depth": r.tree.depth(t["id"])} for t in r.tags_doc["tags"]]}


@router.get("/register/preview/{sid}")
def preview(sid: str):
    """Шаг 2: что мы знаем о бизнесе по Synthetic ID — сводка, предзаполненная анкета, логин и роли по умолчанию."""
    from .company_import import build_from_dataset, dataset_available

    if not dataset_available(cfg().dataset_dir):
        raise HTTPException(404, f"нет данных кейса в {cfg().dataset_dir}")
    try:
        b = build_from_dataset(cfg().dataset_dir, sid)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    answers, notes, locked = prefill(_res(), b)
    taken = store().get(sid)
    return {"synthetic_id": sid, "name": b["meta"]["name"], "summary": summary(b), "facts": [f["statement"] for f in b["facts"]],
            "answers": answers, "notes": notes, "locked": locked, "login": store().suggest_login(sid.replace("_", "-")),
            "roles": [{"preset": k, **ROLE_PRESETS[k], "key": k} for k in ("ceo", "cfo")],
            "registered": {"login": taken["login"], "name": taken["name"]} if taken else None}


class RegisterIn(BaseModel):
    synthetic_id: str
    login: str
    name: str
    description: str = ""
    answers: dict = {}
    roles: list[dict]


@router.post("/register", status_code=201)
def register(body: RegisterIn):
    """Шаг 4: профиль из данных таблицы + описание + анкета + роли → новая компания. Синтетический id занимается один раз."""
    from .company_import import build_from_dataset

    st = store()
    if st.get(body.synthetic_id):
        raise HTTPException(409, f"компания {body.synthetic_id} уже зарегистрирована — войдите под её логином")
    name = body.name.strip()
    if len(name) < 2:
        raise HTTPException(422, "укажите название компании")
    try:
        b = build_from_dataset(cfg().dataset_dir, body.synthetic_id, name=name)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(422, str(e)) from e
    pre, _, locked = prefill(_res(), b)
    answers = clean_answers({**body.answers, **{q: pre[q] for q in locked if q in pre}})
    if body.description.strip() and not answers.get("Q24"):
        answers["Q24"] = body.description.strip()[:500]
    errs = check_answers(_res(), answers)
    if errs:
        raise HTTPException(422, "; ".join(errs[:6]))
    try:
        rec = st.save(body.synthetic_id, name=name, bundle=with_description(b, body.description), login=body.login,
                      description=body.description.strip(), synthetic_id=body.synthetic_id, origin="register", answers=answers, roles=body.roles)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    _launch(rec["id"])
    return {"id": rec["id"], "login": rec["login"], "name": rec["name"], "roles": st.roles(rec["id"])}


# --------------------------------------------------------------------------- вход

class LoginIn(BaseModel):
    login: str


@router.post("/auth/login")
def login(body: LoginIn):
    """Вход без пароля: логин компании → компания и её роли (роль пользователь выбирает на экране)."""
    rec = store().by_login(body.login)
    if rec is None:
        raise HTTPException(404, "компании с таким логином нет")
    return {"id": rec["id"], "login": rec["login"], "name": rec["name"], "description": rec["description"], "roles": store().roles(rec["id"])}


@router.get("/auth/logins")
def logins():
    """Логины стандартных и зарегистрированных компаний — подсказка на экране входа (демо: паролей нет)."""
    return [{"login": r["login"], "name": r["name"], "roles": len(store().roles(r["id"]))} for r in store().list()]
