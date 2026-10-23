import { useState } from "react";
import { useApi } from "../api";
import { Err, fmtDate, Json, Tabs, Tag } from "../ui";

const TABS: [string, string][] = [["news", "Лента новостей"], ["web", "Веб-страницы"], ["alfa", "Документы Альфы"],
  ["macro", "Макро"], ["eval", "Сценарии eval"]];

export function DataBrowser({ tab, id, src }: { tab: string; id?: string; src: string }) {
  return (
    <>
      <div className="page-h"><h1>Мок-данные</h1></div>
      <Tabs tabs={TABS} value={tab} onChange={(k) => (location.hash = `#/data/${k}`)} />
      {tab === "news" && (id ? <ArticleView path={`/data/news/${id}?src=${src}`} back="#/data/news" /> : <NewsList />)}
      {tab === "web" && (id ? <ArticleView path={`/data/web/${id}`} back="#/data/web" /> : <WebList />)}
      {tab === "alfa" && <AlfaList open={id} />}
      {tab === "macro" && <Macro />}
      {tab === "eval" && <EvalData />}
    </>
  );
}

function NewsList() {
  const [q, setQ] = useState("");
  const l = useApi<any[]>("/data/news");
  const rows = (l.data ?? []).filter((x) => (x.title + x.summary + x.source).toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <input className="search" placeholder="Поиск по заголовку, источнику…" value={q} onChange={(e) => setQ(e.target.value)} />
      <Err e={l.error} />
      <div className="panel"><table><thead><tr><th>#</th><th>Новость</th><th>Источник</th><th>Дата</th><th>Релевантность</th><th>Тип</th></tr></thead><tbody>
        {rows.map((x) => (
          <tr key={x.id} className="click" onClick={() => (location.hash = `#/data/news/${x.id}`)}>
            <td className="mono">{x.id}</td><td><b>{x.title}</b><div className="muted small">{x.summary}</div></td>
            <td>{x.source}<div className="muted small">доверие {x.trust}</div></td><td>{fmtDate(x.published_at)}</td>
            <td>{x.business_relevance}</td><td><Tag>{x.event_type}</Tag></td>
          </tr>
        ))}</tbody></table></div>
    </>
  );
}

function WebList() {
  const l = useApi<any[]>("/data/web");
  return (
    <div className="panel"><table><thead><tr><th>Страница</th><th>Домен</th><th>Дата</th><th>Доверие</th></tr></thead><tbody>
      {l.data?.map((x) => (
        <tr key={x.slug} className="click" onClick={() => (location.hash = `#/data/web/${x.slug}`)}>
          <td><b>{x.title}</b><div className="muted small">{x.snippet}</div></td><td>{x.domain}</td><td>{fmtDate(x.published_at)}</td><td>{x.trust}</td>
        </tr>
      ))}</tbody></table></div>
  );
}

function ArticleView({ path, back }: { path: string; back: string }) {
  const a = useApi<any>(path);
  if (a.error) return <Err e={a.error} />;
  if (!a.data) return <p className="muted">Загрузка…</p>;
  const d = a.data;
  if (d.poison_pill) return <div className="panel"><a href={back}>← Назад</a><h2>{d.title}</h2><Tag tone="warn">{d.poison_pill}</Tag><Json value={d} /></div>;
  const h = d.header;
  return (
    <div className="panel">
      <a href={back}>← Назад</a>
      <h2>{d.title}</h2>
      <div className="muted small">{d.source} · {fmtDate(d.published_at)} · доверие {d.trust} · <a href={d.url}>{d.url}</a>{d.event_id && <> · событие {d.event_id}</>}</div>
      {h && <div className="row gap wrap" style={{ margin: "10px 0" }}>
        <Tag>{h.event_type}</Tag><Tag>{h.direction}</Tag><Tag>{h.horizon}</Tag><Tag>релевантность {h.business_relevance}</Tag>
        {[...h.okved_sections, ...h.products_affected, ...h.macro_factors].map((t: string) => <Tag key={t} tone="bank">{t}</Tag>)}
      </div>}
      {h && <p><i>{h.summary}</i></p>}
      {d.paragraphs?.map((p: string, i: number) => <p key={i}>{p}</p>)}
      {d.facts?.length > 0 && <><h3>Факты</h3><ul>{d.facts.map((f: any, i: number) => <li key={i}><Tag>{f.kind}</Tag> {f.text}</li>)}</ul></>}
    </div>
  );
}

function AlfaList({ open }: { open?: string }) {
  const l = useApi<any[]>("/data/alfa");
  return (
    <div className="stack">
      {l.data?.map((d) => (
        <div key={d.doc_id} className="panel" style={open === d.doc_id ? { outline: "2px solid var(--accent)" } : undefined}>
          <h3>{d.title}</h3>
          <div className="muted small">{d.doc_id} · {d.date}</div>
          <div className="row gap wrap">{Object.values(d.tags).flat().map((t: any) => <Tag key={t} tone="bank">{t}</Tag>)}</div>
          {d.paragraphs.map((p: any) => <p key={p.id}><span className="mono muted">{p.id}</span> {p.text}</p>)}
        </div>
      ))}
    </div>
  );
}

function Macro() {
  const m = useApi<any>("/data/macro");
  if (!m.data) return <Err e={m.error} />;
  const rows = m.data.elasticities_csv.trim().split("\n").map((l: string) => l.split(","));
  return (
    <div className="stack">
      <div className="panel"><h3>Снимок макро ({m.data.snapshot.as_of})</h3><table><tbody>
        {Object.entries(m.data.snapshot).filter(([, v]) => typeof v === "object").map(([k, v]: any) => (
          <tr key={k}><td className="mono">{k}</td><td><b>{v.value} {v.unit}</b></td><td className="muted small">{v.source}</td></tr>
        ))}</tbody></table><p className="muted small">{m.data.snapshot.note}</p></div>
      <div className="panel"><h3>Эластичности</h3><table><thead><tr>{rows[0].map((h: string) => <th key={h}>{h}</th>)}</tr></thead><tbody>
        {rows.slice(1).map((r: string[], i: number) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
    </div>
  );
}

function EvalData() {
  const e = useApi<Record<string, string>>("/data/eval");
  return <div className="stack">{e.data && Object.entries(e.data).map(([k, v]) => <div key={k} className="panel"><h3>{k}</h3><pre className="json">{v}</pre></div>)}</div>;
}
