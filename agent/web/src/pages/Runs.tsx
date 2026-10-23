import { useState } from "react";
import { api, CompanyRow, Meta, ROLE_RU, RunMeta, useApi, VIEW_RU } from "../api";
import { Err, fmtDate, Tag } from "../ui";

export function NewRun({ meta, presetCompany }: { meta: Meta; presetCompany?: string }) {
  const companies = useApi<CompanyRow[]>("/companies");
  const [cid, setCid] = useState(presetCompany ?? "");
  const [role, setRole] = useState("");
  const [question, setQuestion] = useState("");
  const [view, setView] = useState(meta.default_view);
  const [stub, setStub] = useState(!meta.llm_configured);
  const [maxTokens, setMaxTokens] = useState(String(meta.settings.max_tokens ?? 0));
  const [modelId, setModelId] = useState("");
  const [maxCalls, setMaxCalls] = useState(String(meta.settings.max_tool_calls));
  const [maxReq, setMaxReq] = useState(String(meta.settings.max_requests));
  const [newsSrc, setNewsSrc] = useState(meta.news.default);
  const [alfa, setAlfa] = useState(meta.settings.alfa_source);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const list = companies.data ?? [];
  const company = list.find((c) => c.id === (cid || list[0]?.id));
  const id = company?.id ?? "";

  async function start(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<{ run_id: string }>("/runs", {
        method: "POST", body: JSON.stringify({ company_id: id, role: role || null, question: question.trim() || null, view, stub,
          max_tokens: Number(maxTokens) || 0, max_tool_calls: Number(maxCalls) || null, max_requests: Number(maxReq) || null, alfa_source: alfa, news_source: newsSrc, model_id: modelId.trim() || null }),
      });
      location.hash = `#/runs/${r.run_id}`;
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }

  return (
    <>
      <div className="page-h"><h1>Запустить агента</h1></div>
      <form className="panel form narrow" onSubmit={start}>
        <label>Компания
          <select value={id} onChange={(e) => { setCid(e.target.value); setRole(""); }}>
            {list.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
          </select>
        </label>
        <label>Роль пользователя
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">Не указана</option>
            {meta.roles.map((r) => <option key={r} value={r}>{ROLE_RU[r]}{company?.users.some((u) => u.role === r) ? " — есть в компании" : ""}</option>)}
          </select>
        </label>
        <div className="muted small">Роль влияет на то, какие события агент считает важными и какие действия предлагает.</div>
        <label>Вопрос (необязательно — без него агент соберёт дайджест за неделю)
          <textarea rows={3} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Например: как изменение ставки скажется на нашем лизинге?" />
        </label>
        <label>Режим профиля компании
          <select value={view} onChange={(e) => setView(e.target.value)}>
            {meta.views.map((v) => <option key={v} value={v}>{VIEW_RU[v]}</option>)}
          </select>
        </label>
        <h3 style={{ marginTop: 8 }}>Что настоящее, а что mock</h3>
        <table className="mocktable"><tbody>
          <tr><td><b>AI-выводы</b><div className="muted small">кто пишет дайджест и ответы</div></td>
            <td><div className="seg">
              <button type="button" className={!stub ? "on" : ""} disabled={!meta.llm_configured} onClick={() => setStub(false)}>LLM</button>
              <button type="button" className={stub ? "on" : ""} onClick={() => setStub(true)}>Заглушка (mock)</button></div></td></tr>
          <tr><td><b>Лента новостей</b><div className="muted small">откуда агент берёт новости</div></td>
            <td><div className="seg">
              <button type="button" className={newsSrc === "mock" ? "on" : ""} onClick={() => setNewsSrc("mock")}>mock</button>
              <button type="button" className={newsSrc === "api" ? "on" : ""} disabled={!meta.news.up} onClick={() => setNewsSrc("api")}
                title={`news_parser: ${meta.news.host}:${meta.news.port}`}>news_parser</button></div>
              <div className="muted small">{meta.news.up ? `сервис доступен: ${meta.news.host}:${meta.news.port}` : `news_parser недоступен по ${meta.news.host}:${meta.news.port} (адрес — news.api в config.yaml)`}</div>
              {newsSrc === "api" && <div className="muted small">«Сейчас» = системное время, окно — news.api.window_days.</div>}</td></tr>
          <tr><td><b>База знаний Альфы</b><div className="muted small">позиция банка по теме</div></td>
            <td><div className="seg">
              {([["mock", "mock"], ["rag", "RAG + LLM"], ["rag_bm25", "RAG (BM25)"], ["real", "сырые .md"], ["both", "mock + сырые"]] as const).map(([k, l]) => (
                <button type="button" key={k} title={k === "rag" ? "../rag: переформулировка запроса и реранкинг через LLM (~13 с, ~0,07 ₽ на запрос)" : k === "rag_bm25" ? "../rag: только BM25, без LLM" : undefined}
                  className={alfa === k ? "on" : ""} disabled={(k.startsWith("rag") && !meta.rag_available) || ((k === "real" || k === "both") && !meta.real_alfa_available)} onClick={() => setAlfa(k)}>{l}</button>))}</div>
              {!meta.rag_available && <div className="muted small">RAG недоступен: нет индекса ../rag/index или не установлен alfa-rag</div>}
              {alfa === "rag" && <div className="muted small">Поиск по базе тоже использует LLM (отдельные вызовы, ~0,07 ₽ за запрос).</div>}
            </td></tr>
          {[["Поиск в интернете", "SearXNG / Google News"], ["Профили компаний", "CSV + LLM-профайлер"], ["Макро-данные", "ЦБ / Росстат"]].map(([n, r]) => (
            <tr key={n}><td><b>{n}</b></td><td><div className="seg"><button type="button" className="on" disabled>mock</button></div>
              <div className="muted small">боевой источник ({r}) ещё не реализован — см. TODO.md</div></td></tr>))}
        </tbody></table>
        {!stub && <label>Модель (id; пусто — из agent/.env)
          <input value={modelId} onChange={(e) => setModelId(e.target.value)} placeholder={meta.settings.model_id} /></label>}
        <label>Лимит токенов одного ответа модели (0 — без явного лимита, по умолчанию провайдера)
          <input type="number" min={0} step={512} value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} disabled={stub} />
        </label>
        <div className="grid2">
          <label>Макс. вызовов инструментов за прогон
            <input type="number" min={1} value={maxCalls} onChange={(e) => setMaxCalls(e.target.value)} /></label>
          <label>Макс. запросов к модели за прогон
            <input type="number" min={1} value={maxReq} onChange={(e) => setMaxReq(e.target.value)} /></label>
        </div>
        <div className="muted small">При достижении лимита прогон останавливается, но всё найденное к этому моменту показывается как промежуточный результат.</div>
        <div className="muted small">Если видите ошибку IncompleteToolCall — ответ не влез в лимит: увеличьте его.</div>
        {!meta.llm_configured && <div className="alert">LLM не настроена в agent/.env — доступна только заглушка.</div>}
        <Err e={err} />
        <div><button className="btn primary" disabled={busy || !id || (!stub && !meta.llm_configured)}>{busy ? "Запуск…" : "Запустить"}</button></div>
      </form>
    </>
  );
}

