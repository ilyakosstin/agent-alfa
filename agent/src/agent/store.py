"""Компании и их роли в базе данных: PostgreSQL на сервере (`AGENT_DATABASE_URL`), локально и в тестах — SQLite (`runs/agent.db`).

Компания = профиль (bundle: meta, raw, facts, narrative, tags, counterparties — тот же состав, что раньше лежал файлами в
mock_data/companies/<id>/), анкета рейтинга (answers, ../news_rating/resources/questionnaire.json), логин для входа и описание.
Роль = ключ, название, описание (чем занимается, что ей важно) и пресет (профиль скоринга в scoring.yaml). Вход — логин + роль,
без пароля. Пустая база при первом открытии заполняется моками из mock_data/companies (их можно менять и вернуть сбросом).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .config import ROOT, Config
from .schemas import CompanyBundle, CompanyFact, CompanyRaw, CompanyTags, Counterparties, UserEntry

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id TEXT PRIMARY KEY,
    login TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    synthetic_id TEXT,
    origin TEXT NOT NULL DEFAULT 'manual',
    bundle TEXT NOT NULL,
    answers TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS company_roles (
    company_id TEXT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    preset TEXT NOT NULL DEFAULT 'other',
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (company_id, key)
);
"""

# Пресеты ролей: название, чем занимается и что важно; ключ пресета — профиль скоринга (scoring.yaml: profiles).
ROLE_PRESETS: dict[str, dict[str, str]] = {
    "ceo": {"title": "Генеральный директор",
            "description": "Стратегия и развитие: рынок и конкуренты, спрос, регулирование отрасли, крупные контракты и сделки."},
    "cfo": {"title": "Финансовый директор",
            "description": "Деньги компании: ключевая ставка и стоимость кредитов, ликвидность, курсы валют, налоги и бюджет."},
    "treasurer": {"title": "Казначей",
                  "description": "Платежи и остатки: валютные операции, депозиты, кассовые разрывы, ограничения на расчёты."},
    "accountant": {"title": "Главный бухгалтер",
                   "description": "Учёт и отчётность: изменения налогов, отчётности, требований регуляторов и сроков."},
    "owner": {"title": "Собственник",
              "description": "Стоимость и устойчивость бизнеса: долгосрочные риски, санкции, сделки и инвестиции."},
    "commercial": {"title": "Коммерческий директор",
                   "description": "Продажи: спрос и цены, клиенты и каналы продаж, действия конкурентов."},
    "procurement": {"title": "Директор по закупкам",
                    "description": "Закупки и поставки: цены сырья, поставщики, логистика, импорт и пошлины."},
    "other": {"title": "Сотрудник", "description": "Общая картина: главные события, которые затрагивают компанию."},
}

LOGIN_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,39}$")
ROLE_KEY_RE = re.compile(r"^[a-z0-9_\-]{1,40}$")
_TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
                "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))


def slug(text: str) -> str:
    """Латинский логин из названия: «СтройАльянс Групп» → stroyalyans-grupp."""
    s = "".join(_TR.get(ch, ch) for ch in re.sub(r"\(.*?\)", "", text).lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:40] or "company"


def now_s() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _j(v: Any) -> str | None:
    return None if v is None else json.dumps(v, ensure_ascii=False, default=str)


