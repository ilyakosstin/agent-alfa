import { useEffect, useState } from "react";
import { AgentEvent, api, Claim, Digest, Partial, refHref, Insight, Meta, ROLE_RU, RunDetail, useApi, useRunEvents } from "../api";
import { ActionLog, NowPanel } from "../components/ActionLog";
import { AskApi, AskBox, Fragment } from "../components/Fragment";
import { Newspaper } from "../components/Newspaper";
import { ClaimList, Collapsible, Err, fmtDate, NewsSrc, Ref, Tabs, Tag } from "../ui";

export function RunView({ runId, meta }: { runId: string; meta: Meta }) {
  const detail = useApi<RunDetail>(`/runs/${runId}`);
  const [session, setSession] = useState(0);
  const [from, setFrom] = useState(0);
  const [status, setStatus] = useState<string>("running");
  const [pending, setPending] = useState<{ question: string; fragment?: string } | null>(null);
  const [view, setView] = useState("digest");
  const [verbose, setVerbose] = useState(() => localStorage.getItem("verbose") === "1");
  const setVerboseP = (v: boolean) => { setVerbose(v); try { localStorage.setItem("verbose", v ? "1" : "0"); } catch { /* ignore */ } };
  const events = useRunEvents(runId, session, from, (s) => { setStatus(s); setPending(null); detail.reload(); });
  const d = detail.data;
  const newsSrc = d?.run.settings?.news_source ?? "mock";
  useEffect(() => { if (d && !d.busy) setStatus(d.status); }, [d]);
  const running = status === "running";
  const lastErr = [...events].reverse().find((e) => e.kind === "error");
  const lastQ = [...events].reverse().find((e) => e.kind === "question");
  const chatError = lastErr && lastQ && lastErr.i > lastQ.i ? lastErr.msg : null;
  const company = useApi<any>(d ? `/companies/${d.run.company_id}` : null);

  if (detail.error && !d) return <Err e={detail.error} />;
  if (!d) return <p className="muted">Загрузка…</p>;

  const defaultStub = d.run.stub ?? !meta.llm_configured;
  async function ask(q: string, stub: boolean, maxTokens?: number, fragment?: string, context?: string) {
    const r = await api<{ events_from: number }>(`/runs/${runId}/ask`, {
      method: "POST", body: JSON.stringify({ question: q, stub, max_tokens: maxTokens, fragment, context }) });
    setPending({ question: q, fragment }); setStatus("running"); setFrom(r.events_from); setSession((s) => s + 1);
  }
  const askApi: AskApi = {
    running, pending, thread: (k) => d.chat.filter((m) => m.fragment === k),
    ask: (q, fragment, context) => ask(q, defaultStub, undefined, fragment, context),
  };

  return (
    <NewsSrc.Provider value={newsSrc}>
      <div className="page-h">
        <div>
          <a className="muted small" href="#/runs">← Прогоны</a>
          <h1>{company.data?.name ?? d.run.company_id}</h1>
          <div className="row gap wrap">
            <Tag>{d.run.role ? ROLE_RU[d.run.role] : "роль не указана"}</Tag><Tag>{d.run.view}</Tag>
            <Tag tone={d.run.stub ? "warn" : "ai"}>AI: {d.run.stub ? "заглушка" : d.run.settings?.model_id || "LLM"}</Tag>
            {d.run.settings?.alfa_source && d.run.settings.alfa_source !== "mock" && <Tag tone="bank">Альфа: {d.run.settings.alfa_source}</Tag>}
            {!d.run.stub && d.run.settings?.max_tokens != null && <Tag>max_tokens {d.run.settings.max_tokens || "—"}</Tag>}
            {d.run.settings?.max_tool_calls && <Tag>вызовов ≤ {d.run.settings.max_tool_calls}</Tag>}<Tag tone={status === "done" ? "co" : status === "error" ? "warn" : "ai"}>{running ? "работает…" : status}</Tag>
            <span className="muted small">{runId}</span>
          </div>
          {d.run.question && <p className="question">Вопрос: {d.run.question}</p>}
        </div>
        <div className="col gap">
          {d.files.filter((f) => ["digest.json", "digest.md", "agent.log", "trace.jsonl"].includes(f)).length > 0 && (
            <div className="row gap wrap">
              {["digest.md", "digest.json", "trace.jsonl", "agent.log"].filter((f) => d.files.includes(f)).map((f) => (
                <a key={f} className="btn ghost" href={`/api/runs/${runId}/file/${f}`}>⬇ {f}</a>
              ))}
            </div>
          )}
        </div>
      </div>
      <div className="run-grid">
        <div className="stack">
          {running && <NowPanel events={events} />}
          {!d.digest && !running && (d.partial ? <PartialResult p={d.partial} events={events} companyId={d.run.company_id} />
            : status === "error" && <div className="alert">Прогон завершился ошибкой до первого результата — см. ленту действий.</div>)}
          {d.digest && !running && chatError && <div className="alert">Не удалось ответить на вопрос: {chatError}</div>}
          {d.digest && <Tabs value={view} onChange={setView} tabs={[["digest", "Дайджест"], ["paper", "Газета"]]} />}
          {d.digest && view === "digest" && <DigestView digest={d.digest} api={askApi} />}
          {d.digest && view === "paper" && <Newspaper newsSrc={newsSrc} digest={d.digest} company={company.data?.name ?? d.run.company_id} />}
          {d.digest && <Usage usage={d.usage} files={d.files} runId={runId} />}
          {d.digest && <Chat chat={d.chat.filter((m) => !m.fragment)} pending={pending && !pending.fragment ? pending.question : null} running={running} defaultStub={defaultStub}
            llm={meta.llm_configured} onAsk={ask} />}
        </div>
        <ActionLog events={events} running={running} verbose={verbose} onVerbose={setVerboseP} />
      </div>
    </NewsSrc.Provider>
  );
}

