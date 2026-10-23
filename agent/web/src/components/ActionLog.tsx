import { useEffect, useRef, useState } from "react";
import { AgentEvent } from "../api";
import { Ref } from "../ui";

type Lbl = [string, (a: any) => string];
const q = (a: any) => (a?.query ? ` «${String(a.query).slice(0, 70)}»` : "");
const TOOLS: Record<string, Lbl> = {
  get_company_profile: ["🏢 Изучает профиль компании", () => ""],
  get_company_slice: ["🏢 Смотрит данные компании", () => ""],
  get_company_raw: ["🏢 Смотрит банковские данные", () => ""],
  get_counterparty_exposure: ["🔗 Анализирует контрагентов", () => ""],
  get_shown_history: ["🕘 Проверяет, что уже показывали", () => ""],
  list_news: ["📰 Просматривает ленту новостей", () => ""],
  prefilter_news: ["📰 Отбирает новости под компанию", () => ""],
  search_news: ["🔎 Ищет в ленте", q],
  get_article: ["📄 Читает статью", (a) => (a?.ref ? ` ${a.ref}` : "")],
  get_event_cluster: ["🧩 Сравнивает источники одного события", () => ""],
  search_web: ["🌐 Ищет в интернете", q],
  fetch_article: ["🌐 Открывает страницу из интернета", () => ""],
  search_alfa_kb: ["🏦 Ищет позицию банка", q],
  get_alfa_doc: ["🏦 Читает документ банка", () => ""],
  get_macro_snapshot: ["📈 Смотрит макро-показатели", () => ""],
  get_sector_sensitivity: ["📈 Оценивает чувствительность отрасли", () => ""],
  verify_quote: ["✅ Проверяет цитату", () => ""],
  compare_numbers: ["🔢 Сверяет числа", () => ""],
  score_news: ["⚖️ Оценивает важность новостей", () => ""],
};

export function humanize(e: AgentEvent): string {
  if (e.kind === "tool") { const [l, f] = TOOLS[e.data.tool] ?? ["⚙️ " + e.data.tool, () => ""]; return l + f(e.data.args); }
  if (e.kind === "step") return "🤔 Модель думает над следующим шагом";
  if (e.kind === "thinking") return "💭 Рассуждает";
  if (e.kind === "model_text") return "✍️ Пишет ответ";
  if (e.kind === "retry") return "🔁 Проверка не прошла — исправляет ответ";
  if (e.kind === "question") return "❓ Получил вопрос";
  return e.msg;
}

const clip = (s: string, n: number) => (s.length > n ? s.slice(0, n) + "…" : s);

export function ActionLog({ events, running, verbose, onVerbose }: {
  events: AgentEvent[]; running: boolean; verbose: boolean; onVerbose: (v: boolean) => void;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (running) end.current?.scrollIntoView({ block: "nearest" }); }, [events.length, running]);
  // группируем события по шагам модели
  const rows = events.filter((e) => e.kind !== "status" && e.kind !== "log");
  return (
    <aside className="log panel">
      <div className="row between">
        <h3>Ход работы {running && <span className="spin" />}</h3>
        <label className="check small"><input type="checkbox" checked={verbose} onChange={(e) => onVerbose(e.target.checked)} /> подробный вывод</label>
      </div>
      <div className="log-body">
        {rows.length === 0 && <div className="muted small">Ожидание событий…</div>}
        {rows.map((e) => <Row key={e.i} e={e} verbose={verbose} />)}
        <div ref={end} />
      </div>
    </aside>
  );
}