class _Db:
    """Один и тот же SQL для SQLite и PostgreSQL: плейсхолдеры `?` (для psycopg → `%s`), JSON — текстом."""

    def __init__(self, url: str | None, sqlite_path: Path):
        self.pg = bool(url)
        self.url = url
        self.path = sqlite_path
        self.lock = threading.RLock()
        self.conn = self._connect()
        self.script(SCHEMA)

    def _connect(self):
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            conn = psycopg.connect(self.url, autocommit=True, row_factory=dict_row)
            conn.execute("CREATE SCHEMA IF NOT EXISTS agent")
            conn.execute("SET search_path TO agent")
            return conn
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _run(self, fn):
        with self.lock:
            try:
                return fn()
            except Exception as e:
                if not self.pg or type(e).__name__ not in ("OperationalError", "InterfaceError"):
                    raise
                self.conn = self._connect()      # PostgreSQL перезапускался — одно переподключение
                return fn()

    def script(self, sql: str) -> None:
        def go():
            for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
                self.conn.execute(stmt)
            if not self.pg:
                self.conn.commit()
        self._run(go)

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        return self._run(lambda: [dict(r) for r in self.conn.execute(self._sql(sql), args).fetchall()])

    def x(self, sql: str, args: tuple = ()) -> int:
        def go():
            cur = self.conn.execute(self._sql(sql), args)
            if not self.pg:
                self.conn.commit()
            return cur.rowcount
        return self._run(go)

    def tx(self, ops: list[tuple[str, tuple]]) -> None:
        def go():
            if self.pg:
                with self.conn.transaction():
                    for sql, args in ops:
                        self.conn.execute(self._sql(sql), args)
            else:
                with self.conn:
                    for sql, args in ops:
                        self.conn.execute(sql, args)
        self._run(go)


