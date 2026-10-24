import { useEffect, useMemo, useState } from "react";
import { api, Claim, ChatEntry, CompanyRow, Digest, Insight, Meta, ROLE_RU, useApi } from "../api";
import { Err } from "../ui";

/* Клиентский экран «как в интернет-банке Альфа-Бизнес» (критерии 06, 09, 10 кейса):
   главная с заметной точкой входа → лента событий → карточка (6 вопросов) → уточнить / первоисточник / действие / отзыв. */

interface Latest { run_id: string; role: string | null; stub: boolean | null; news_source: string; digest: Digest; chat: ChatEntry[] }
interface Src { ref: string; title?: string; source?: string; source_type?: string; url?: string; published_at?: string }

const ORIGIN_RU: Record<string, [string, string]> = {
  news_fact: ["Новость", "news"], alfa_view: ["Альфа-Банк", "bank"], company_data: ["Ваши данные", "co"], model_inference: ["Вывод AI", "ai"],
};

const level = (x: number) => (x >= 0.7 ? ["Высокая важность", "hi"] : x >= 0.5 ? ["Средняя важность", "mid"] : ["Фон", "lo"]);

/** Предложение банка по содержанию карточки — нативная реклама с явной пометкой (пространство решений, п. 7). */
function offerFor(it: Insight): { title: string; text: string } {
  const t = [it.title, ...it.actions, ...it.consequences.map((c) => c.text)].join(" ").toLowerCase();
  if (/ставк|кредит|лизинг|рефинанс/.test(t)) return { title: "Кредит с фиксированной ставкой", text: "Обсудить с менеджером фиксацию ставки или рефинансирование текущего долга." };
  if (/курс|юан|доллар|валют|пошлин|импорт|экспорт|вэд/.test(t)) return { title: "Валютный контроль и хеджирование", text: "Подобрать инструменты защиты от колебаний курса и сопровождение ВЭД." };
  if (/госзак|тендер|гарант|контракт/.test(t)) return { title: "Банковская гарантия", text: "Оформить гарантию для участия в торгах и исполнения контрактов." };
  if (/депозит|ликвидн|остат/.test(t)) return { title: "Депозит для бизнеса", text: "Разместить временно свободные средства под фиксированную ставку." };
  return { title: "Персональный менеджер", text: "Обсудить последствия события для компании с менеджером банка." };
}

function useLocal(key: string, init: string) {
  const [v, setV] = useState(() => { try { return localStorage.getItem(key) ?? init; } catch { return init; } });
  return [v, (x: string) => { setV(x); try { localStorage.setItem(key, x); } catch { /* ignore */ } }] as const;
}

