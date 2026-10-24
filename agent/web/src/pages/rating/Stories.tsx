import { useState } from "react";
import { useApi } from "../../api";
import { Collapsible, Err, Json, Tag } from "../../ui";
import { Bar, Chips, DirTag, f2, Levels, Section, TierTag, usePoll } from "./shared";

const ET_RU: Record<string, string> = { monetary_policy: "ДКП", fiscal_policy: "бюджет и поддержка", tax: "налоги", regulation: "регулирование", sanctions: "санкции",
  foreign_trade: "внешняя торговля", fx: "курсы", prices_commodities: "цены на сырьё", inflation_consumer: "инфляция и спрос", labor_market: "рынок труда",
  macro_statistics: "макростатистика", financial_markets: "финрынки", real_estate_construction: "недвижимость и стройка", logistics_infrastructure: "логистика",
  technology: "технологии", m_and_a: "M&A", company_report: "отчётность компаний", bankruptcy_court: "банкротства и суды", industry_trend: "отраслевой тренд", other: "прочее" };
const ST_RU: Record<string, string> = { new: "новый", developing: "развивается", closed: "закрыт" };

export function StoriesList({ ds }: { ds: string }) {
  const q = usePoll<any[]>(`/rating/${ds}/stories`, 5000, [ds]);
  const [s, setS] = useState("");
  const [st, setSt] = useState("");
  const rows = (q.data ?? []).filter((x) => (!s || (x.title + x.lead).toLowerCase().includes(s.toLowerCase())) && (!st || x.status === st));
  return (
    <div className="stack">
      <div className="row between wrap"><h2 style={{ margin: 0 }}>Сюжеты ({q.data?.length ?? 0})</h2>
        <div className="row gap"><input className="search" style={{ margin: 0 }} placeholder="Поиск…" value={s} onChange={(e) => setS(e.target.value)} />
          <select value={st} onChange={(e) => setSt(e.target.value)}><option value="">все статусы</option>{Object.entries(ST_RU).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div></div>
      <Err e={q.error} />
      <div className="muted small">Сюжет — одно событие, о котором написали разные издания (плюс продолжения). Релевантность считается для сюжета целиком; статьи служат доказательствами.</div>
      <div className="panel">
        <table className="tbl">
          <thead><tr><th>Сюжет</th><th>Тип</th><th>Статей / изданий</th><th>Ведущие факторы риска</th><th>Адресат</th><th>Обновлён</th></tr></thead>
          <tbody>{rows.map((x) => (
            <tr key={x.story_id}>
              <td style={{ maxWidth: 420 }}><a href={`#/rating/stories/${x.story_id}`}><b>{x.title}</b></a>
                <div className="muted small">{x.story_id} · {ST_RU[x.status]} · карточка v{x.card_version}{!x.analyzed && " · анализ не готов"} {x.flags.map((f: string) => <Tag key={f} tone="warn">{f}</Tag>)}</div></td>
              <td className="small">{ET_RU[x.event_type] ?? x.event_type}</td>
              <td>{x.n_articles} / {x.n_outlets}</td>
              <td>{x.top_factors.map((f: any) => <div key={f.factor} className="small"><Levels level={f.level} /> {f.name}</div>)}</td>
              <td className="small">{x.audience_scope === "universal" ? "все компании" : "целевой"} · инсайтов {x.n_insights}</td>
              <td className="small">{x.last_updated.slice(0, 16).replace("T", " ")}</td>
            </tr>))}
            {rows.length === 0 && <tr><td colSpan={6} className="muted">Сюжетов нет — запустите конвейер (Обзор).</td></tr>}</tbody>
        </table>
      </div>
    </div>
  );
}

export function StoryDetail({ ds, id }: { ds: string; id: string }) {
  const q = useApi<any>(`/rating/${ds}/stories/${id}`, [ds, id]);
  const [open, setOpen] = useState<string | null>(null);
  if (q.error) return <><a href="#/rating/stories">← Сюжеты</a><Err e={q.error} /></>;
  const s = q.data;
  if (!s) return <p className="muted">Загрузка…</p>;
  return (
    <div className="stack">
      <a href="#/rating/stories">← Сюжеты</a>
      <div><h2 style={{ margin: 0 }}>{s.title}</h2>
        <div className="row wrap gap small muted" style={{ marginTop: 4 }}>
          <span>{s.story_id}</span><Tag>{ET_RU[s.event_type] ?? s.event_type}</Tag>{s.categories.map((c: string) => <Tag key={c} tone="news">{c}</Tag>)}
          <Tag>{ST_RU[s.status]}</Tag><Tag>горизонт: {s.horizon}</Tag><Tag tone={s.certainty.level >= 3 ? "co" : "warn"}>достоверность: {s.certainty.label ?? s.certainty.level}</Tag>
          <span>карточка v{s.card_version}</span>{s.previous_story_id && <a href={`#/rating/stories/${s.previous_story_id}`}>связан с {s.previous_story_id}</a>}
          {s.flags.map((f: string) => <Tag key={f} tone="warn">{f}</Tag>)}</div></div>
      <Section title="Карточка сюжета"><p style={{ margin: "0 0 8px" }}>{s.lead}</p>
        {s.facts.length > 0 && <><h4>Факты с дословными цитатами</h4>
          <ul className="claims">{s.facts.map((f: any, i: number) => <li key={i} className="claim" style={{ padding: "6px 10px" }}><Tag tone={f.kind === "fact" ? "co" : "warn"}>{f.kind}</Tag> {f.text}<blockquote className="small">«{f.quote}»</blockquote><span className="mono muted">статья {f.article_id}</span></li>)}</ul></>}
      </Section>

      <Section title={`Статьи (${s.articles.length}) — как склеены`}>
        <table className="tbl"><thead><tr><th>Издание</th><th>Заголовок</th><th>Роль</th><th>Совпадение</th><th>Время</th></tr></thead>
          <tbody>{s.articles.map((a: any) => (
            <tr key={a.article_id} onClick={() => setOpen(open === a.article_id ? null : a.article_id)} style={{ cursor: "pointer" }}>
              <td>{a.source_name || a.source}<div className="muted small">доверие {a.trust}</div></td><td>{a.title}{open === a.article_id && <div className="small muted" style={{ marginTop: 6 }}>{a.summary}<br />{a.text}</div>}</td>
              <td><Tag tone={a.role === "main" ? "co" : a.role === "update" ? "news" : ""}>{({ main: "главная", representative: "издание", update: "обновление", repeat: "повтор" } as any)[a.role]}</Tag></td>
              <td className="small">{a.same_event_level == null ? "—" : `уровень ${a.same_event_level}`}</td><td className="small">{a.published_at.slice(0, 16).replace("T", " ")}</td></tr>))}</tbody></table>
        <div className="muted small">Изданий: {s.n_outlets} · максимальное доверие {s.max_trust} · «громкость» события (не входит в релевантность): {s.importance_prior}</div>
      </Section>

      <Section title="Вектор влияния сюжета на факторы риска (без знака)">
        <div className="muted small">Сила: 0 нет · 1 фоновое · 2 заметное · 3 сильное · 4 экстремальное (шкала <code>impact_magnitude</code>). Направление не оценивается: угроза это или возможность решается для конкретной компании.</div>
        {s.impact_view.length === 0 ? <div className="muted">Фактор не затронут{s.flags.includes("noise") ? " — шум (не про бизнес)" : ""}.</div> :
          <table className="tbl"><tbody>{s.impact_view.map((f: any) => (
            <tr key={f.factor}><td style={{ width: "26%" }}><b>{f.name}</b><div className="mono muted">{f.factor}</div></td><td style={{ width: 130 }}><Levels level={f.level} /> {f.level}/4</td>
              <td className="small">{f.why}{f.quote && <blockquote className="small">«{f.quote}»</blockquote>}{f.flags.map((x: string) => <Tag key={x} tone="warn">{x}</Tag>)}</td></tr>))}</tbody></table>}
      </Section>

      <Section title="Адресат: кому адресовано событие">
        {s.audience_scope === "universal" ? <div>Касается всех компаний (макрособытие) — канал тегов не используется.</div> :
          s.audience_view.map((cl: any[], i: number) => <div key={i} className="row wrap" style={{ gap: 6, marginBottom: 4 }}>{i > 0 && <span className="muted small">ИЛИ</span>}
            {cl.map((it, j) => <span key={j} className="row" style={{ gap: 4 }}>{j > 0 && <span className="muted small">И</span>}<Tag tone="news">{it.name}{it.role ? ` (${it.role})` : ""}</Tag></span>)}</div>)}
        {s.special_audience.length > 0 && <><h4>SPECIAL-адресат (эмбеддинги)</h4>{s.special_audience.map((t: string, i: number) => <div key={i}><Tag tone="ai">SPECIAL</Tag> {t}</div>)}</>}
      </Section>

      <Section title={`Инсайты — возможности (${s.insights.length})`}>
        {s.insights.length === 0 ? <div className="muted">нет</div> : s.insights.map((i: any) => <div key={i.id} className="claim" style={{ padding: "8px 12px", marginBottom: 6 }}>
          <b>{i.content}</b><div className="small muted" style={{ marginTop: 4 }}>адресат: {i.audience.length === 0 ? "для всех" : i.audience.map((cl: any[]) => cl.map((x) => x.tag.split(".").pop()).join(" И ")).join(" ИЛИ ")}</div></div>)}
      </Section>

      <Section title="Оценки для компаний">
        {s.scores.length === 0 ? <div className="muted">Оценок нет — запустите оценку.</div> : <table className="tbl"><tbody>{s.scores.map((r: any) => (
          <tr key={r.company_id}><td><a href={`#/rating/rank/${r.company_id}`}>{r.company_id}</a></td><td style={{ width: 150 }}><Bar v={r.S} marks={[]} tone={r.tier === "critical" ? "bad" : r.tier === "shown" ? "ok" : ""} /></td><td><TierTag t={r.tier} /></td><td><DirTag d={r.direction} /></td></tr>))}</tbody></table>}
      </Section>
      <Collapsible title="Сюжет как JSON"><Json value={{ ...s, articles: undefined, impact_view: undefined, audience_view: undefined }} /></Collapsible>
    </div>
  );
}