class CompanyStore:
    def __init__(self, url: str | None = None, sqlite_path: Path | None = None, seed_dir: Path | None = None):
        self.db = _Db(url, sqlite_path or ROOT / "runs" / "agent.db")
        self.seed_dir = seed_dir
        if seed_dir and not self.db.q("SELECT id FROM companies LIMIT 1"):
            self.seed()

    @property
    def backend(self) -> str:
        return "postgres" if self.db.pg else f"sqlite ({self.db.path})"

    # ------------------------------------------------------------------ чтение
    def ids(self) -> list[str]:
        return [r["id"] for r in self.db.q("SELECT id FROM companies ORDER BY created_at, id")]

    def _row(self, r: dict) -> dict:
        return {**r, "bundle": json.loads(r["bundle"]), "answers": json.loads(r["answers"]) if r.get("answers") else None}

    def get(self, cid: str) -> dict | None:
        rows = self.db.q("SELECT * FROM companies WHERE id=?", (cid,))
        return self._row(rows[0]) if rows else None

    def by_login(self, login: str) -> dict | None:
        rows = self.db.q("SELECT * FROM companies WHERE login=?", ((login or "").strip().lower(),))
        return self._row(rows[0]) if rows else None

    def list(self) -> list[dict]:
        return [self._row(r) for r in self.db.q("SELECT * FROM companies ORDER BY created_at, id")]

    def roles(self, cid: str) -> list[dict]:
        return self.db.q("SELECT key, title, description, preset FROM company_roles WHERE company_id=? ORDER BY position, key", (cid,))

    def answers(self) -> dict[str, dict]:
        """company_id → {"name", "answers"} — анкеты рейтинга для news_rating (RatingHub.answers)."""
        return {r["id"]: {"name": r["name"], "answers": json.loads(r["answers"])}
                for r in self.db.q("SELECT id, name, answers FROM companies WHERE answers IS NOT NULL ORDER BY id")}

    def login_free(self, login: str, except_id: str | None = None) -> bool:
        r = self.by_login(login)
        return r is None or r["id"] == except_id

    def suggest_login(self, name: str) -> str:
        base = slug(name)
        login, n = base, 1
        while not self.login_free(login):
            n += 1
            login = f"{base[:36]}-{n}"
        return login

    def next_manual_id(self) -> str:
        nums = [int(m.group(1)) for i in self.ids() if (m := re.fullmatch(r"U_M(\d+)", i))]
        return f"U_M{max(nums, default=0) + 1}"

    # ------------------------------------------------------------------ запись
    def save(self, cid: str, *, name: str, bundle: dict, login: str | None = None, description: str | None = None,
             synthetic_id: str | None = None, origin: str | None = None, answers: dict | None = ..., roles: list[dict] | None = None) -> dict:
        """Создать или обновить компанию. answers=... — не трогать анкету; roles=None — не трогать роли."""
        prev = self.get(cid)
        login = (login or (prev or {}).get("login") or self.suggest_login(name)).strip().lower()
        if not LOGIN_RE.match(login):
            raise ValueError("логин: 2–40 символов, латиница в нижнем регистре, цифры, «-» и «_»")
        if not self.login_free(login, cid):
            raise ValueError(f"логин «{login}» уже занят")
        ans = (prev or {}).get("answers") if answers is ... else answers
        ts = now_s()
        ops = [("INSERT INTO companies(id, login, name, description, synthetic_id, origin, bundle, answers, created_at, updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET login=excluded.login, name=excluded.name, "
                "description=excluded.description, synthetic_id=excluded.synthetic_id, origin=excluded.origin, bundle=excluded.bundle, "
                "answers=excluded.answers, updated_at=excluded.updated_at",
                (cid, login, name, description if description is not None else (prev or {}).get("description", ""),
                 synthetic_id if synthetic_id is not None else (prev or {}).get("synthetic_id"),
                 origin or (prev or {}).get("origin") or "manual", _j(bundle), _j(ans), (prev or {}).get("created_at") or ts, ts))]
        if roles is not None:
            ops += self._roles_ops(cid, roles)
        self.db.tx(ops)
        return self.get(cid)  # type: ignore[return-value]

    def _roles_ops(self, cid: str, roles: list[dict]) -> list[tuple[str, tuple]]:
        clean = normalize_roles(roles)
        return [("DELETE FROM company_roles WHERE company_id=?", (cid,))] + [
            ("INSERT INTO company_roles(company_id, key, title, description, preset, position) VALUES(?,?,?,?,?,?)",
             (cid, r["key"], r["title"], r["description"], r["preset"], i)) for i, r in enumerate(clean)]

    def set_roles(self, cid: str, roles: list[dict]) -> list[dict]:
        if self.get(cid) is None:
            raise KeyError(cid)
        self.db.tx(self._roles_ops(cid, roles) + [("UPDATE companies SET updated_at=? WHERE id=?", (now_s(), cid))])
        return self.roles(cid)

    def delete(self, cid: str) -> bool:
        self.db.x("DELETE FROM company_roles WHERE company_id=?", (cid,))
        return self.db.x("DELETE FROM companies WHERE id=?", (cid,)) > 0

    # ------------------------------------------------------------------ моки
    def seed(self, overwrite: bool = False) -> list[str]:
        """Моки из mock_data/companies (файлы профиля, rating_answers.json, users.yaml) → база. Логин — из названия."""
        d = self.seed_dir / "companies" if self.seed_dir else None
        if d is None or not d.is_dir():
            return []
        users = yaml.safe_load((d / "users.yaml").read_text(encoding="utf-8")) if (d / "users.yaml").exists() else {}
        done = []
        for cdir in sorted(p for p in d.iterdir() if p.is_dir() and (p / "meta.json").exists()):
            cid = cdir.name
            if self.get(cid) is not None and not overwrite:
                continue
            bundle = read_bundle_dir(cdir)
            ans_f = cdir / "rating_answers.json"
            ans = json.loads(ans_f.read_text(encoding="utf-8"))["answers"] if ans_f.exists() else None
            roles = [{"key": u["role"], "title": u.get("name") or "", "preset": u["role"]} for u in (users or {}).get(cid, [])]
            name = re.sub(r"\s*\(вымышленное название\)", "", bundle["meta"]["name"])   # вымышленность — в meta.fictional_name
            prev = self.get(cid)
            self.save(cid, name=name, bundle=bundle, login=(prev or {}).get("login") or self.suggest_login(name),
                      description=_seed_description(bundle), synthetic_id=bundle["raw"]["row"].get("SYNTHETIC_U"),
                      origin="seed", answers=ans, roles=roles or default_roles())
            done.append(cid)
        return done


def _seed_description(bundle: dict) -> str:
    m = re.search(r"## Чем занимается\n(.+?)\n", bundle.get("narrative", ""))
    return m.group(1).strip() if m else ""