export function Client({ parts, meta }: { parts: string[]; meta: Meta }) {
  const companies = useApi<CompanyRow[]>("/companies");
  const [cid, setCid] = useLocal("client.company", "");
  const [role, setRole] = useLocal("client.role", "cfo");
  const company = companies.data?.find((c) => c.id === cid) ?? companies.data?.[0];
  const roles = company?.users.map((u) => u.role) ?? [];
  const r = roles.includes(role) ? role : roles[0] ?? "cfo";
  const latest = useApi<Latest>(company ? `/client/${company.id}/latest?role=${r}` : null, [company?.id, r]);
  const fb = useApi<{ items: { kind: string; item_title: string }[] }>(company ? `/feedback?company_id=${company.id}` : null, [company?.id]);
  const hidden = new Set((fb.data?.items ?? []).filter((x) => x.kind === "hide").map((x) => x.item_title));
  const items = (latest.data?.digest.items ?? []).filter((it) => !hidden.has(it.title));
  const [view, idx] = [parts[1] ?? "home", parts[2]];

  return (
    <div className="cl">
      <header className="cl-top">
        <a className="cl-logo" href="#/client"><span className="cl-a">А</span> Альфа-Бизнес <span className="cl-proto">прототип</span></a>
        <div className="row gap wrap">
          <select value={company?.id ?? ""} onChange={(e) => { setCid(e.target.value); location.hash = "#/client"; }}>
            {companies.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <select value={r} onChange={(e) => setRole(e.target.value)}>
            {roles.map((x) => <option key={x} value={x}>{ROLE_RU[x] ?? x}</option>)}
          </select>
          <a className="cl-admin" href="#/companies">Консоль разработчика</a>
        </div>
      </header>
      <div className="cl-body">
        <nav className="cl-nav">
          <a className={view === "home" ? "on" : ""} href="#/client">Главная</a>
          <span>Счета и платежи</span><span>Кредиты</span><span>ВЭД</span>
          <a className={view !== "home" ? "on" : ""} href="#/client/feed">Новости для бизнеса {items.length > 0 && <b className="cl-badge">{items.length}</b>}</a>
        </nav>
        <main className="cl-main">
          <Err e={companies.error} />
          {company && view === "home" && <Home company={company} items={items} latest={latest.data} err={latest.error} />}
          {company && view === "feed" && <Feed items={items} latest={latest.data} err={latest.error} />}
          {company && view === "item" && latest.data && items[Number(idx)] &&
            <Item key={`${latest.data.run_id}:${idx}`} it={items[Number(idx)]} i={Number(idx)} latest={latest.data} companyId={company.id}
              role={r} onFeedback={fb.reload} onAsked={latest.reload} />}
          {company && <Refresh companyId={company.id} role={r} meta={meta} onDone={latest.reload} />}
          <p className="cl-disc">{latest.data?.digest.disclaimer ?? "Аналитика не является инвестиционной рекомендацией."}
            {latest.data?.stub && " Подборка собрана в демо-режиме без LLM."}</p>
        </main>
      </div>
    </div>
  );
}

function Home({ company, items, latest, err }: { company: CompanyRow; items: Insight[]; latest: Latest | null; err: string | null }) {
  return (
    <>
      <h1 className="cl-h1">Добрый день!</h1>
      <p className="muted">{company.name} · {company.okved}</p>
      <section className="cl-hero">
        <div className="row between wrap gap">
          <div>
            <div className="cl-hero-k">Новости для вашего бизнеса</div>
            <h2>Что сегодня важно для компании</h2>
            <p className="muted small">События отобраны под ваш профиль: отрасль, продукты банка, ВЭД и контрагентов. Позиция Альфа-Банка отмечена отдельно.</p>
          </div>
          <a className="btn primary" href="#/client/feed">Все события{items.length ? ` (${items.length})` : ""}</a>
        </div>
        {err && !latest && <p className="muted">Подборки пока нет — нажмите «Обновить подборку» ниже.</p>}
        <div className="cl-cards">{items.slice(0, 3).map((it, i) => <Card key={i} it={it} i={i} />)}</div>
      </section>
      <div className="cl-tiles">
        <div className="cl-tile"><b>Счета</b><span className="muted small">в прототипе не подключены</span></div>
        <div className="cl-tile"><b>Платежи</b><span className="muted small">в прототипе не подключены</span></div>
        <div className="cl-tile"><b>Кредиты и гарантии</b><span className="muted small">{company.products.join(", ") || "нет продуктов"}</span></div>
      </div>
    </>
  );
}

function Card({ it, i }: { it: Insight; i: number }) {
  const [lv, tone] = level(it.importance);
  const first = it.consequences[0] ?? it.why_it_matters[0];
  return (
    <a className="cl-card" href={`#/client/item/${i}`}>
      <div className="row gap wrap"><span className={`cl-lvl ${tone}`}>{lv}</span>{!it.no_bank_view && <span className="cl-o bank">есть позиция банка</span>}</div>
      <div className="cl-card-t">{it.title}</div>
      {first && <div className="small muted">{first.text}</div>}
      <div className="small muted">Источников: {it.sources.length}</div>
    </a>
  );
}

type Cut = "importance" | "bank" | "high";

function Feed({ items, latest, err }: { items: Insight[]; latest: Latest | null; err: string | null }) {
  const [cut, setCut] = useState<Cut>("importance");
  const view = useMemo(() => {
    const idx = items.map((it, i) => ({ it, i }));
    if (cut === "bank") return idx.filter((x) => !x.it.no_bank_view);
    if (cut === "high") return idx.filter((x) => x.it.importance >= 0.6);
    return [...idx].sort((a, b) => b.it.importance - a.it.importance);
  }, [items, cut]);
  return (
    <>
      <a className="small" href="#/client">← Главная</a>
      <h1 className="cl-h1">Новости для бизнеса</h1>
      {latest?.digest.generated_at && <p className="muted small">Подборка от {latest.digest.generated_at.slice(0, 16).replace("T", " ")}</p>}
      {err && !latest && <p className="muted">Подборки пока нет — нажмите «Обновить подборку».</p>}
      <div className="cl-cuts">
        {([["importance", "Все по важности"], ["high", "Только важное"], ["bank", "С позицией банка"]] as [Cut, string][]).map(([k, l]) =>
          <button key={k} className={cut === k ? "on" : ""} onClick={() => setCut(k)}>{l}</button>)}
      </div>
      <div className="cl-cards col1">{view.map(({ it, i }) => <Card key={i} it={it} i={i} />)}</div>
      {view.length === 0 && latest && <p className="muted">В этом разрезе событий нет.</p>}
      {latest && latest.digest.data_gaps.length > 0 && (
        <div className="cl-gaps"><b>Чего не хватило для анализа:</b><ul>{latest.digest.data_gaps.map((g, i) => <li key={i}>{g}</li>)}</ul></div>)}
    </>
  );
}

function Claims({ cs }: { cs: Claim[] }) {
  return (
    <ul className="cl-claims">
      {cs.map((c, i) => {
        const [lbl, tone] = ORIGIN_RU[c.origin] ?? ["", ""];
        return (
          <li key={i}>
            <span className={`cl-o ${tone}`}>{lbl}</span> {c.text}
            {c.quote && <details><summary>цитата</summary><blockquote>«{c.quote}»</blockquote></details>}
            {c.reasoning && <details><summary>как получен вывод</summary><p className="small">{c.reasoning}</p></details>}
          </li>
        );
      })}
    </ul>
  );
}

const QUICK = ["Покажи влияние в разрезе поставщиков и покупателей", "Как это скажется на финансах компании?", "Что об этом думает Альфа-Банк?"];

function Item({ it, i, latest, companyId, role, onFeedback, onAsked }: {
  it: Insight; i: number; latest: Latest; companyId: string; role: string; onFeedback: () => void; onAsked: () => void;
}) {
  const [lv, tone] = level(it.importance);
  const srcs = useApi<Src[]>(`/client/sources?refs=${encodeURIComponent(it.sources.join(","))}&src=${latest.news_source}`, [it.title]);
  const offer = offerFor(it);
  const [done, setDone] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [asking, setAsking] = useState(false);
  const [askErr, setAskErr] = useState<string | null>(null);
  const key = `client:${i}`;
  const thread = latest.chat.filter((m) => m.fragment === key);

  async function send(kind: string, msg: string) {
    await api("/feedback", { method: "POST", body: JSON.stringify({ company_id: companyId, kind, item_title: it.title,
      run_id: latest.run_id, user_role: role, sources: it.sources }) });
    setDone(msg);
    onFeedback();
    if (kind === "hide") location.hash = "#/client/feed";
  }

  async function ask(question: string) {
    if (!question.trim()) return;
    setAsking(true); setAskErr(null);
    const ctx = [it.title, ...it.what_happened, ...it.consequences, ...it.bank_view].map((c) => (typeof c === "string" ? c : c.text)).join("\n");
    try {
      await api(`/runs/${latest.run_id}/ask`, { method: "POST", body: JSON.stringify({ question, stub: !!latest.stub, fragment: key, context: ctx }) });
      for (let n = 0; n < 150; n++) {                       // ждём ответа агента (до ~5 минут)
        await new Promise((res) => setTimeout(res, 2000));
        const d = await api<{ busy: boolean }>(`/runs/${latest.run_id}`);
        if (!d.busy) break;
      }
      setQ(""); onAsked();
    } catch (e: any) { setAskErr(e.message); } finally { setAsking(false); }
  }

  return (
    <article className="cl-item">
      <a className="small" href="#/client/feed">← Все события</a>
      <div className="row gap wrap"><span className={`cl-lvl ${tone}`}>{lv}</span><span className="muted small">важность {it.importance.toFixed(2)}</span></div>
      <h1 className="cl-h1">{it.title}</h1>
      <div className="cl-legend">{Object.values(ORIGIN_RU).map(([l, t]) => <span key={t} className={`cl-o ${t}`}>{l}</span>)}</div>

      <section><h3>Что произошло</h3><Claims cs={it.what_happened} /></section>
      <section><h3>Почему это важно для вашей компании</h3><Claims cs={it.why_it_matters} /></section>
      <section><h3>Возможные последствия: риски и возможности</h3><Claims cs={it.consequences} /></section>
      <section className="cl-bank"><h3>Как это оценивает Альфа-Банк</h3>
        {it.no_bank_view || it.bank_view.length === 0 ? <p className="muted">По этому событию в аналитике банка позиции нет.</p> : <Claims cs={it.bank_view} />}</section>
      <section><h3>Что можно сделать</h3>
        <ul>{it.actions.map((a, k) => <li key={k}>{a}</li>)}</ul>
        <div className="cl-offer">
          <div><span className="cl-ad">Предложение банка · реклама</span><b>{offer.title}</b><div className="small">{offer.text}</div></div>
          <button className="btn primary" onClick={() => send("offer_click", "Заявка передана персональному менеджеру (в прототипе — запись в журнал).")}>Оставить заявку</button>
        </div>
      </section>
      <section><h3>На чём основан вывод</h3>
        <ul className="cl-srcs">
          {(srcs.data ?? it.sources.map((ref): Src => ({ ref }))).map((s) => (
            <li key={s.ref}>{s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener">{s.title ?? s.ref}</a> : <span>{s.title ?? s.ref}</span>}
              <span className="muted small"> · {s.source ?? s.ref}{s.published_at ? ` · ${s.published_at.slice(0, 10)}` : ""}{s.source_type === "regulator" ? " · первоисточник" : ""}</span></li>))}
        </ul>
        <details><summary className="small">все основания ({it.basis.length})</summary><p className="small mono">{it.basis.join(", ")}</p></details>
      </section>

      <section className="cl-ask"><h3>Уточнить у аналитика</h3>
        {thread.map((m, k) => <div key={k} className="cl-msg"><div className="me">{m.question}</div><div className="ai"><p>{m.answer.text}</p><Claims cs={m.answer.claims} /></div></div>)}
        <div className="row gap wrap">{QUICK.map((x) => <button key={x} className="btn ghost" disabled={asking} onClick={() => ask(x)}>{x}</button>)}</div>
        <form className="row gap" onSubmit={(e) => { e.preventDefault(); ask(q); }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Свой вопрос по этому событию…" disabled={asking} />
          <button className="btn primary" disabled={asking || !q.trim()}>{asking ? "Агент думает…" : "Спросить"}</button>
        </form>
        <Err e={askErr} />
      </section>

      <section className="cl-fb">
        <span className="small muted">Полезна ли эта новость?</span>
        <button className="btn ghost" onClick={() => send("useful", "Спасибо! Учтём при подборе.")}>👍 Полезно</button>
        <button className="btn ghost" onClick={() => send("not_relevant", "Понятно, будем показывать такое реже.")}>👎 Не про нас</button>
        <button className="btn ghost" onClick={() => send("wrong_profile", "Спасибо — уточним профиль компании.")}>Неверно понят мой бизнес</button>
        <button className="btn ghost" onClick={() => send("hide", "Скрыто.")}>Скрыть</button>
        {done && <span className="small ok">{done}</span>}
      </section>
    </article>
  );
}

function Refresh({ companyId, role, meta, onDone }: { companyId: string; role: string; meta: Meta; onDone: () => void }) {
  const [run, setRun] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!run) return;
    const t = setInterval(async () => {
      try {
        const d = await api<{ busy: boolean; status: string }>(`/runs/${run}`);
        if (!d.busy) { clearInterval(t); setRun(null); if (d.status !== "done") setErr("Анализ завершился ошибкой — подробности в консоли разработчика."); onDone(); }
      } catch { /* ждём */ }
    }, 3000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run]);
  async function start() {
    setErr(null);
    try {
      const r = await api<{ run_id: string }>("/runs", { method: "POST", body: JSON.stringify({
        company_id: companyId, role, stub: !meta.llm_configured, news_source: meta.news.up ? "api" : "mock" }) });
      setRun(r.run_id);
    } catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="cl-refresh">
      <button className="btn" disabled={!!run} onClick={start}>{run ? "Агент анализирует новости… (обычно 2–4 мин)" : "Обновить подборку"}</button>
      {run && <a className="small" href={`#/runs/${run}`}>ход работы агента →</a>}
      <Err e={err} />
    </div>
  );
}
