import { useState } from "react";
import { api, useApi } from "../../api";
import { Collapsible, Err, Json, Tag } from "../../ui";
import { Bar, Chips, DirTag, Levels, Section, startJob, usePoll } from "./shared";

export function ProfilesList({ ds }: { ds: string }) {
  const q = usePoll<any[]>(`/rating/${ds}/companies`, 4000, [ds]);
  const [err, setErr] = useState<string | null>(null);
  async function build(id: string) {
    try { await startJob(ds, { kind: "onboard", company_ids: [id], force: true }); location.hash = "#/rating/overview"; } catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="stack">
      <div className="row between wrap"><h2 style={{ margin: 0 }}>Профили компаний</h2><a className="btn primary" href="#/rating/profiles/new">+ Новая компания (анкета)</a></div>
      <Err e={err || q.error} />
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>Компания</th><th>Полнота анкеты</th><th>Теги</th><th>Факторов</th><th>SPECIAL</th><th>Оценок</th><th>Флаги</th><th /></tr></thead>
          <tbody>{q.data?.map((c) => (
            <tr key={c.id}>
              <td>{c.has_profile ? <a href={`#/rating/profiles/${c.id}`}><b>{c.name || c.id}</b></a> : <b>{c.name || c.id}</b>}<div className="muted small">{c.id}{c.profile_version ? ` · v${c.profile_version}` : ""}</div></td>
              <td>{c.completeness != null ? <Bar v={c.completeness} w={90} tone="ok" label={`${Math.round(c.completeness * 100)}%`} /> : "—"}</td>
              <td>{c.tags ?? "—"}</td><td>{c.dependency ?? "—"}</td><td>{c.special ?? "—"}</td>
              <td>{c.has_profile ? <a href={`#/rating/rank/${c.id}`}>{c.results}</a> : "—"}</td>
              <td>{(c.flags ?? []).map((f: string) => <Tag key={f} tone="warn">{f}</Tag>)}</td>
              <td>{c.has_answers && <button className="btn ghost" onClick={() => build(c.id)}>{c.has_profile ? "Пересобрать" : "Построить профиль"}</button>}</td>
            </tr>))}
            {q.data?.length === 0 && <tr><td colSpan={8} className="muted">Нет анкет в этом наборе. Заполните анкету новой компании.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const FACET_RU: Record<string, string> = { INDUSTRY: "Отрасль", REGION: "Регион", COUNTRY: "Страна", COMMODITY: "Товар", PROPERTY: "Свойства бизнеса" };
const CAT_RU: Record<string, string> = { SOC: "Социальные", TECH: "Технологические", ECON: "Экономические", ENV: "Экологические", POL: "Политические", LEG: "Правовые", ETH: "Этические" };
const CONF: Record<string, string> = { high: "по данным анкеты", medium: "по отраслевому приору", low: "оценка ИИ" };

export function ProfileDetail({ ds, id }: { ds: string; id: string }) {
  const q = useApi<any>(`/rating/${ds}/profiles/${id}`, [ds, id]);
  const res = useApi<any>("/rating/resources");
  const p = q.data;
  if (q.error) return <><a href="#/rating/profiles">← Профили</a><Err e={q.error} /></>;
  if (!p) return <p className="muted">Загрузка…</p>;
  const qs: Record<string, any> = Object.fromEntries((res.data?.questionnaire.questions ?? []).map((x: any) => [x.id, x]));
  const byFacet: Record<string, any[]> = {};
  p.tags_view.forEach((t: any) => (byFacet[t.facet] ||= []).push(t));
  const byCat: Record<string, any[]> = {};
  p.dependency_view.forEach((d: any) => (byCat[d.category] ||= []).push(d));
  return (
    <div className="stack">
      <a href="#/rating/profiles">← Профили</a>
      <div className="row between wrap"><div><h2 style={{ margin: 0 }}>{p.name || p.company_id}</h2><div className="muted small">{p.company_id} · версия профиля {p.profile_version} · полнота анкеты {Math.round(p.completeness * 100)}%</div></div>
        <a className="btn" href={`#/rating/rank/${id}`}>Рейтинг сюжетов →</a></div>
      <Section title="Описание (ИИ по ответам анкеты)"><p style={{ margin: 0 }}>{p.description}</p>
        {p.flags?.length > 0 && <div style={{ marginTop: 6 }}><Chips tone="warn" items={p.flags} /></div>}</Section>

      <Section title={`Вектор зависимости от факторов риска (${p.dependency_view.length})`}>
        <div className="muted small" style={{ marginBottom: 6 }}>Насколько изменения фактора могут повлиять на бизнес — в любую сторону. Шкала 0–4 из <code>scales.json</code>; источник уровня: правила анкеты (high) → отраслевой приор (medium) → оценка ИИ (low).</div>
        {Object.entries(byCat).map(([cat, items]) => (
          <div key={cat} style={{ marginBottom: 10 }}>
            <h4>{CAT_RU[cat] ?? cat}</h4>
            <table className="tbl"><tbody>{items.map((d) => (
              <tr key={d.factor}>
                <td style={{ width: "28%" }}><b>{d.name}</b><div className="mono muted">{d.factor}</div></td>
                <td style={{ width: 120 }}><Levels level={d.level} /> <span className="small">{d.level}/4</span></td>
                <td style={{ width: 130 }}><Bar v={d.value} w={100} /></td>
                <td style={{ width: 150 }}><Tag tone={d.confidence === "high" ? "co" : d.confidence === "medium" ? "news" : "ai"}>{CONF[d.confidence]}</Tag></td>
                <td className="small muted">{d.why.map((w: string, i: number) => <div key={i}>{w}</div>)}</td>
              </tr>))}</tbody></table>
          </div>))}
        {p.low_confidence_factors?.length > 0 && <div className="alert">Низкая уверенность по важным факторам (кандидаты на уточняющий вопрос): {p.low_confidence_factors.join(", ")}</div>}
      </Section>

      <Section title={`Теги (${p.tags_view.length}) и SPECIAL (${p.special.length})`}>
        {Object.entries(byFacet).map(([f, ts]) => (
          <div key={f} style={{ marginBottom: 8 }}><h4>{FACET_RU[f] ?? f}</h4>
            <div className="row wrap" style={{ gap: 6 }}>{ts.map((t, i) => (
              <span key={i} className={`tag ${t.source === "llm" ? "ai" : "co"}`} title={`${t.tag}\nвес ${t.weight.toFixed(2)} · уверенность ${t.confidence}\n${t.evidence.join("\n")}`}>
                {t.name}{t.role ? ` (${t.role === "INPUT" ? "покупает" : "продаёт"})` : ""}{t.weight < 1 ? ` ${Math.round(t.weight * 100)}%` : ""}</span>))}</div></div>))}
        <h4>SPECIAL — особенности, не выражаемые тегами (эмбеддинги)</h4>
        {p.special.length === 0 ? <div className="muted small">нет</div> : p.special.map((s: any, i: number) => (
          <div key={i} className="claim" style={{ padding: "6px 10px", marginBottom: 4 }}><Tag tone="ai">SPECIAL</Tag> {s.text}<div className="muted small">{s.evidence.join(" ")}</div></div>))}
        {p.suggested_tags?.length > 0 && <><h4>Предложенные ИИ теги (низкая уверенность — не применены)</h4><Json value={p.suggested_tags} /></>}
      </Section>

      <Section title="Ответы анкеты">
        <table className="tbl"><tbody>{Object.entries(p.answers).map(([k, v]) => (
          <tr key={k}><td className="mono" style={{ width: 54 }}>{k}</td><td style={{ width: "42%" }}>{qs[k]?.text ?? ""}</td><td className="small">{typeof v === "string" ? v : JSON.stringify(v)}</td></tr>))}</tbody></table>
      </Section>
      <Collapsible title="Профиль как JSON"><Json value={{ ...p, tags_view: undefined, dependency_view: undefined }} /></Collapsible>
    </div>
  );
}

// --------------------------------------------------------------------------- форма анкеты
export function OnboardForm({ ds }: { ds: string }) {
  const res = useApi<any>("/rating/resources");
  const existing = useApi<any[]>(`/rating/${ds}/companies`, [ds]);
  const [cid, setCid] = useState("");
  const [name, setName] = useState("");
  const [ans, setAns] = useState<Record<string, any>>({});
  const [err, setErr] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!res.data) return <p className="muted">Загрузка…</p>;
  const tags: any[] = res.data.tags.tags;
  const qs: any[] = res.data.questionnaire.questions;
  const set = (id: string, v: any) => setAns((a) => ({ ...a, [id]: v }));

  async function load(from: string) {
    if (!from) return;
    const r = await api<any>(`/rating/${ds}/answers/${from}`);
    setAns(r.answers); setName(r.name); setCid(from + "_copy");
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr(null);
    try {
      const clean = Object.fromEntries(Object.entries(ans).filter(([, v]) => v !== "" && v != null && !(Array.isArray(v) && v.length === 0) && !(typeof v === "object" && !Array.isArray(v) && Object.keys(v).length === 0)));
      await startJob(ds, { kind: "onboard", company: { company_id: cid.trim(), name: name.trim(), answers: clean } });
      location.hash = "#/rating/overview";
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }
  const shown = qs.filter((q) => more || q.tier === "core");
  return (
    <form className="stack" onSubmit={submit}>
      <a href="#/rating/profiles">← Профили</a>
      <h2 style={{ margin: 0 }}>Новая компания: анкета</h2>
      <div className="muted small">Анкета — единственный источник вопросов (<code>resources/questionnaire.json</code>): ответы превращаются в теги и уровни зависимости от факторов риска, свободный ответ — в SPECIAL.</div>
      <Err e={err} />
      <div className="panel form narrow">
        <label>Идентификатор (латиница, без пробелов)<input value={cid} onChange={(e) => setCid(e.target.value)} required pattern="[A-Za-z0-9_\-]+" /></label>
        <label>Название<input value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label>Заполнить по образцу<select onChange={(e) => load(e.target.value)} defaultValue=""><option value="">— пустая анкета —</option>{existing.data?.filter((c) => c.has_answers || c.has_profile).map((c) => <option key={c.id} value={c.id}>{c.name || c.id}</option>)}</select></label>
      </div>
      {shown.map((q) => <Question key={q.id} q={q} tags={tags} value={ans[q.id]} onChange={(v) => set(q.id, v)} />)}
      <label className="small"><input type="checkbox" checked={more} onChange={(e) => setMore(e.target.checked)} /> показать уточняющие вопросы ({qs.filter((q) => q.tier !== "core").length})</label>
      <div><button className="btn primary" disabled={busy || !cid.trim()}>Построить профиль</button></div>
    </form>
  );
}

function Question({ q, tags, value, onChange }: { q: any; tags: any[]; value: any; onChange: (v: any) => void }) {
  const opts: any[] = q.options ?? [];
  let body: JSX.Element;
  if (q.type === "single") {
    body = <div className="row wrap" style={{ gap: 6 }}>{opts.map((o) => <button type="button" key={o.value} className={`chip ${value === o.value ? "on" : ""}`} onClick={() => onChange(value === o.value ? undefined : o.value)}>{o.label}</button>)}</div>;
  } else if (q.type === "multi") {
    const cur: string[] = value ?? [];
    body = <div className="row wrap" style={{ gap: 6 }}>{opts.map((o) => <button type="button" key={o.value} className={`chip ${cur.includes(o.value) ? "on" : ""}`}
      onClick={() => onChange(cur.includes(o.value) ? cur.filter((x) => x !== o.value) : [...cur, o.value])}>{o.label}</button>)}</div>;
  } else if (q.type === "shares") {
    const cur: Record<string, number> = value ?? {};
    const tot = Object.values(cur).reduce((a, b) => a + (Number(b) || 0), 0);
    body = <div className="col" style={{ gap: 4 }}>{opts.map((o) => (
      <label key={o.value} className="row between" style={{ gap: 10, maxWidth: 520 }}><span>{o.label}</span>
        <input type="number" min={0} max={100} style={{ width: 80 }} value={cur[o.value] ?? ""} onChange={(e) => onChange({ ...cur, [o.value]: e.target.value === "" ? 0 : Number(e.target.value) })} />
      </label>))}<span className={`small ${Math.abs(tot - 100) <= 5 ? "ok" : "warn"}`}>сумма: {tot}% (нужно 100%)</span></div>;
  } else if (q.type === "tags") {
    const cur: any[] = value ?? [];
    const facetTags = tags.filter((t) => q.facets.includes(t.facet));
    const roles = q.with_role;
    body = <div className="col" style={{ gap: 6 }}>
      {cur.map((c, i) => (
        <div key={i} className="row gap wrap"><Tag>{tags.find((t) => t.id === c.tag)?.name}</Tag>
          {roles && <select value={c.role ?? "INPUT"} onChange={(e) => onChange(cur.map((x, j) => (j === i ? { ...x, role: e.target.value } : x)))}><option value="INPUT">покупаем</option><option value="OUTPUT">продаём</option></select>}
          {q.with_share && <input type="number" min={0} max={100} style={{ width: 70 }} placeholder="% выручки" value={c.share ?? ""} onChange={(e) => onChange(cur.map((x, j) => (j === i ? { ...x, share: Number(e.target.value) } : x)))} />}
          <button type="button" className="btn ghost" onClick={() => onChange(cur.filter((_, j) => j !== i))}>×</button></div>))}
      {cur.length < (q.max_choices ?? 99) && (
        <select value="" onChange={(e) => e.target.value && onChange([...cur, { tag: e.target.value, ...(roles ? { role: "INPUT" } : {}), ...(q.with_share ? { share: 100 } : {}) }])}>
          <option value="">+ добавить…</option>{facetTags.map((t) => <option key={t.id} value={t.id}>{"· ".repeat(Math.max(0, t.depth - 1))}{t.name}</option>)}
        </select>)}
    </div>;
  } else {
    body = <textarea rows={4} maxLength={q.max_chars} value={value ?? ""} onChange={(e) => onChange(e.target.value)} />;
  }
  return <div className="panel"><div className="row between wrap"><b>{q.text}</b><span className="muted small">{q.id}{q.required ? " · обязательный" : ""}</span></div>{q.help && <div className="muted small">{q.help}</div>}<div style={{ marginTop: 8 }}>{body}</div></div>;
}
