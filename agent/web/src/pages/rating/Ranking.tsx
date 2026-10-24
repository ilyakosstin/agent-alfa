import { useState } from "react";
import { useApi } from "../../api";
import { Err, Json, Tag } from "../../ui";
import { Bar, CHAN, DirTag, f2, Levels, Section, Stat, startJob, TierTag, usePoll } from "./shared";

export function Ranking({ ds, cid }: { ds: string; cid?: string }) {
  const companies = useApi<any[]>(`/rating/${ds}/companies`, [ds]);
  const list = (companies.data ?? []).filter((c) => c.has_profile);
  const id = cid || list[0]?.id;
  const q = usePoll<any>(id ? `/rating/${ds}/ranking/${id}` : null, 5000, [ds, id]);
  const [open, setOpen] = useState<string | null>(null);
  const [filter, setFilter] = useState("shown");
  const [err, setErr] = useState<string | null>(null);
  const d = q.data;
  const th = d?.thresholds;
  const rows = (d?.items ?? []).filter((x: any) => filter === "all" || (filter === "shown" ? ["critical", "shown"].includes(x.tier) : x.tier === filter));
  async function recalc(force: boolean) {
    try { await startJob(ds, { kind: "rate", company_ids: [id], force }); location.hash = "#/rating/overview"; } catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="stack">
      <div className="row between wrap gap">
        <h2 style={{ margin: 0 }}>Рейтинг сюжетов под компанию</h2>
        <div className="row gap">
          <select value={id ?? ""} onChange={(e) => (location.hash = `#/rating/rank/${e.target.value}`)}>{list.map((c) => <option key={c.id} value={c.id}>{c.name || c.id}</option>)}</select>
          <button className="btn" onClick={() => recalc(false)}>Досчитать</button><button className="btn" onClick={() => recalc(true)}>Пересчитать всё</button>
        </div>
      </div>
      <Err e={err || q.error} />
      {list.length === 0 && <div className="alert">В этом наборе нет профилей — постройте их на странице «Обзор».</div>}
      {d && <>
        <div className="rstats panel">
          <Stat k="критично" v={d.tiers.critical} /><Stat k="показывать" v={d.tiers.shown} /><Stat k="ниже порога" v={d.tiers.below_floor} /><Stat k="отсеяно до ИИ" v={d.tiers.below_pre} />
          <Stat k="пар с ИИ-проверкой" v={`${d.llm.pairs_with_llm} из ${d.llm.pairs}`} hint="LLM вызывается только для пар, у которых S_pre выше порога t_pre" />
          <Stat k="порог показа / критичности" v={`${th.t_floor} / ${th.t_crit}`} />
          <div className="row gap small" style={{ marginLeft: "auto" }}>
            {["shown", "critical", "below_floor", "all"].map((k) => <button key={k} className={`chip ${filter === k ? "on" : ""}`} onClick={() => setFilter(k)}>{({ shown: "показываемые", critical: "критичные", below_floor: "ниже порога", all: "все" } as any)[k]}</button>)}
          </div>
        </div>
        <div className="panel">
          <table className="tbl rank">
            <thead><tr><th>#</th><th>S</th><th>Уровень</th><th>Угроза / возможность</th><th>Каналы</th><th>Сюжет</th></tr></thead>
            <tbody>{rows.map((x: any, i: number) => (
              <>
                <tr key={x.story_id} className={open === x.story_id ? "open" : ""} onClick={() => setOpen(open === x.story_id ? null : x.story_id)} style={{ cursor: "pointer" }}>
                  <td className="muted">{i + 1}</td>
                  <td style={{ width: 150 }}><Bar v={x.S} marks={[th.t_floor, th.t_crit]} tone={x.tier === "critical" ? "bad" : x.tier === "shown" ? "ok" : ""} />{x.llm_called ? <span className="muted small" title="после ИИ-проверки пары"> ИИ</span> : <span className="muted small" title="только арифметика, без LLM"> без ИИ</span>}</td>
                  <td><TierTag t={x.tier} />{x.needs_review && <Tag tone="warn">проверить</Tag>}</td>
                  <td><DirTag d={x.direction} /></td>
                  <td style={{ width: 170 }}>{(["R_factor", "R_ins", "R_tag"] as const).map((k) => <div key={k} className="row" style={{ gap: 6 }}><span className="muted small" style={{ width: 62 }}>{CHAN[k]}</span><Bar v={x.channels[k]} w={80} tone="mini" /></div>)}</td>
                  <td style={{ maxWidth: 420 }}><b>{x.title}</b><div className="muted small">{x.story_id} · изданий {x.n_outlets} · свежесть {x.freshness.toFixed(2)}</div></td>
                </tr>
                {open === x.story_id && <tr key={x.story_id + "d"}><td colSpan={6} style={{ background: "var(--bg)" }}><ResultDetail ds={ds} cid={id} sid={x.story_id} /></td></tr>}
              </>))}
              {rows.length === 0 && <tr><td colSpan={6} className="muted">Нет оценок в этой категории.</td></tr>}</tbody>
          </table>
        </div>
      </>}
    </div>
  );
}

const APPL = ["не применимо", "слабо", "заметно", "прямо и сильно"];

