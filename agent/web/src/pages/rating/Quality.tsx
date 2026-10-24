import { useState } from "react";
import { useApi } from "../../api";
import { Err, Tag } from "../../ui";
import { Section, Stat, TIER } from "./shared";

const LAB = ["не важно", "фон", "стоит прочитать", "важно"];

export function Quality({ ds }: { ds: string }) {
  const [k, setK] = useState(5);
  const q = useApi<any>(`/rating/${ds}/eval?k=${k}`, [ds, k]);
  if (q.error) return <div className="stack"><h2 style={{ margin: 0 }}>Качество рейтинга</h2><Err e={q.error} /><div className="muted">Эталонная разметка есть у набора «Мок-данные news_rating»; оценки появляются после запуска конвейера.</div></div>;
  const d = q.data;
  if (!d) return <p className="muted">Загрузка…</p>;
  const m = d.metrics;
  return (
    <div className="stack">
      <div className="row between wrap"><h2 style={{ margin: 0 }}>Качество рейтинга на эталонной разметке</h2>
        <label className="small">K для Precision@K <select value={k} onChange={(e) => setK(Number(e.target.value))}>{[3, 5, 7, 10].map((x) => <option key={x}>{x}</option>)}</select></label></div>
      <div className="muted small">{d.note} Критерии: сюжеты с меткой «важно» не должны пропадать, шум (метка 0) не должен попадать в показ, верно определять угрозу/возможность.</div>
      <div className="panel rstats">
        <Stat k={`Precision@${k}`} v={m.mean_precision_at_k.toFixed(2)} hint="доля важных (метка ≥ 2) среди первых K показываемых" /><Stat k="nDCG@10" v={m.mean_ndcg_10.toFixed(2)} />
        <Stat k="Recall «важно» (метка 3)" v={m.recall_label3 ?? "—"} /><Stat k="утечки шума" v={`${m.noise_leaks} из ${m.noise_total}`} hint="сюжеты с меткой 0, попавшие в показ" />
        <Stat k="угроза/возможность верно" v={d.direction_accuracy == null ? "—" : `${Math.round(d.direction_accuracy * 100)}%`} hint={`по ${d.direction_n} размеченным парам`} />
        <Stat k="пар с ИИ-проверкой" v={`${Math.round(m.llm_pairs_share * 100)}%`} />
      </div>
      <Section title="По компаниям">
        <table className="tbl"><thead><tr><th>Компания</th><th>Precision@K</th><th>nDCG@10</th><th>Recall метки 3</th><th>Утечки шума</th><th>Показывается</th><th>Критично</th></tr></thead>
          <tbody>{Object.entries(m.per_company).map(([c, v]: any) => <tr key={c}><td><a href={`#/rating/rank/${c}`}>{c}</a></td><td>{v.precision_at_k}</td><td>{v.ndcg_10}</td><td>{v.recall_label3 ?? "—"}</td><td>{v.noise_leaks} / {v.noise_total}</td><td>{v.n_shown}</td><td>{v.n_critical}</td></tr>)}</tbody></table>
      </Section>
      <Section title="Матрица: эталон (рамка) против оценки S (цвет)">
        <div className="muted small" style={{ marginBottom: 6 }}>Ячейка: цифра — метка эксперта 0–3, заливка — S, значок — итоговый уровень. <b className="warn">Красная рамка</b> — расхождение (важное не показано / шум показан).</div>
        <div style={{ overflowX: "auto" }}>
          <table className="heat"><thead><tr><th>Сюжет</th>{d.companies.map((c: string) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{d.matrix.map((r: any) => (
              <tr key={r.key}><td className="heat-t"><a href={r.story_id ? `#/rating/stories/${r.story_id}` : undefined}>{r.key}</a> {r.title.slice(0, 54)}</td>
                {d.companies.map((c: string) => {
                  const x = r.cells[c];
                  const shown = x.tier === "critical" || x.tier === "shown";
                  const bad = (x.label >= 2 && !shown) || (x.label === 0 && shown);
                  const s = x.S ?? 0;
                  return <td key={c} className={`heat-c lab${x.label} ${bad ? "bad" : ""}`} style={{ background: `color-mix(in srgb, var(--accent) ${Math.round(s * 70)}%, transparent)` }}
                    title={`${LAB[x.label]} · S=${x.S?.toFixed(2)} · ${TIER[x.tier]?.[0]}${x.expected_direction ? ` · ожидалось: ${x.expected_direction}, получено: ${x.direction}` : ""}`}>
                    <b>{x.label}</b>{x.tier === "critical" ? "●" : x.tier === "shown" ? "○" : ""}</td>;
                })}</tr>))}</tbody></table>
        </div>
      </Section>
    </div>
  );
}