function Row({ e, verbose }: { e: AgentEvent; verbose: boolean }) {
  const time = e.ts.slice(11, 19);
  if (e.kind === "step") return <div className="step"><span>Шаг {e.data.step}</span><i /></div>;
  if (e.kind === "thinking" || e.kind === "model_text") {
    const t: string = e.data.text;
    return (
      <div className={`ev think ${e.kind}`}>
        <div className="ev-h">{humanize(e)}</div>
        <div className={verbose ? "txt full" : "txt"}>{verbose ? t : clip(t, 160)}</div>
      </div>
    );
  }
  if (e.kind === "tool") {
    const r = e.data;
    const err = r.error;
    return (
      <div className={`ev tool ${err ? "bad" : ""}`}>
        <div className="ev-h">{humanize(e)}</div>
        <div className="muted small">
          {err ? <b className="err">не удалось: {err}</b> : r.result_ids.length ? `получено: ${r.result_ids.length}` : "готово"}
          {verbose && <> · {r.duration_ms} мс · {r.result_size} симв.</>}
        </div>
        {r.snippets?.length > 0 && (
          <ul className="snips">{r.snippets.slice(0, verbose ? 4 : 2).map((s: string, i: number) => <li key={i}>{verbose ? s : clip(s, 90)}</li>)}</ul>
        )}
        {verbose && <>
          <div className="small mono">{JSON.stringify(r.args)}</div>
          {r.result_ids.length > 0 && <div className="refs">{r.result_ids.slice(0, 60).map((x: string) => <Ref key={x} r={x} />)}</div>}
          {r.preview && <Preview text={r.preview} />}
        </>}
      </div>
    );
  }
  if (e.kind === "rag") return (
    <div className="ev tool"><div className="ev-h">🏦 Поиск по базе аналитики Альфы</div>
      <div className="muted small">{e.data.candidates} кандидатов{e.data.llm_calls ? ` · LLM: ${e.data.llm_calls} вызова, ${e.data.cost_rub} ₽` : ""}</div>
      {e.data.rewrites?.length > 0 && <ul className="snips">{e.data.rewrites.slice(0, verbose ? 5 : 2).map((x: string, i: number) => <li key={i}>{verbose ? x : clip(x, 80)}</li>)}</ul>}</div>
  );
  if (e.kind === "retry") return (
    <div className="ev retry"><div className="ev-h">{humanize(e)}</div>
      <div className="muted small">замечаний: {e.data.errors.length}</div>
      {verbose && <ul>{e.data.errors.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>}</div>
  );
  if (e.kind === "question") return <div className="ev q"><div className="ev-h">{humanize(e)}</div><div className="txt">{verbose ? e.msg : clip(e.msg, 100)}</div></div>;
  if (e.kind === "answer") return <div className="ev a"><div className="ev-h">✔ Ответ готов</div></div>;
  if (e.kind === "error" || e.level === "error") return <div className="ev bad"><div className="ev-h">⚠ Ошибка</div><div className="txt full">{e.msg}</div></div>;
  if (e.level === "warning") return <div className="ev retry"><div className="ev-h">{verbose ? e.msg : "⚠ Предупреждение"}</div></div>;
  return verbose ? <div className="ev"><span className="t">{time}</span>{e.msg}</div> : null;
}

function Preview({ text }: { text: string }) {
  const [o, setO] = useState(false);
  return (
    <div>
      <button className="btn ghost" onClick={() => setO(!o)}>{o ? "скрыть данные" : "показать данные, с которыми работает"}</button>
      {o && <pre className="json" style={{ maxHeight: 280, marginTop: 6 }}>{text}</pre>}
    </div>
  );
}

/** Крупная карточка «Сейчас» над результатом, пока агент работает. */
export function NowPanel({ events }: { events: AgentEvent[] }) {
  const rows = events.filter((e) => e.kind !== "status" && e.kind !== "log");
  const last = rows[rows.length - 1];
  const steps = rows.filter((e) => e.kind === "step").length;
  const tools = rows.filter((e) => e.kind === "tool");
  const refs = new Set(tools.flatMap((e) => e.data.result_ids as string[])).size;
  const lastThought = [...rows].reverse().find((e) => e.kind === "thinking" || e.kind === "model_text");
  const lastTool = [...tools].reverse()[0];
  return (
    <div className="panel now">
      <div className="row gap"><span className="spin big" /><h2 style={{ margin: 0 }}>{last ? humanize(last) : "Запуск агента…"}</h2></div>
      <div className="stats">
        <div><b>{steps}</b><span>шагов модели</span></div><div><b>{tools.length}</b><span>обращений к данным</span></div>
        <div><b>{refs}</b><span>источников получено</span></div>
      </div>
      {lastThought && <blockquote className="thought">{clip(lastThought.data.text, 420)}</blockquote>}
      {lastTool?.data.snippets?.length > 0 && (
        <div><div className="muted small">Сейчас в работе:</div>
          <ul className="snips">{lastTool.data.snippets.slice(0, 3).map((s: string, i: number) => <li key={i}>{clip(s, 160)}</li>)}</ul></div>
      )}
    </div>
  );
}