export function ResultDetail({ ds, cid, sid }: { ds: string; cid: string; sid: string }) {
  const q = useApi<any>(`/rating/${ds}/result/${cid}/${sid}`, [ds, cid, sid]);
  if (q.error) return <Err e={q.error} />;
  const r = q.data;
  if (!r) return <p className="muted">Загрузка…</p>;
  const w = r.weights;
  const term = (name: string, wt: number, v: number) => `(1 − ${wt}·${v.toFixed(2)})`;
  return (
    <div className="stack" style={{ padding: "6px 4px" }}>
      <Section title="Как получена оценка" right={<span className="row gap"><TierTag t={r.tier} /><DirTag d={r.direction} /><a href={`#/rating/stories/${sid}`}>сюжет →</a><a href={`#/rating/profiles/${cid}`}>профиль →</a></span>}>
        <pre className="json">{`S = 1 − ${term("f", w.w_factor, r.channels.R_factor)} · ${term("i", w.w_insight, r.channels.R_ins)} · ${term("t", w.w_tag, r.channels.R_tag)} = ${r.S.toFixed(3)}
каналы: R_factor = ${r.channels.R_factor.toFixed(3)} · R_ins = ${r.channels.R_ins.toFixed(3)} · R_tag = ${r.channels.R_tag.toFixed(3)}   (достоверность ×${r.certainty_mult})
до ИИ-проверки: S_pre = ${r.S_pre.toFixed(3)} ${r.llm.called ? `(порог t_pre = ${r.formulas.thresholds.t_pre} пройден → вызов LLM)` : "(LLM не вызывался)"}
свежесть ${r.freshness} → ранг ${r.rank.toFixed(3)}`}</pre>
        {r.direction_note && <div className="small"><Tag tone="ai">ИИ</Tag> {r.direction_note}</div>}
        {r.trace.flags.length > 0 && <div style={{ marginTop: 6 }}>{r.trace.flags.map((f: string) => <Tag key={f} tone="warn">{f}</Tag>)}</div>}
        {r.llm.called && <div className="muted small" style={{ marginTop: 4 }}>LLM: вызовов {r.llm.calls}, токенов {r.llm.tokens}, {r.llm.cost_rub} ₽{r.llm.cached ? " (из кэша)" : ""}</div>}
      </Section>

      <Section title="Канал факторов риска: сила влияния сюжета × зависимость компании">
        <div className="muted small">m = √(сила × зависимость), знака нет; затем множитель применимости от ИИ (шкала <code>factor_applicability</code>), свёртка по факторам — затухающий noisy-OR.</div>
        <table className="tbl"><thead><tr><th>Фактор</th><th>Сила сюжета</th><th>Зависимость компании</th><th>m</th><th>Применимость (ИИ)</th><th>m итог</th><th>Угроза / возможность</th><th>Пояснение</th></tr></thead>
          <tbody>{r.drivers.map((d: any) => (
            <tr key={d.factor} className={d.applicability_mult === 0 ? "dim" : ""}>
              <td><b>{d.factor_name}</b><div className="mono muted">{d.factor}</div></td>
              <td><Levels level={d.shock_level} /> {d.shock}</td>
              <td><Levels level={d.dep_level} /> {d.dep} <Tag tone={d.dep_confidence === "high" ? "co" : d.dep_confidence === "medium" ? "news" : "ai"}>{d.dep_confidence}</Tag></td>
              <td>{d.m.toFixed(2)}</td>
              <td>{d.applicability == null ? "—" : `${APPL[d.applicability]} ×${d.applicability_mult}`}</td>
              <td><b>{d.m_final.toFixed(2)}</b></td><td><DirTag d={d.direction} /></td>
              <td className="small">{d.llm_why && <div><Tag tone="ai">ИИ</Tag> {d.llm_why}</div>}{d.dep_why.slice(0, 2).map((x: string, i: number) => <div key={i} className="muted"><Tag tone="co">профиль</Tag> {x}</div>)}
                {d.shock_quote && <blockquote className="small">«{d.shock_quote}»</blockquote>}</td></tr>))}
            {r.drivers.length === 0 && <tr><td colSpan={8} className="muted">Сюжет не затрагивает факторов риска.</td></tr>}</tbody></table>
      </Section>

      <Section title="Канал тегов: актуальна ли тематика сюжета бизнесу">
        {r.tags.audience_scope === "universal" ? <div className="muted">Сюжет адресован всем (макрособытие): канал тегов даёт 0 и не фильтрует — оценку определяют факторы.</div> :
          r.tags.matched.map((m: any, i: number) => (
            <div key={i} className="claim" style={{ padding: "6px 10px", marginBottom: 4 }}>
              <div className="row between"><span>клауза: {m.items.map((it: any) => it.audience_tag.split(".").slice(1).join(".")).join(" И ")}</span><b>{m.clause_score.toFixed(2)}</b></div>
              <table className="tbl small"><tbody>{m.items.map((it: any, j: number) => <tr key={j}><td>{it.audience_tag}</td><td>→ {it.company_tag ?? "нет у компании"}</td><td>сходство {it.sim}</td><td>редкость {it.idf}</td></tr>)}</tbody></table></div>))}
        {r.tags.special?.length > 0 && <><h4>SPECIAL (эмбеддинги)</h4>{r.tags.special.map((s: any, i: number) => <div key={i} className="small"><Tag tone="ai">{s.kind === "story_special" ? "адресат сюжета" : "SPECIAL компании"}</Tag> {s.text} — {s.score}{s.cos != null && ` (cos ${s.cos})`}{s.why && ` · ${s.why}`}</div>)}</>}
      </Section>

      <Section title="Канал инсайтов">
        {r.insights.length === 0 ? <div className="muted">Подходящих инсайтов нет.</div> : r.insights.map((i: any) => (
          <div key={i.id} className="claim" style={{ padding: "6px 10px", marginBottom: 4 }}>
            <div className="row between"><b>{i.content}</b><span className="small">совпадение по тегам {i.tag_rel}{i.grade != null && <> · оценка ИИ {i.grade}/3</>}</span></div>
            {i.action && <div className="small"><Tag tone="ai">действие</Tag> {i.action}</div>}{i.conditions && <div className="small muted">условия: {i.conditions}</div>}
          </div>))}
      </Section>
    </div>
  );
}