def read_bundle_dir(d: Path) -> dict:
    rd = lambda n: json.loads((d / n).read_text(encoding="utf-8"))  # noqa: E731
    return {"meta": rd("meta.json"), "raw": rd("raw.json"), "facts": rd("facts.json"), "tags": rd("tags.json"),
            "counterparties": rd("counterparties.json"), "narrative": (d / "narrative.md").read_text(encoding="utf-8")}


def bundle_model(cid: str, rec: dict) -> CompanyBundle:
    b = rec["bundle"]
    return CompanyBundle(company_id=cid, name=rec["name"], raw=CompanyRaw.model_validate(b["raw"]),
                         facts=[CompanyFact.model_validate(x) for x in b["facts"]], narrative=b["narrative"],
                         tags=CompanyTags.model_validate(b["tags"]), counterparties=Counterparties.model_validate(b["counterparties"]))


def default_roles() -> list[dict]:
    return [{"key": k, "preset": k} for k in ("ceo", "cfo")]


def normalize_roles(roles: list[dict]) -> list[dict]:
    """Роли из формы: пресет подставляет название и описание, ключ по умолчанию — пресет (повтор — с номером)."""
    out, seen = [], set()
    for r in roles:
        preset = r.get("preset") if r.get("preset") in ROLE_PRESETS else "other"
        base = ROLE_PRESETS[preset]
        title = (r.get("title") or "").strip() or base["title"]
        key = (r.get("key") or "").strip().lower() or (preset if preset != "other" else slug(title)[:30])
        if not ROLE_KEY_RE.match(key):
            raise ValueError(f"ключ роли «{key}»: латиница, цифры, «-» и «_»")
        k, n = key, 1
        while k in seen:
            n += 1
            k = f"{key}-{n}"
        seen.add(k)
        out.append({"key": k, "title": title[:80], "description": ((r.get("description") or "").strip() or base["description"])[:600],
                    "preset": preset})
    if not out:
        raise ValueError("нужна хотя бы одна роль")
    return out


class StoreCompanyRepo:
    """CompanyRepo (repos/base.py) поверх базы: профили и роли из CompanyStore, история показанного — файл mock_data/history."""

    def __init__(self, store: CompanyStore, data_dir: Path):
        self.store = store
        self._cache: dict[str, CompanyBundle | None] = {}
        p = data_dir / "history" / "shown.jsonl"
        self._shown = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []

    def ids(self) -> list[str]:
        return self.store.ids()

    def get(self, company_id: str) -> CompanyBundle | None:
        if company_id not in self._cache:
            rec = self.store.get(company_id)
            self._cache[company_id] = bundle_model(company_id, rec) if rec else None
        return self._cache[company_id]

    def users(self, company_id: str) -> list[UserEntry]:
        return [UserEntry(user_id=f"{company_id}:{r['key']}", name=r["title"], role=r["key"], description=r["description"],
                          preset=r["preset"]) for r in self.store.roles(company_id)]

    def shown(self, company_id: str, since: datetime) -> list[dict]:
        return [x for x in self._shown if x["company_id"] == company_id and datetime.fromisoformat(x["shown_at"]) >= since]


_stores: dict[tuple, CompanyStore] = {}
_lock = threading.Lock()


def get_store(cfg: Config) -> CompanyStore:
    """Хранилище компаний процесса: PostgreSQL по AGENT_DATABASE_URL, иначе SQLite в каталоге прогонов."""
    url = os.environ.get("AGENT_DATABASE_URL") or None
    key = (url, str(cfg.runs_dir), str(cfg.data_dir))
    with _lock:
        if key not in _stores:
            _stores[key] = CompanyStore(url, cfg.runs_dir / "agent.db", seed_dir=cfg.data_dir)
        return _stores[key]


def company_repo(cfg: Config) -> StoreCompanyRepo:
    return StoreCompanyRepo(get_store(cfg), cfg.data_dir)
