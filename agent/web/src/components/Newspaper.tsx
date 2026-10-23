import { useEffect, useState } from "react";
import { api, Digest } from "../api";
import { fmtDate } from "../ui";

interface Page { title: string; source: string; date: string; kicker: string; lead: string; body: string[]; importance: number }

async function loadPage(src: string, importance: number, title: string, newsSrc: string): Promise<Page> {
  const [kind, id] = [src.split(":")[0], src.split(":").slice(1).join(":")];
  try {
    const a = await api<any>(`/data/${kind === "web" ? "web" : "news"}/${encodeURIComponent(id)}?src=${newsSrc}`);
    return { title: a.title, source: a.source, date: a.published_at, kicker: a.header?.event_type ?? "новости",
      lead: a.header?.summary ?? "", body: a.paragraphs ?? [], importance };
  } catch {
    return { title, source: src, date: "", kicker: "новости", lead: "", body: [], importance };
  }
}

export function Newspaper({ digest, company, newsSrc }: { digest: Digest; company: string; newsSrc: string }) {
  const [pages, setPages] = useState<Page[] | null>(null);
  const [cur, setCur] = useState(0);
  useEffect(() => {
    Promise.all(digest.items.map((it) => loadPage(it.sources[0], it.importance, it.title, newsSrc))).then(setPages);
  }, [digest]);
  const total = (pages?.length ?? 0) + 1;
  const go = (d: number) => setCur((c) => Math.max(0, Math.min(total - 1, c + d)));
  useEffect(() => {
    const f = (e: KeyboardEvent) => { if (e.key === "ArrowRight") go(1); if (e.key === "ArrowLeft") go(-1); };
    addEventListener("keydown", f);
    return () => removeEventListener("keydown", f);
  });
  if (!pages) return <div className="muted">Верстаем номер…</div>;
  if (pages.length === 0) return <div className="panel">Актуальных новостей для выпуска нет.</div>;
  const date = digest.generated_at ? new Date(digest.generated_at).toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" }) : "";
  return (
    <div className="paper-wrap">
      <div className="paper">
        <div className={`sheet ${cur > 0 ? "flipped" : ""}`} style={{ zIndex: total }}>
          <div className="np front">
            <div className="mast"><span>Вестник бизнеса</span></div>
            <div className="mast-sub"><span>выпуск для: {company}</span><span>{date}</span></div>
            <h3 className="np-sec">В номере</h3>
            <ol className="toc">{pages.map((p, i) => <li key={i}><b>{p.title}</b><i>{p.source}</i><span>{i + 2}</span></li>)}</ol>
            <div className="np-foot">Листайте →</div>
          </div>
        </div>
        {pages.map((p, i) => (
          <div key={i} className={`sheet ${cur > i + 1 ? "flipped" : ""}`} style={{ zIndex: total - i - 1 }}>
            <div className="np">
              <div className="np-top"><span>{p.kicker}</span><span>стр. {i + 2}</span></div>
              <h2 className="np-h">{p.title}</h2>
              <div className="np-by">{p.source}{p.date && ` · ${fmtDate(p.date)}`} · важность для компании {p.importance.toFixed(2)}</div>
              {p.lead && <p className="np-lead">{p.lead}</p>}
              <div className="np-cols">{p.body.map((t, j) => <p key={j}>{t}</p>)}</div>
            </div>
          </div>
        ))}
      </div>
      <div className="np-nav">
        <button className="btn" onClick={() => go(-1)} disabled={cur === 0} aria-label="Назад">←</button>
        <span className="muted small">{cur + 1} / {total}</span>
        <button className="btn primary" onClick={() => go(1)} disabled={cur >= total - 1} aria-label="Вперёд">→</button>
      </div>
    </div>
  );
}