export function RunsList() {
  const runs = useApi<RunMeta[]>("/runs");
  const companies = useApi<CompanyRow[]>("/companies");
  const name = (id: string) => companies.data?.find((c) => c.id === id)?.name ?? id;
  return (
    <>
      <div className="page-h"><h1>Прогоны</h1><a className="btn primary" href="#/new">+ Новый прогон</a></div>
      <Err e={runs.error} />
      <div className="panel"><table><thead><tr><th>Запуск</th><th>Компания</th><th>Роль</th><th>Вопрос</th><th>Статус</th></tr></thead><tbody>
        {runs.data?.map((r) => (
          <tr key={r.run_id} className="click" onClick={() => (location.hash = `#/runs/${r.run_id}`)}>
            <td className="mono small">{fmtDate(r.created_at) !== "—" ? fmtDate(r.created_at) : r.run_id}</td>
            <td>{name(r.company_id)}</td><td>{r.role ? ROLE_RU[r.role] : "—"}</td><td>{r.question ?? <span className="muted">дайджест</span>}</td>
            <td><Tag tone={r.status === "done" ? "co" : r.status === "error" ? "warn" : ""}>{r.status}</Tag>{r.stub && <Tag>заглушка</Tag>}</td>
          </tr>
        ))}
        {runs.data?.length === 0 && <tr><td colSpan={5} className="muted">Прогонов пока нет</td></tr>}
      </tbody></table></div>
    </>
  );
}
