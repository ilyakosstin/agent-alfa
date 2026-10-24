import { useState } from "react";
import { api, CompanyRow, Meta, ROLE_RU, useApi, UserT } from "../api";
import { Err, Json, Md, Tabs, Tag } from "../ui";

const PRODUCTS: [string, string][] = [["LOA", "Кредиты"], ["LEA", "Лизинг"], ["DEP", "Депозиты"], ["GAR", "Гарантии"],
  ["FACTORING", "Факторинг"], ["RKO", "РКО"], ["ZPP", "Зарплатный проект"]];

export function Companies({ meta }: { meta: Meta }) {
  const list = useApi<CompanyRow[]>("/companies");
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);
  return (
    <>
      <div className="page-h">
        <h1>Компании</h1>
        <div className="row gap">
          <button className="btn" onClick={() => setImporting(!importing)}>{importing ? "Закрыть" : "Из данных кейса"}</button>
          <button className="btn primary" onClick={() => setAdding(!adding)}>{adding ? "Закрыть форму" : "+ Добавить компанию"}</button>
        </div>
      </div>
      {importing && <ImportFromDataset llm={meta.llm_configured} onDone={(id) => { setImporting(false); list.reload(); location.hash = `#/companies/${id}`; }} />}
      {adding && <NewCompanyForm meta={meta} onCreated={(id) => { setAdding(false); list.reload(); location.hash = `#/companies/${id}`; }} />}
      <Err e={list.error} />
      <div className="cards">
        {list.data?.map((c) => (
          <a key={c.id} className="card" href={`#/companies/${c.id}`}>
            <div className="card-t">{c.name}</div>
            <div className="muted small">{c.id} · {c.okved}</div>
            <div className="row gap">
              <Tag>{c.size}</Tag><Tag tone={c.client_type === "CLIENT" ? "co" : ""}>{c.client_type === "CLIENT" ? "клиент" : "потенциальный"}</Tag>
              <Tag>{(c.revenue_mln_rub / 1000).toFixed(1)} млрд ₽</Tag>
            </div>
            <div className="row gap wrap">{c.products.map((p) => <Tag key={p} tone="bank">{p}</Tag>)}</div>
          </a>
        ))}
      </div>
    </>
  );
}

interface DsRow { id: string; okved: string; okved_name: string; revenue_bln_rub: number; region: string; client_type: string; imported: boolean }