function PartialResult({ p, events, companyId }: { p: Partial; events: AgentEvent[]; companyId: string }) {
  const thoughts = events.filter((e) => e.kind === "thinking" || e.kind === "model_text").slice(-2);
  return (
    <>
      <div className="alert"><b>Прогон остановлен ошибкой — ниже то, что агент успел сделать.</b>
        <div style={{ whiteSpace: "pre-wrap", marginTop: 4 }}>{p.error}</div>
        <div className="small" style={{ marginTop: 6 }}>Вызовов инструментов: {p.usage.tool_calls} · отказов самопроверки: {p.usage.output_retries}.{" "}
          <a href={`#/new/${companyId}`}>Запустить снова с другими настройками →</a></div></div>
      {p.draft && p.draft.items.length > 0 && <>
        <div className="panel"><h3>Черновик ответа модели — не прошёл проверку</h3>
          <p className="muted small">Цитаты и ссылки в нём не подтверждены, важность не рассчитана. Читайте как набросок.</p>
          {p.draft_errors.length > 0 && <Collapsible title={`замечания проверки (${p.draft_errors.length})`}><ul>{p.draft_errors.map((x, i) => <li key={i}>{x}</li>)}</ul></Collapsible>}
        </div>
        <DigestView digest={p.draft} api={null} draft />
      </>}
      {!p.draft && p.raw_output && <div className="panel"><h3>Сырой ответ модели</h3>
        <p className="muted small">Модель вернула ответ, который не удалось разобрать.</p>
        <Collapsible title="показать"><pre className="json">{p.raw_output}</pre></Collapsible></div>}
      {thoughts.length > 0 && <div className="panel"><h3>Последние рассуждения модели</h3>
        {thoughts.map((e) => <blockquote key={e.i} className="thought">{e.data.text}</blockquote>)}</div>}
      <div className="panel"><h3>Что агент нашёл и прочитал</h3>
        {p.sources.length === 0 ? <p className="muted">Источники получить не успел.</p> : (
          <table><tbody>{p.sources.map((s) => (
            <tr key={s.ref}><td><a href={refHref(s.ref) ?? "#"}><b>{s.title}</b></a><div className="muted small">{s.source} · {fmtDate(s.published_at)}</div></td>
              <td>{s.read ? <Tag tone="co">прочитано</Tag> : <Tag>в подборке</Tag>}</td></tr>))}</tbody></table>)}
      </div>
    </>
  );
}

const claimsText = (cs: Claim[]) => cs.map((c) => `- ${c.text}${c.quote ? ` («${c.quote}»)` : ""}`).join("\n");

function DigestView({ digest, api, draft = false }: { digest: Digest; api: AskApi | null; draft?: boolean }) {
  return (
    <>
      <div className="panel">
        <h2>{draft ? "Черновик дайджеста" : "Дайджест"}</h2>
        <div className="muted small">Сформирован {fmtDate(digest.generated_at)} · новостей: {digest.items.length}</div>
        {digest.items.length === 0 && <p>Важных событий нет.</p>}
      </div>
      {digest.items.map((it, i) => <InsightCard key={i} idx={i} it={it} api={api} />)}
      {digest.considered_but_skipped.length > 0 && (
        <div className="panel"><h3>Рассмотрено, но отброшено</h3><ul>
          {digest.considered_but_skipped.map((s, i) => <li key={i}><Ref r={s.source} /> — {s.reason}</li>)}</ul></div>
      )}
      {digest.data_gaps.length > 0 && <div className="panel"><h3>Не хватило данных</h3><ul>{digest.data_gaps.map((g, i) => <li key={i}>{g}</li>)}</ul></div>}
      <div className="muted small">{digest.disclaimer}</div>
    </>
  );
}

