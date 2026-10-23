import { ReactNode, useState } from "react";
import { ChatEntry } from "../api";
import { ClaimList, Err } from "../ui";

export interface AskApi {
  running: boolean;
  pending: { question: string; fragment?: string } | null;
  thread: (key: string) => ChatEntry[];
  ask: (question: string, fragment: string, context: string) => Promise<void>;
}

/** Раздел карточки новости (заголовок + содержимое); необязательно свёрнут. */
export function Fragment({ title, children, collapsible = false }: { title: string; children: ReactNode; collapsible?: boolean }) {
  const [shown, setShown] = useState(!collapsible);
  return (
    <section className="frag">
      <div className="frag-h">
        {collapsible
          ? <button className="frag-toggle" onClick={() => setShown(!shown)}>{shown ? "▾" : "▸"} {title}</button>
          : <h4>{title}</h4>}
      </div>
      {shown && children}
    </section>
  );
}

/** Одна кнопка «Уточнить» внизу карточки новости: вопрос уходит агенту вместе с текстом всей карточки, ответ — под ней. */
export function AskBox({ fragKey, context, api }: { fragKey: string; context: () => string; api: AskApi }) {
  const [asking, setAsking] = useState(false);
  const [q, setQ] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const thread = api.thread(fragKey);
  const pend = api.pending?.fragment === fragKey ? api.pending : null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!q.trim()) return;
    setErr(null);
    try { await api.ask(q.trim(), fragKey, context()); setQ(""); } catch (e: any) { setErr(e.message); }
  }

  return (
    <div className="askbox">
      {(thread.length > 0 || pend) && (
        <div className="frag-thread">
          {thread.map((m, i) => (
            <div key={i} className="msg">
              <div className="bubble me">{m.question}</div>
              <div className="bubble ai"><p>{m.answer.text}</p><ClaimList claims={m.answer.claims} /></div>
            </div>
          ))}
          {pend && <div className="msg"><div className="bubble me">{pend.question}</div><div className="bubble ai muted">Агент думает… <span className="spin" /></div></div>}
        </div>
      )}
      {asking
        ? <form className="row gap" onSubmit={submit}>
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} disabled={api.running} placeholder="Ваш вопрос по этой новости…" />
            <button className="btn primary" disabled={api.running || !q.trim()}>Спросить</button>
            <button type="button" className="btn ghost" onClick={() => setAsking(false)}>×</button>
          </form>
        : <button className="btn ghost" onClick={() => setAsking(true)}>💬 Уточнить у агента</button>}
      <Err e={err} />
    </div>
  );
}
