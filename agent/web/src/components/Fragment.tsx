import { ReactNode, useState } from "react";
import { ChatEntry } from "../api";
import { ClaimList, Err } from "../ui";

export interface AskApi {
  running: boolean;
  pending: { question: string; fragment?: string } | null;
  thread: (key: string) => ChatEntry[];
  ask: (question: string, fragment: string, context: string) => Promise<void>;
}

/** Блок дайджеста с кнопкой «Уточнить»: вопрос уходит агенту вместе с текстом фрагмента, ответ — прямо под ним. */
export function Fragment({ title, fragKey, context, api, children, collapsible = false }: {
  title: string; fragKey: string; context: () => string; api: AskApi; children: ReactNode; collapsible?: boolean;
}) {
  const [shown, setShown] = useState(!collapsible);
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
    <section className="frag">
      <div className="frag-h">
        {collapsible
          ? <button className="frag-toggle" onClick={() => setShown(!shown)}>{shown ? "▾" : "▸"} {title}</button>
          : <h4>{title}</h4>}
        {shown && <button className="ask-btn" onClick={() => setAsking(!asking)} title="Уточнить у агента">💬 Уточнить</button>}
      </div>
      {shown && children}
      {shown && (thread.length > 0 || pend || asking) && (
        <div className="frag-thread">
          {thread.map((m, i) => (
            <div key={i} className="msg">
              <div className="bubble me">{m.question}</div>
              <div className="bubble ai"><p>{m.answer.text}</p><ClaimList claims={m.answer.claims} /></div>
            </div>
          ))}
          {pend && <div className="msg"><div className="bubble me">{pend.question}</div><div className="bubble ai muted">Агент думает… <span className="spin" /></div></div>}
          {asking && (
            <form className="row gap" onSubmit={submit}>
              <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} disabled={api.running} placeholder="Ваш вопрос по этому фрагменту…" />
              <button className="btn primary" disabled={api.running || !q.trim()}>Спросить</button>
            </form>
          )}
          <Err e={err} />
        </div>
      )}
    </section>
  );
}