function InsightCard({ idx, it, api }: { idx: number; it: Insight; api: AskApi | null }) {
  const [bd, setBd] = useState(false);
  const ctx = () => [`Новость: «${it.title}»`,
    `Что произошло:\n${claimsText(it.what_happened)}`, `Последствия:\n${claimsText(it.consequences)}`,
    `Позиция банка:\n${claimsText(it.bank_view) || "нет"}`, `Действия:\n${it.actions.map((a) => `- ${a}`).join("\n")}`,
    `Почему важно компании:\n${claimsText(it.why_it_matters)}`].join("\n\n");
  return (
    <article className="panel insight">
      <div className="insight-h">
        <h3>{it.title}</h3>
        {it.importance > 0 && <button className="imp" onClick={() => setBd(!bd)} title="Показать разбивку">важность {it.importance.toFixed(2)}</button>}
      </div>
      {bd && <div className="breakdown">{Object.entries(it.importance_breakdown).map(([k, v]) => <div key={k}><span>{k}</span><b>{v.toFixed(2)}</b></div>)}</div>}
      <Fragment title="Что произошло"><ClaimList claims={it.what_happened} /></Fragment>
      <Fragment title="Возможные последствия"><ClaimList claims={it.consequences} /></Fragment>
      <Fragment title="Как это оценивает банк">
        {it.bank_view.length ? <ClaimList claims={it.bank_view} /> : <p className="muted">Позиции банка по теме нет.</p>}
      </Fragment>
      <Fragment title="Какие действия возможны"><ul>{it.actions.map((a, i) => <li key={i}>{a}</li>)}</ul></Fragment>
      <Fragment title="Почему это важно для нас" collapsible><ClaimList claims={it.why_it_matters} /></Fragment>
      {api && <AskBox fragKey={String(idx)} api={api} context={ctx} />}
    </article>
  );
}

function Usage({ usage, runId }: { usage: Record<string, number> | null; files: string[]; runId: string }) {
  if (!usage) return null;
  return (
    <div className="panel usage">
      <div><span>запросов к модели</span><b>{usage.requests}</b></div><div><span>вызовов инструментов</span><b>{usage.tool_calls}</b></div>
      <div><span>токены вх/исх</span><b>{usage.input_tokens} / {usage.output_tokens}</b></div>
      <div><span>≈ стоимость</span><b>{usage.cost_rub_estimate} ₽</b></div><div><span>повторов самопроверки</span><b>{usage.output_retries}</b></div>
      <div className="muted small" style={{ gridColumn: "1/-1" }}>Сохранено: agent/runs/{runId}/</div>
    </div>
  );
}

function Chat({ chat, pending, running, defaultStub, llm, onAsk }: {
  chat: RunDetail["chat"]; pending: string | null; running: boolean; defaultStub: boolean; llm: boolean;
  onAsk: (q: string, stub: boolean, maxTokens?: number) => Promise<void>;
}) {
  const [q, setQ] = useState("");
  const [stub, setStub] = useState(defaultStub);
  const [mt, setMt] = useState("");
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!q.trim()) return;
    setErr(null);
    try { await onAsk(q.trim(), stub, mt ? Number(mt) : undefined); setQ(""); } catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="panel">
      <h3>Уточняющие вопросы</h3>
      {chat.map((m, i) => (
        <div key={i} className="msg">
          <div className="bubble me">{m.question}</div>
          <div className="bubble ai"><p>{m.answer.text}</p><ClaimList claims={m.answer.claims} /></div>
        </div>
      ))}
      {pending && <div className="msg"><div className="bubble me">{pending}</div><div className="bubble ai muted">Агент думает… <span className="spin" /></div></div>}
      <form onSubmit={submit} className="stack">
        <textarea rows={2} value={q} onChange={(e) => setQ(e.target.value)} disabled={running} placeholder="Например: а что, если ставку повысят до 16%?"
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(e); }} />
        <div className="row gap between">
          <div className="row gap">
            <label className="check"><input type="checkbox" checked={stub} onChange={(e) => setStub(e.target.checked)} disabled={!llm} /> Заглушка вместо LLM</label>
            <input type="number" min={0} step={512} value={mt} onChange={(e) => setMt(e.target.value)} placeholder="лимит токенов" style={{ width: 130 }} title="Лимит токенов ответа (пусто — как в прогоне)" />
          </div>
          <button className="btn primary" disabled={running || !q.trim()}>Спросить</button>
        </div>
        <Err e={err} />
      </form>
    </div>
  );
}
