"""Асинхронный конвейер «новости → бизнес» (фоновая обработка).

Три этапа обработки новостей:
  1) news_parser (отдельный сервис) постоянно парсит источники и собирает сюжеты — здесь он только источник данных;
  2) этот модуль в фоне применяет разобранные сюжеты к каждому бизнесу — цикл за циклом:
       sync    — профили компаний (анкета → теги и векторы факторов риска), обновление сюжетов;
       triage  — оценка «сюжет × компания» (news_rating): отбор самых релевантных, S и причины;
       notify  — уведомление, если S ≥ notify_threshold;
       quick   — ОДИН агент на компанию (с базой знаний Альфы) делает быстрый анализ лучших сюжетов. Он сознательно НЕ выясняет
                 возможности/действия и связи между новостями; что пропущено, записано в items.missing;
  3) глубокий анализ по кнопке пользователя: берёт сохранённый быстрый анализ и дорабатывает его полным агентом (deep()).

Всё состояние — в SQLite runs/pipeline/pipeline.db (циклы, события хода работы, сюжеты по компаниям, уведомления) и
runs/pipeline/settings.json (настройки из панели поверх config.yaml). Сам агент и рейтинг не знают о конвейере: они вызываются как обычно.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from news_rating.observer import Observer

from .config import Config, Env, PipelineCfg
from .log import log
from .rating_hub import BY_ID, RatingHub
from .tools_rating import _item

MISSING_QUICK = ["opportunities", "story_links"]      # что быстрый анализ не выясняет (см. prompts/quick.md)
MISSING_TITLES = {"opportunities": "возможности и действия для бизнеса", "story_links": "связи с другими новостями и совокупное влияние"}
STAGES = ["sync", "triage", "notify", "quick"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS cycles(id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, trigger TEXT, status TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id INTEGER, ts TEXT, stage TEXT, level TEXT, company_id TEXT, kind TEXT, msg TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS events_cycle ON events(cycle_id);
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, company_id TEXT, story_id TEXT, title TEXT, S REAL, S_pre REAL, tier TEXT, direction TEXT,
  card_version INTEGER, story_updated TEXT, view TEXT, status TEXT, attempts INTEGER DEFAULT 0, quick TEXT, missing TEXT, note TEXT,
  quick_run_id TEXT, quick_at TEXT, deep_run_id TEXT, deep TEXT, notified_version INTEGER, first_seen TEXT, updated TEXT,
  UNIQUE(company_id, story_id));
CREATE INDEX IF NOT EXISTS items_company ON items(company_id, S);
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY AUTOINCREMENT, company_id TEXT, item_id INTEGER, ts TEXT, S REAL, title TEXT, reason TEXT, read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
"""


def now_s() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Cancelled(Exception):
    pass