/** Профиль любой компании из CSV кейса: признаки, контрагенты, группа и связи считает код, LLM — только формулировки. */
function ImportFromDataset({ llm, onDone }: { llm: boolean; onDone: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [minRev, setMinRev] = useState(15);
  const [useLlm, setUseLlm] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const rows = useApi<DsRow[]>(`/dataset/companies?min_revenue_bln=${minRev}&q=${encodeURIComponent(q)}&limit=50`, [q, minRev]);
  async function imp(id: string) {
    setBusy(id); setErr(null);
    try { const r = await api<{ id: string }>("/companies/import", { method: "POST", body: JSON.stringify({ company_id: id, llm: useLlm }) }); onDone(r.id); }
    catch (e: any) { setErr(e.message); } finally { setBusy(null); }
  }
  return (
    <div className="panel">
      <h3>Компания из данных кейса</h3>
      <p className="muted small">Профиль собирается из df_Uid_data_hack.csv, графа платежей и связей через физлиц (≈3–5 с).</p>
      <div className="row gap wrap">
        <input placeholder="поиск: id, ОКВЭД, регион" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="small">выручка от, млрд ₽ <input type="number" style={{ width: 70 }} value={minRev} onChange={(e) => setMinRev(Number(e.target.value) || 0)} /></label>
        <label className="small"><input type="checkbox" checked={useLlm} disabled={!llm} onChange={(e) => setUseLlm(e.target.checked)} /> описание формулирует LLM</label>
      </div>
      <Err e={rows.error ?? err} />
      <table><tbody>{rows.data?.map((r) => (
        <tr key={r.id}><td className="mono">{r.id}</td><td>{r.okved} {r.okved_name}<div className="muted small">{r.region} · {r.client_type}</div></td>
          <td>{r.revenue_bln_rub} млрд ₽</td>
          <td>{r.imported ? <a href={`#/companies/${r.id}`}>открыть</a>
            : <button className="btn ghost" disabled={!!busy} onClick={() => imp(r.id)}>{busy === r.id ? "собираю…" : "добавить"}</button>}</td></tr>))}</tbody></table>
    </div>
  );
}

function Chips({ options, value, onChange }: { options: [string, string][]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="row gap wrap">
      {options.map(([k, l]) => (
        <button type="button" key={k} className={`chip ${value.includes(k) ? "on" : ""}`}
          onClick={() => onChange(value.includes(k) ? value.filter((x) => x !== k) : [...value, k])}>{l}</button>
      ))}
    </div>
  );
}

function NewCompanyForm({ meta, onCreated }: { meta: Meta; onCreated: (id: string) => void }) {
  const [f, setF] = useState({
    name: "", okved_code: "", okved_name: "", revenue_mln_rub: 3000, region: "Москва", city: "г. Москва",
    ownership: "private", client_type: "CLIENT", workers: "51-250", age_gradation: "6-15", countries: "",
    does: "", earns: "", depends: "", weak: "",
  });
  const [products, setProducts] = useState<string[]>(["RKO"]);
  const [drivers, setDrivers] = useState<string[]>([]);
  const [users, setUsers] = useState<{ name: string; role: string }[]>([{ name: "Генеральный директор", role: "ceo" }, { name: "Финансовый директор", role: "cfo" }]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<{ id: string }>("/companies", {
        method: "POST", body: JSON.stringify({
          name: f.name, okved_code: f.okved_code, okved_name: f.okved_name, revenue_mln_rub: Number(f.revenue_mln_rub),
          region: f.region, city: f.city, ownership: f.ownership, client_type: f.client_type, workers: f.workers,
          age_gradation: f.age_gradation, products, drivers, users, does: f.does, earns: f.earns, depends: f.depends, weak: f.weak,
          trade_countries: f.countries.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      });
      onCreated(r.id);
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }

  return (
    <form className="panel form" onSubmit={submit}>
      <h2>Новая мок-компания</h2>
      <p className="muted small">Факты и теги соберутся по шаблонам из введённых полей. Чем подробнее «От чего зависит», тем точнее агент подберёт новости.</p>
      <div className="grid2">
        <label>Название<input required value={f.name} onChange={set("name")} placeholder="Например, ТехноМаш Урал" /></label>
        <label>Выручка, млн ₽<input required type="number" min={1} value={f.revenue_mln_rub} onChange={set("revenue_mln_rub")} /></label>
        <label>Код ОКВЭД<input required value={f.okved_code} onChange={set("okved_code")} placeholder="25.62" pattern="\d{2}(\.\d{1,2}){0,2}" /></label>
        <label>Вид деятельности<input required value={f.okved_name} onChange={set("okved_name")} placeholder="Механическая обработка металлов" /></label>
        <label>Регион<input value={f.region} onChange={set("region")} /></label>
        <label>Город<input value={f.city} onChange={set("city")} /></label>
        <label>Собственность<select value={f.ownership} onChange={set("ownership")}>
          <option value="private">Частная</option><option value="state">Государственная</option><option value="foreign_capital">Иностранный капитал</option></select></label>
        <label>Тип клиента<select value={f.client_type} onChange={set("client_type")}>
          <option value="CLIENT">Клиент банка</option><option value="PROSPECT">Потенциальный клиент</option></select></label>
        <label>Страны ВЭД (через запятую, заглавными)<input value={f.countries} onChange={set("countries")} placeholder="КИТАЙ, ТУРЦИЯ" /></label>
      </div>
      <label>Продукты банка</label>
      <Chips options={PRODUCTS} value={products} onChange={setProducts} />
      <label>От каких макрофакторов зависит</label>
      <Chips options={meta.taxonomy.macro_factors.map((m) => [m.code, m.description.split(/[,(]/)[0]])} value={drivers} onChange={setDrivers} />
      <div className="grid2">
        <label>Чем занимается<textarea rows={2} value={f.does} onChange={set("does")} /></label>
        <label>Как зарабатывает<textarea rows={2} value={f.earns} onChange={set("earns")} /></label>
        <label>От чего зависит<textarea rows={2} value={f.depends} onChange={set("depends")} /></label>
        <label>Уязвимости<textarea rows={2} value={f.weak} onChange={set("weak")} /></label>
      </div>
      <label>Пользователи компании</label>
      {users.map((u, i) => (
        <div className="row gap" key={i}>
          <input value={u.name} onChange={(e) => setUsers(users.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
          <select value={u.role} onChange={(e) => setUsers(users.map((x, j) => (j === i ? { ...x, role: e.target.value } : x)))}>
            {meta.roles.map((r) => <option key={r} value={r}>{ROLE_RU[r]}</option>)}
          </select>
          <button type="button" className="btn ghost" onClick={() => setUsers(users.filter((_, j) => j !== i))}>×</button>
        </div>
      ))}
      <button type="button" className="btn ghost" onClick={() => setUsers([...users, { name: "", role: "other" }])}>+ пользователь</button>
      <Err e={err} />
      <div><button className="btn primary" disabled={busy}>{busy ? "Создаём…" : "Создать компанию"}</button></div>
    </form>
  );
}

export function CompanyDetail({ id }: { id: string }) {
  const c = useApi<any>(`/companies/${id}`);
  const [tab, setTab] = useState("narrative");
  if (c.error) return <Err e={c.error} />;
  if (!c.data) return <p className="muted">Загрузка…</p>;
  const d = c.data;
  return (
    <>
      <div className="page-h">
        <div><a href="#/companies" className="muted small">← Компании</a><h1>{d.name}</h1><div className="muted small">{id}</div></div>
        <a className="btn primary" href={`#/new/${id}`}>Запустить анализ новостей →</a>
      </div>
      <div className="row gap wrap">{d.users.map((u: UserT) => <Tag key={u.user_id}>{ROLE_RU[u.role]}: {u.name}</Tag>)}</div>
      <Tabs value={tab} onChange={setTab} tabs={[["narrative", "Описание"], ["facts", "Факты"], ["tags", "Теги"], ["cp", "Контрагенты"], ["raw", "Сырые данные"]]} />
      {tab === "narrative" && <div className="panel"><Md text={d.narrative} /></div>}
      {tab === "facts" && (
        <div className="panel"><table><thead><tr><th>id</th><th>Факт</th><th>Вид</th><th>Уверенность</th><th>Основание</th></tr></thead><tbody>
          {d.facts.map((f: any) => (
            <tr key={f.id}><td className="mono">{f.id.split(":")[1]}</td>
              <td>{f.statement}{f.reasoning && <div className="muted small">{f.reasoning}</div>}</td>
              <td><Tag>{f.kind}</Tag></td><td>{f.confidence}</td><td className="mono small">{f.basis.join(", ")}</td></tr>
          ))}</tbody></table></div>
      )}
      {tab === "tags" && <div className="panel"><Json value={d.tags} /></div>}
      {tab === "cp" && <div className="panel"><Json value={d.counterparties} /></div>}
      {tab === "raw" && <div className="panel"><table><tbody>
        {Object.entries(d.raw.row).map(([k, v]) => (
          <tr key={k}><td className="mono">{k}</td><td>{String(v ?? "—")}</td><td className="muted small">{d.raw.dictionary?.[k]}</td></tr>
        ))}</tbody></table></div>}
    </>
  );
}