class PipelineDB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid or 0

    def kv(self, k: str, v: Any = ...) -> Any:
        if v is ...:
            r = self.q("SELECT v FROM kv WHERE k=?", (k,))
            return json.loads(r[0]["v"]) if r else None
        self.x("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v, ensure_ascii=False)))

    def reset(self) -> None:
        with self.lock:
            for t in ("cycles", "events", "items", "notifications", "kv"):
                self.conn.execute(f"DELETE FROM {t}")
            self.conn.commit()


def _j(v: Any) -> str | None:
    return None if v is None else json.dumps(v, ensure_ascii=False, default=str)


def _l(s: str | None) -> Any:
    return json.loads(s) if s else None


class Pipeline:
    def __init__(self, cfg: Config, hub: RatingHub, run_agent: Callable[..., dict], start_run: Callable[..., str], db_path: Path | None = None):
        """run_agent — синхронный запуск агента (server.run_agent_sync); start_run — асинхронный прогон для глубокого анализа (server.start_run_async)."""
        self.cfg, self.hub, self.run_agent, self.start_run = cfg, hub, run_agent, start_run
        self.dir = cfg.runs_dir / "pipeline"
        self.db = PipelineDB(db_path or self.dir / "pipeline.db")
        self._lock = threading.Lock()
        self._visits: dict[str, int] = {}                 # заходы пользователей на сайт по компаниям с момента запуска сервера
        self._visits_lock = threading.Lock()
        self.state = "idle"                        # idle | running
        self.cycle: dict | None = None             # текущий цикл: id, trigger, stage, company, started, progress
        self.cancel_flag = threading.Event()
        self.thread: threading.Thread | None = None
        self.next_run: float | None = None
        self._stop = threading.Event()
        self._cycle_thread: threading.Thread | None = None
        if self.db.q("SELECT 1 FROM cycles WHERE status='running'"):         # сервер перезапускали посреди цикла
            self.db.x("UPDATE cycles SET status='interrupted', finished=? WHERE status='running'", (now_s(),))

    # ------------------------------------------------------------------------------------------ активность пользователей
    def visit(self, company_id: str) -> int:
        """Учёт захода пользователя компании на сайт: чем больше заходов с момента запуска, тем раньше компания обрабатывается."""
        with self._visits_lock:
            self._visits[company_id] = self._visits.get(company_id, 0) + 1
            return self._visits[company_id]

    def visits(self) -> dict[str, int]:
        with self._visits_lock:
            return dict(self._visits)

    def by_activity(self, ids: list[str]) -> list[str]:
        """Сначала компании с наибольшим числом заходов; при равенстве сохраняется исходный порядок."""
        v = self.visits()
        return sorted(ids, key=lambda c: -v.get(c, 0))

    # ------------------------------------------------------------------------------------------ настройки
    def settings(self) -> PipelineCfg:
        base = self.cfg.pipeline.model_dump()
        p = self.dir / "settings.json"
        if p.exists():
            try:
                base.update(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass
        return PipelineCfg.model_validate(base)

    def update_settings(self, patch: dict) -> PipelineCfg:
        cur = self.settings().model_dump()
        known = set(cur)
        bad = [k for k in patch if k not in known]
        if bad:
            raise ValueError(f"неизвестные настройки: {', '.join(bad)}")
        new = PipelineCfg.model_validate({**cur, **patch})
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "settings.json").write_text(json.dumps(new.model_dump(), ensure_ascii=False, indent=1), encoding="utf-8")
        if cur["enabled"] and not new.enabled:
            self.event("settings", "фоновая обработка выключена в настройках", level="warning")
            if self.cycle and self.cycle.get("trigger") == "schedule":
                self.cancel_flag.set()
                self.event("settings", "текущий цикл будет остановлен на ближайшей контрольной точке", level="warning")
        if not cur["enabled"] and new.enabled:
            self.event("settings", "фоновая обработка включена")
            self.next_run = time.time() + 1
        if new.interval_sec != cur["interval_sec"] and self.next_run:
            self.next_run = time.time() + new.interval_sec
        return new

    def reset_settings(self) -> PipelineCfg:
        (self.dir / "settings.json").unlink(missing_ok=True)
        return self.settings()

    # ------------------------------------------------------------------------------------------ события
    def event(self, stage: str, msg: str, level: str = "info", company: str | None = None, kind: str = "log", **data: Any) -> int:
        cid = (self.cycle or {}).get("id")
        i = self.db.x("INSERT INTO events(cycle_id,ts,stage,level,company_id,kind,msg,data) VALUES(?,?,?,?,?,?,?,?)",
                      (cid, datetime.now().isoformat(timespec="milliseconds"), stage, level, company, kind, msg, _j(data) if data else None))
        if i % 500 == 0:
            self.db.x("DELETE FROM events WHERE id < ?", (i - 8000,))
        getattr(log, "warning" if level in ("warning", "error") else "info")("pipeline[%s] %s%s", stage, f"{company}: " if company else "", msg)
        return i

    def _obs(self, stage: str, company: str | None = None) -> Observer:
        def sink(ev: dict) -> None:
            lvl = ev.get("level", "info")
            kind = ev["kind"]
            d = ev.get("data") or {}
            self.event(stage, ev["msg"], level="debug" if kind in ("rate", "llm") and lvl == "info" else lvl, company=d.get("company") or company, kind=kind,
                       **{k: v for k, v in d.items() if k not in ("company", "stories")})
        return Observer(sink)

    def _check(self) -> None:
        if self.cancel_flag.is_set():
            raise Cancelled()

    def _set(self, **kw: Any) -> None:
        if self.cycle is not None:
            self.cycle.update(kw)

    # ------------------------------------------------------------------------------------------ состояние
    def agent_mode(self, s: PipelineCfg | None = None) -> str:
        s = s or self.settings()
        if s.quick_agent == "auto":
            return "llm" if self.hub.llm_configured() else "stub"
        return s.quick_agent

    def status(self) -> dict:
        s = self.settings()
        from .agent import spent_today
        last = self.db.q("SELECT * FROM cycles ORDER BY id DESC LIMIT 1")
        counts = {r["status"]: r["n"] for r in self.db.q("SELECT status, COUNT(*) n FROM items GROUP BY status")}
        unread = self.db.q("SELECT COUNT(*) n FROM notifications WHERE read=0")[0]["n"]
        state = "running" if self.state == "running" else ("idle" if s.enabled else "disabled")
        return {"enabled": s.enabled, "state": state, "cycle": self.cycle, "next_run_at": (datetime.fromtimestamp(self.next_run).isoformat(timespec="seconds")
                                                                                           if self.next_run and s.enabled and self.state != "running" else None),
                "last_cycle": self._cycle_row(last[0]) if last else None, "items": counts, "unread_notifications": unread,
                "llm_configured": self.hub.llm_configured(), "quick_agent": self.agent_mode(s), "triage_llm": self.hub.llm_mode(s.triage_llm),
                "spent_today_rub": round(spent_today(self.cfg), 4), "dataset": s.dataset, "cancel_requested": self.cancel_flag.is_set(),
                "max_agents": s.max_agents, "visits": self.visits()}

    @staticmethod
    def _cycle_row(r: dict) -> dict:
        return {**r, "summary": _l(r["summary"]) or {}}

    def cycles(self, limit: int = 30) -> list[dict]:
        return [self._cycle_row(r) for r in self.db.q("SELECT * FROM cycles ORDER BY id DESC LIMIT ?", (limit,))]

    def events(self, after: int = 0, cycle: int | None = None, company: str | None = None, level: str | None = None, limit: int = 500, tail: bool = False) -> list[dict]:
        where, args = ["id > ?"], [after]
        if cycle is not None:
            where.append("cycle_id=?"), args.append(cycle)
        if company:
            where.append("company_id=?"), args.append(company)
        if level == "important":
            where.append("level != 'debug'")
        order = "DESC" if tail else "ASC"
        rows = self.db.q(f"SELECT * FROM events WHERE {' AND '.join(where)} ORDER BY id {order} LIMIT ?", (*args, limit))
        if tail:
            rows.reverse()
        return [{**r, "data": _l(r["data"]) or {}} for r in rows]

    # ------------------------------------------------------------------------------------------ планировщик
    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        s = self.settings()
        self.next_run = time.time() + s.startup_delay_sec
        self.thread = threading.Thread(target=self._loop, name="pipeline", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.cancel_flag.set()

    def _loop(self) -> None:
        while not self._stop.wait(1.0):
            try:
                s = self.settings()
                if s.enabled and self.state != "running" and self.next_run and time.time() >= self.next_run:
                    self.run_cycle("schedule")
            except Exception:  # noqa: BLE001
                log.exception("pipeline loop")

    def launch(self, trigger: str = "manual", companies: list[str] | None = None, stages: list[str] | None = None, force: bool = False) -> int:
        """Запуск цикла в фоне (кнопка «Запустить цикл»). Возвращает id цикла."""
        with self._lock:
            if self.state == "running":
                raise RuntimeError("цикл уже выполняется")
            self.state = "running"
        ready = threading.Event()
        box: dict[str, int] = {}

        def work() -> None:
            self.run_cycle(trigger, companies, stages, force, _claimed=True, _ready=(ready, box))
        self._cycle_thread = threading.Thread(target=work, name="pipeline-cycle", daemon=True)
        self._cycle_thread.start()
        ready.wait(5)
        return box.get("id", 0)

    def cancel(self) -> bool:
        if self.state != "running":
            return False
        self.cancel_flag.set()
        self.event("cycle", "запрошена остановка: цикл завершится на ближайшей контрольной точке", level="warning")
        return True

    # ------------------------------------------------------------------------------------------ цикл
    def companies(self, s: PipelineCfg, only: list[str] | None = None) -> tuple[list[str], dict[str, str]]:
        from .store import get_store
        have = get_store(self.cfg).ids()
        ans = self.hub.answers(s.dataset)
        want = only or s.companies or list(ans)
        ids = [c for c in want if c in ans and c in have]
        skipped = {c: ("нет анкеты рейтинга" if c not in ans else "компании нет в данных агента") for c in want if c not in ids}
        return ids[: s.max_companies_per_cycle], skipped

    def run_cycle(self, trigger: str = "schedule", companies: list[str] | None = None, stages: list[str] | None = None, force: bool = False,
                  _claimed: bool = False, _ready: tuple | None = None) -> int:
        with self._lock:
            if not _claimed:
                if self.state == "running":
                    raise RuntimeError("цикл уже выполняется")
                self.state = "running"
        self.cancel_flag.clear()
        s = self.settings()
        t0 = time.time()
        cid = self.db.x("INSERT INTO cycles(started,trigger,status,summary) VALUES(?,?,?,?)", (now_s(), trigger, "running", "{}"))
        self.cycle = {"id": cid, "trigger": trigger, "stage": "start", "company": None, "started": now_s(), "progress": {}}
        if _ready:
            _ready[1]["id"] = cid
            _ready[0].set()
        summary: dict[str, Any] = {"stages": {}, "companies": [], "timings": {}}
        status = "done"
        try:
            on = {"sync": s.stage_sync, "triage": s.stage_triage, "notify": s.stage_notify, "quick": s.stage_quick}
            if stages:
                on = {k: k in stages for k in on}
            self.event("cycle", f"цикл #{cid} запущен ({'по расписанию' if trigger == 'schedule' else 'вручную'}); этапы: "
                                f"{', '.join(k for k, v in on.items() if v) or 'нет'}; набор «{s.dataset}»", kind="cycle")
            ids, skipped = self.companies(s, companies)
            ids = self.by_activity(ids)
            for c, why in skipped.items():
                self.event("sync", f"компания {c} пропущена: {why}", level="warning", company=c)
            summary["companies"] = ids
            if not ids:
                self.event("cycle", "нет компаний для обработки", level="warning")
            else:
                self._cycle_body(s, on, ids, force, summary)
        except Cancelled:
            status = "cancelled"
            self.event("cycle", "цикл остановлен пользователем" if trigger != "schedule" else "цикл остановлен: обработка выключена", level="warning", kind="cycle")
        except Exception as e:  # noqa: BLE001
            status = "error"
            summary["error"] = f"{type(e).__name__}: {e}"
            self.event("cycle", f"цикл завершился ошибкой: {type(e).__name__}: {e}", level="error", kind="cycle", trace=traceback.format_exc()[-1500:])
        finally:
            summary["duration_sec"] = round(time.time() - t0, 1)
            self.db.x("UPDATE cycles SET finished=?, status=?, summary=? WHERE id=?", (now_s(), status, _j(summary), cid))
            self.event("cycle", f"цикл #{cid}: {status}, {summary['duration_sec']} с", kind="cycle", **{k: v for k, v in summary.get("stages", {}).items()})
            self.cycle = None
            self.cancel_flag.clear()
            self.next_run = time.time() + self.settings().interval_sec
            self.state = "idle"
        return cid

    def _cycle_body(self, s: PipelineCfg, on: dict, ids: list[str], force: bool, summary: dict) -> None:
        st = summary["stages"]
        svc = None
        # --- sync -------------------------------------------------------------------------------------------
        if on["sync"]:
            t = time.time()
            self._set(stage="sync")
            st["sync"] = self._sync(s, ids)
            summary["timings"]["sync"] = round(time.time() - t, 1)
        self._check()
        svc = self.hub.service(s.dataset, obs=self._obs("triage"), llm=s.triage_llm)
        stories = svc.store.stories.list_stories()
        fp = hashlib.sha1(json.dumps([sorted((x.story_id, x.card_version, x.analyzed_version) for x in stories),
                                      sorted((p.company_id, p.profile_version) for p in svc.store.list_profiles() if p.company_id in ids),
                                      s.dataset, s.triage_llm], default=str).encode()).hexdigest()
        pending = self.db.q("SELECT COUNT(*) n FROM items WHERE status='triaged' AND S >= ? AND attempts < 2", (s.analyze_threshold,))[0]["n"]
        if s.only_on_changes and not force and self.db.kv("fingerprint") == fp and not pending:
            self.event("cycle", "сюжеты и профили не изменились, анализировать нечего — цикл пропущен (настройка «только при изменениях»)", kind="cycle")
            st["skipped"] = "nothing_new"
            return
        # --- triage + notify --------------------------------------------------------------------------------
        if on["triage"]:
            t = time.time()
            self._set(stage="triage")
            st["triage"] = self._triage(s, svc, ids, notify=on["notify"])
            summary["timings"]["triage"] = round(time.time() - t, 1)
        self.db.kv("fingerprint", fp)
        self._check()
        # --- quick ------------------------------------------------------------------------------------------
        if on["quick"]:
            t = time.time()
            self._set(stage="quick")
            st["quick"] = self._quick(s, svc, ids)
            summary["timings"]["quick"] = round(time.time() - t, 1)

    # ------------------------------------------------------------------------------------------ этап sync
    def _sync(self, s: PipelineCfg, ids: list[str]) -> dict:
        ds = s.dataset
        out: dict[str, Any] = {"onboarded": [], "ingest": None}
        if not self.hub.claim(ds, "pipeline"):
            raise RuntimeError(f"набор {ds} занят задачей {self.hub.busy(ds)}")
        try:
            svc = self.hub.service(ds, obs=self._obs("sync"), llm=s.triage_llm)
            self.event("sync", f"профили компаний: {len(ids)}")
            out["onboarded"] = self.hub._onboard(svc, ds, {"company_ids": ids}, only_missing=True)
            self._check()
            if BY_ID[ds].mode == "builder":
                self.event("sync", "сюжеты строятся из ленты агента: склейка статей и анализ влияния")
                out["ingest"] = self.hub._ingest(svc, ds)
                self._check()
                out["analyzed"] = len(svc.analyze())
            else:
                try:
                    n = len(svc.store.stories.list_stories())
                except Exception as e:  # noqa: BLE001 — сервис парсера недоступен
                    a = self.cfg.news.api
                    raise RuntimeError(f"news_parser недоступен по {a.scheme}://{a.host}:{a.port} ({type(e).__name__}: {e})") from e
                self.event("sync", f"сюжеты news_parser доступны: {n}", level="info" if n else "warning")
                out["stories"] = n
        finally:
            self.hub.release(ds)
        return out

    # ------------------------------------------------------------------------------------------ этап triage
    def _triage(self, s: PipelineCfg, svc, ids: list[str], notify: bool) -> dict:
        res = {"companies": {}, "new": 0, "updated": 0, "notified": 0}
        since = datetime.now().astimezone() - timedelta(days=s.story_window_days)
        use_llm = s.triage_llm != "off"
        stories = {x.story_id: x for x in svc.store.stories.list_stories()}
        for i, cid in enumerate(ids):
            self._check()
            self._set(company=cid, progress={"stage": "triage", "done": i, "total": len(ids)})
            t = time.time()
            self.event("triage", f"оценка сюжетов для {cid} (ИИ-проверка пары: {'да' if use_llm else 'нет'})", company=cid)
            rs = svc.rate_company(cid, use_llm=use_llm)
            kept = new = upd = notified = 0
            for r in sorted(rs, key=lambda x: -x.S):
                st = stories.get(r.story_id)
                if st is None or r.S < s.keep_threshold:
                    continue
                lu = st.last_updated if st.last_updated.tzinfo else st.last_updated.astimezone()
                if lu < since:
                    continue
                kept += 1
                view = _item(svc, st, r)
                old = self.db.q("SELECT * FROM items WHERE company_id=? AND story_id=?", (cid, r.story_id))
                if not old:
                    new += 1
                    iid = self.db.x("INSERT INTO items(company_id,story_id,title,S,S_pre,tier,direction,card_version,story_updated,view,status,first_seen,updated) "
                                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (cid, r.story_id, st.title, r.S, r.S_pre, r.tier, r.direction, st.card_version,
                                                                          st.last_updated.isoformat(), _j(view), "triaged", now_s(), now_s()))
                    old_row = None
                else:
                    old_row = old[0]
                    iid = old_row["id"]
                    changed = old_row["card_version"] != st.card_version
                    status, attempts = old_row["status"], old_row["attempts"]
                    if changed and s.reanalyze_on_update and status in ("quick", "deep", "quick_failed", "quick_skipped"):
                        status, attempts = "triaged", 0                  # в сюжете новые данные — это новый анализ, счётчик попыток начинается заново
                        self.event("triage", f"сюжет «{st.title[:60]}» обновился (v{old_row['card_version']}→v{st.card_version}) — быстрый анализ будет повторён",
                                   company=cid, kind="story_update")
                    if changed or abs(old_row["S"] - r.S) > 1e-6:
                        upd += 1
                    self.db.x("UPDATE items SET title=?,S=?,S_pre=?,tier=?,direction=?,card_version=?,story_updated=?,view=?,status=?,attempts=?,updated=? WHERE id=?",
                              (st.title, r.S, r.S_pre, r.tier, r.direction, st.card_version, st.last_updated.isoformat(), _j(view), status, attempts, now_s(), iid))
                if notify and r.S >= s.notify_threshold and (old_row is None or old_row["notified_version"] != st.card_version):
                    reason = (view["drivers"][0]["why"] or view["drivers"][0]["name"]) if view["drivers"] else (view["lead"] or "")
                    self.db.x("INSERT INTO notifications(company_id,item_id,ts,S,title,reason) VALUES(?,?,?,?,?,?)", (cid, iid, now_s(), r.S, st.title, reason[:300]))
                    self.db.x("UPDATE items SET notified_version=? WHERE id=?", (st.card_version, iid))
                    notified += 1
                    self.event("notify", f"уведомление: «{st.title[:80]}» S={r.S:.2f} ≥ {s.notify_threshold}", company=cid, kind="notify", story=r.story_id, S=r.S)
            res["companies"][cid] = {"rated": len(rs), "kept": kept, "new": new, "updated": upd, "notified": notified, "sec": round(time.time() - t, 1)}
            res["new"] += new
            res["updated"] += upd
            res["notified"] += notified
            self.event("triage", f"{cid}: оценено {len(rs)}, в ленте {kept} (новых {new}, обновлено {upd}), уведомлений {notified}", company=cid, kind="company_done")
        return res

    # ------------------------------------------------------------------------------------------ этап quick
    def _agent_cfg(self, s: PipelineCfg, n: int) -> Config:
        c = self.cfg
        lim = {"max_tool_calls": 8 + s.quick_tool_calls_per_story * n, "max_requests": s.quick_max_requests}
        if not s.quick_web_search:
            lim["max_web_searches"] = 0
            lim["max_web_fetches"] = 0
        upd: dict[str, Any] = {"limits": c.limits.model_copy(update=lim), "digest": c.digest.model_copy(update={"max_items": max(1, n), "min_importance": 0.0}),
                               "rating": c.rating.model_copy(update={"tool_dataset": s.dataset})}
        if s.quick_alfa_source != "inherit":
            upd["alfa_kb"] = c.alfa_kb.model_copy(update={"source": s.quick_alfa_source})
        return c.model_copy(update=upd)

    def _quick(self, s: PipelineCfg, svc, ids: list[str]) -> dict:
        res: dict[str, Any] = {"companies": {}, "analyzed": 0, "failed": 0, "agent": self.agent_mode(s)}
        mode = res["agent"]
        if mode == "off":
            self.event("quick", "быстрый анализ выключен (quick_agent=off)", level="warning")
            return res
        if mode == "llm" and not self.hub.llm_configured():
            self.event("quick", "LLM не настроена (.env в корне) — быстрый анализ пропущен; выберите «заглушку» в настройках", level="error")
            res["error"] = "llm_not_configured"
            return res
        from .agent import make_news, now_for, spent_today
        news = make_news(self.cfg, now_for(self.cfg))
        done_n = [0]
        active: list[str] = []
        lock = threading.Lock()

        def work(cid: str) -> None:
            self._check()
            with lock:
                active.append(cid)
                self._set(company=", ".join(active), progress={"stage": "quick", "done": done_n[0], "total": len(ids)})
            try:
                if mode == "llm" and spent_today(self.cfg) >= s.daily_budget_rub:
                    self.event("quick", f"дневной бюджет быстрого анализа исчерпан ({spent_today(self.cfg):.2f} ≥ {s.daily_budget_rub} ₽) — остановка", level="warning", company=cid)
                    res["stopped"] = "budget"
                    return
                rows = self.db.q("SELECT * FROM items WHERE company_id=? AND status='triaged' AND S>=? AND attempts<2 ORDER BY S DESC LIMIT ?",
                                 (cid, s.analyze_threshold, s.max_quick_per_company))
                if not rows:
                    self.event("quick", f"{cid}: нечего анализировать (нет новых сюжетов с S ≥ {s.analyze_threshold})", company=cid)
                    return
                cands, unavailable = [], []
                for r in rows:
                    v = _l(r["view"])
                    refs = [x for x in v["article_refs"] if news.get(x.split(":", 1)[1]) is not None]
                    if refs:
                        cands.append({"item": r, "view": v, "refs": refs})
                    else:
                        unavailable.append(r)
                for r in unavailable:
                    self.db.x("UPDATE items SET status='quick_failed', attempts=attempts+1, note=?, updated=? WHERE id=?",
                              ("статьи сюжета недоступны ленте агента (проверьте news.source / набор данных)", now_s(), r["id"]))
                    self.event("quick", f"«{r['title'][:70]}»: статьи сюжета не найдены в ленте агента (news.source={self.cfg.news.source})", level="warning", company=cid)
                if not cands:
                    return
                question = self._quick_question(cands)
                t = time.time()
                self.event("quick", f"{cid}: быстрый анализ {len(cands)} сюжетов агентом ({'LLM' if mode == 'llm' else 'заглушка'})", company=cid, kind="quick_start",
                           stories=[c["item"]["story_id"] for c in cands])
                try:
                    out = self.run_agent(company_id=cid, role=None, question=question, stub=(mode == "stub"), cfg=self._agent_cfg(s, len(cands)), mode="quick",
                                         meta={"pipeline": "quick", "cycle": (self.cycle or {}).get("id"), "stories": [c["item"]["story_id"] for c in cands]},
                                         candidates=[{"ref": c["refs"][0], "title": c["item"]["title"], "importance": c["item"]["S"]} for c in cands])
                except Exception as e:  # noqa: BLE001
                    with lock:
                        res["failed"] += len(cands)
                    for c in cands:
                        self.db.x("UPDATE items SET status=?, attempts=attempts+1, note=?, updated=? WHERE id=?",
                                  ("triaged" if c["item"]["attempts"] + 1 < 2 else "quick_failed", f"{type(e).__name__}: {str(e)[:300]}", now_s(), c["item"]["id"]))
                    self.event("quick", f"{cid}: быстрый анализ не удался: {type(e).__name__}: {str(e)[:300]}", level="error", company=cid, run_id=getattr(e, "run_id", None))
                    return
                with lock:                                     # хранилище сюжетов рейтинга общее для потоков
                    done = self._store_quick(svc, cid, cands, out)
                    res["analyzed"] += done
                res["companies"][cid] = {"stories": len(cands), "analyzed": done, "run_id": out["run_id"], "sec": round(time.time() - t, 1), "usage": out.get("usage")}
                self.event("quick", f"{cid}: готово {done} из {len(cands)} за {time.time() - t:.0f} с, прогон {out['run_id']}", company=cid, kind="company_done", run_id=out["run_id"])
            finally:
                with lock:
                    active.remove(cid)
                    done_n[0] += 1
                    self._set(company=", ".join(active) or None, progress={"stage": "quick", "done": done_n[0], "total": len(ids)})

        # первичную обработку делают не больше max_agents агентов одновременно; очередь — по активности пользователей (ids уже отсортированы)
        cancelled = None
        with ThreadPoolExecutor(max_workers=max(1, min(s.max_agents, len(ids) or 1)), thread_name_prefix="quick") as pool:
            futures = [pool.submit(work, cid) for cid in ids]
            for f in futures:
                try:
                    f.result()
                except Cancelled as e:
                    cancelled = e
                    self.cancel_flag.set()
        if cancelled:
            raise cancelled
        return res

    @staticmethod
    def _quick_question(cands: list[dict]) -> str:
        lines = ["Быстрый анализ сюжетов, уже отобранных системой как релевантные этой компании (список ниже)."]
        for c in cands:
            v, r = c["view"], c["item"]
            why = "; ".join(d["why"] or d["name"] for d in v["drivers"][:2]) or "по тегам компании"
            lines.append(f"- «{r['title']}» (S={r['S']:.2f}; {v.get('direction') or 'направление не определено'}). Почему отобран: {why}. article_refs: {', '.join(c['refs'][:4])}")
        return "\n".join(lines)

    def _store_quick(self, svc, cid: str, cands: list[dict], out: dict) -> int:
        digest = out["digest"]
        by_story: dict[str, Any] = {}
        for it in digest.items:
            if not it.sources:
                continue
            aid = it.sources[0].split(":", 1)[-1].split("#")[0]
            sid = svc.store.stories.story_of_article(aid) or next((c["item"]["story_id"] for c in cands if it.sources[0] in c["refs"]), None)
            if sid:
                by_story.setdefault(sid, it)
        skipped = {x.source: x.reason for x in digest.considered_but_skipped}
        n = 0
        for c in cands:
            it = by_story.get(c["item"]["story_id"])
            if it is None:
                why = next((v for k, v in skipped.items() if k in c["refs"]), "агент не включил сюжет в результат — счёл его несущественным для компании")
                self.db.x("UPDATE items SET status='quick_skipped', attempts=attempts+1, note=?, quick_run_id=?, updated=? WHERE id=?",
                          (why, out["run_id"], now_s(), c["item"]["id"]))
                self.event("quick", f"«{c['item']['title'][:70]}»: агент не включил в анализ — {why}", company=cid, kind="quick_skipped")
                continue
            missing = list(MISSING_QUICK)
            if not self.settings().quick_web_search:
                missing.append("web_search")
            self.db.x("UPDATE items SET status='quick', quick=?, missing=?, note=NULL, quick_run_id=?, quick_at=?, attempts=attempts+1, updated=? WHERE id=?",
                      (it.model_dump_json(), _j(missing), out["run_id"], now_s(), now_s(), c["item"]["id"]))
            n += 1
        return n

    # ------------------------------------------------------------------------------------------ данные для панели
    def _item_row(self, r: dict, full: bool = True) -> dict:
        out = {k: r[k] for k in ("id", "company_id", "story_id", "title", "S", "S_pre", "tier", "direction", "card_version", "story_updated", "status", "attempts",
                                 "note", "quick_run_id", "quick_at", "deep_run_id", "notified_version", "first_seen", "updated")}
        out["missing"] = _l(r["missing"]) or []
        out["missing_titles"] = [MISSING_TITLES.get(m, m) for m in out["missing"] if m in MISSING_TITLES]
        out["notified"] = r["notified_version"] is not None
        if full:
            out["view"] = _l(r["view"])
            out["quick"] = _l(r["quick"])
            out["deep"] = _l(r["deep"])
        else:
            v = _l(r["view"]) or {}
            out["lead"] = v.get("lead", "")
            out["has_quick"] = r["quick"] is not None
            out["drivers"] = [d["name"] for d in v.get("drivers", [])[:3]]
            out["channels"] = v.get("channels")
        return out

    def refresh_deep(self) -> None:
        """Подтянуть результаты глубоких прогонов, завершившихся после последней проверки."""
        for r in self.db.q("SELECT * FROM items WHERE status='deep_running'"):
            d = self.cfg.runs_dir / (r["deep_run_id"] or "_")
            if (d / "digest.json").exists():
                digest = json.loads((d / "digest.json").read_text(encoding="utf-8"))
                v = _l(r["view"]) or {}
                refs = set(v.get("article_refs", []))
                mine = next((it for it in digest["items"] if set(it.get("sources", [])) & refs), None)
                self.db.x("UPDATE items SET status='deep', deep=?, updated=? WHERE id=?", (_j(mine), now_s(), r["id"]))
                self.event("deep", f"глубокий анализ готов: «{r['title'][:70]}»", company=r["company_id"], run_id=r["deep_run_id"], kind="deep_done")
            elif (d / "partial.json").exists() or (r["updated"] and datetime.fromisoformat(r["updated"]) < datetime.now() - timedelta(hours=1) and not (d / "agent.log").exists()):
                self.db.x("UPDATE items SET status='deep_failed', updated=? WHERE id=?", (now_s(), r["id"]))
                self.event("deep", f"глубокий анализ не удался: «{r['title'][:70]}» (см. прогон)", level="error", company=r["company_id"], run_id=r["deep_run_id"])

    def ready_items(self, company_id: str) -> list[dict]:
        """Сюжеты компании, для которых анализ уже готов (быстрый или глубокий): их и видит пользователь; остальные ждут обработки."""
        self.refresh_deep()
        out = []
        for r in self.db.q("SELECT * FROM items WHERE company_id=? AND status IN ('quick','deep','deep_running') AND quick IS NOT NULL", (company_id,)):
            deep = _l(r["deep"]) if r["status"] == "deep" else None
            out.append({"insight": deep or _l(r["quick"]), "story_id": r["story_id"], "S": r["S"], "updated": r["updated"], "deep": bool(deep),
                        "run_id": r["deep_run_id"] if deep else r["quick_run_id"], "runs": [x for x in (r["quick_run_id"], r["deep_run_id"]) if x]})
        return out

    def items(self, company: str | None = None, status: str | None = None, min_s: float = 0.0, limit: int = 200) -> list[dict]:
        self.refresh_deep()
        where, args = ["S >= ?"], [min_s]
        if company:
            where.append("company_id=?"), args.append(company)
        if status:
            where.append("status=?"), args.append(status)
        rows = self.db.q(f"SELECT * FROM items WHERE {' AND '.join(where)} ORDER BY S DESC, id DESC LIMIT ?", (*args, limit))
        return [self._item_row(r, full=False) for r in rows]

    def item(self, iid: int) -> dict | None:
        self.refresh_deep()
        rows = self.db.q("SELECT * FROM items WHERE id=?", (iid,))
        return self._item_row(rows[0]) if rows else None

    def company_overview(self) -> list[dict]:
        s = self.settings()
        ids, skipped = self.companies(s)
        from .store import company_repo
        repo = company_repo(self.cfg)
        out = []
        for cid in dict.fromkeys([*ids, *self.db_companies()]):
            b = repo.get(cid)
            rows = self.db.q("SELECT status, COUNT(*) n, MAX(S) top FROM items WHERE company_id=? GROUP BY status", (cid,))
            unread = self.db.q("SELECT COUNT(*) n FROM notifications WHERE company_id=? AND read=0", (cid,))[0]["n"]
            out.append({"id": cid, "name": b.name if b else cid, "in_scope": cid in ids, "items": {r["status"]: r["n"] for r in rows},
                        "top_S": max([r["top"] or 0 for r in rows], default=0), "unread": unread})
        return out

    def db_companies(self) -> list[str]:
        return [r["company_id"] for r in self.db.q("SELECT DISTINCT company_id FROM items")]

    def notifications(self, company: str | None = None, unread_only: bool = False, limit: int = 100) -> list[dict]:
        where, args = ["1=1"], []
        if company:
            where.append("company_id=?"), args.append(company)
        if unread_only:
            where.append("read=0")
        return self.db.q(f"SELECT * FROM notifications WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit))

    def mark_read(self, ids: list[int] | None, company: str | None) -> int:
        if ids:
            return self.db.x(f"UPDATE notifications SET read=1 WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
        return self.db.x("UPDATE notifications SET read=1 WHERE read=0" + (" AND company_id=?" if company else ""), (company,) if company else ())

    # ------------------------------------------------------------------------------------------ глубокий анализ
    def deep(self, company_id: str, item_ids: list[int] | None = None, stub: bool | None = None, limit: int = 5, role: str | None = None, again: bool = False) -> dict:
        """Глубокий анализ: берёт сохранённый быстрый анализ и дорабатывает полным агентом (возможности, связи, позиция банка)."""
        if item_ids:
            rows = [r for i in item_ids for r in self.db.q("SELECT * FROM items WHERE id=? AND company_id=?", (i, company_id))]
        else:
            states = "'quick','triaged','deep_failed','deep'" if again else "'quick','triaged','deep_failed'"
            rows = self.db.q(f"SELECT * FROM items WHERE company_id=? AND status IN ({states}) ORDER BY S DESC LIMIT ?", (company_id, limit))
        rows = [r for r in rows if r["status"] != "deep_running"]
        if not rows:
            raise ValueError("нет сюжетов для глубокого анализа")
        lines = [f"Глубокий анализ по результатам фонового быстрого анализа для компании {company_id}. Быстрый анализ уже выполнен для сюжетов ниже; "
                 "используй его как отправную точку (проверяй факты по источникам), а не переписывай заново."]
        for r in rows:
            v, q = _l(r["view"]) or {}, _l(r["quick"])
            lines.append(f"\n## «{r['title']}» (S={r['S']:.2f}, {v.get('direction') or 'направление не определено'})\narticle_refs: {', '.join(v.get('article_refs', [])[:5])}")
            if q:
                lines.append("Уже установлено в быстром анализе:")
                lines += [f"- {c['text']}" for grp in ("what_happened", "why_it_matters", "consequences") for c in q.get(grp, [])[:3]]
            else:
                lines.append("Быстрого анализа нет — разберите сюжет с нуля.")
            lines.append("Не выяснено: " + ", ".join(MISSING_TITLES.get(m, m) for m in (_l(r["missing"]) or MISSING_QUICK) if m in MISSING_TITLES))
        lines.append("\nЧто нужно сделать: (1) какие возможности и действия событие даёт именно этому бизнесу; (2) найди связи между этими сюжетами и другими новостями "
                     "ленты и оцени их совокупное влияние; (3) проверь и дополни позицию банка (search_alfa_kb); (4) в поле overall дай совокупный анализ. Каждому сюжету из списка — отдельный пункт дайджеста.")
        mode_stub = (not self.hub.llm_configured()) if stub is None else stub
        n = len(rows)
        lim = self.cfg.limits.model_copy(update={"max_tool_calls": max(self.cfg.limits.max_tool_calls, 90 + 15 * n),     # глубокий анализ должен точно завершиться:
                                                  "max_requests": max(self.cfg.limits.max_requests, 70 + 10 * n),        # лимиты шагов и повторов — с большим запасом
                                                  "max_output_retries": max(self.cfg.limits.max_output_retries, 8)})
        cfg = self.cfg.model_copy(update={"limits": lim, "digest": self.cfg.digest.model_copy(update={"max_items": max(self.cfg.digest.max_items, len(rows))}),
                                          "rating": self.cfg.rating.model_copy(update={"tool_dataset": self.settings().dataset})})
        run_id = self.start_run(company_id=company_id, question="\n".join(lines), stub=mode_stub, cfg=cfg, role=role,
                                meta={"pipeline": "deep", "items": [r["id"] for r in rows], "role": role}, mode="deep")
        for r in rows:
            self.db.x("UPDATE items SET status='deep_running', deep_run_id=?, updated=? WHERE id=?", (run_id, now_s(), r["id"]))
        self.event("deep", f"запущен глубокий анализ {len(rows)} сюжетов, прогон {run_id}", company=company_id, kind="deep_start", run_id=run_id, items=[r["id"] for r in rows])
        return {"run_id": run_id, "items": [r["id"] for r in rows]}
