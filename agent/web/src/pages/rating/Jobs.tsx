import { useApi } from "../../api";
import { Err, Json, Tag } from "../../ui";
import { JobLog, Section, useJobEvents, usePoll } from "./shared";

const KIND_RU: Record<string, string> = { onboard: "анкеты → профили", ingest: "статьи → сюжеты", analyze: "анализ влияния", rate: "оценка", pipeline: "весь конвейер", reset: "очистка" };

export function JobsList() {
  const q = usePoll<any[]>("/rating/jobs", 3000);
  return (
    <div className="stack">
      <h2 style={{ margin: 0 }}>Задачи</h2>
      <Err e={q.error} />
      <div className="panel"><table className="tbl">
        <thead><tr><th>Задача</th><th>Набор</th><th>Статус</th><th>Запущена</th><th>Завершена</th><th>Итог</th></tr></thead>
        <tbody>{q.data?.map((j) => (
          <tr key={j.job_id}><td><a href={`#/rating/jobs/${j.job_id}`}><b>{KIND_RU[j.kind] ?? j.kind}</b></a><div className="mono muted">{j.job_id}</div></td><td>{j.dataset}</td>
            <td><Tag tone={j.status === "done" ? "co" : j.status === "error" ? "warn" : "news"}>{j.status}</Tag></td><td className="small">{j.created.replace("T", " ")}</td><td className="small">{j.finished?.replace("T", " ") ?? "…"}</td>
            <td className="small">{j.summary?.error ?? (j.summary?.llm ? `LLM: ${j.summary.llm.calls_uncached} вызовов, ${j.summary.llm.cost_rub} ₽` : "")}</td></tr>))}
          {q.data?.length === 0 && <tr><td colSpan={6} className="muted">Задач ещё не было — запустите конвейер на странице «Обзор».</td></tr>}</tbody></table></div>
    </div>
  );
}

export function JobView({ id }: { id: string }) {
  const meta = usePoll<any>(`/rating/jobs/${id}`, 2000, [id]);
  const { events, status } = useJobEvents(id, () => meta.reload());
  return (
    <div className="stack">
      <a href="#/rating/jobs">← Задачи</a>
      <h2 style={{ margin: 0 }}>{KIND_RU[meta.data?.kind] ?? meta.data?.kind} <span className="muted small">{meta.data?.dataset}</span></h2>
      <JobLog events={events} status={status} />
      {meta.data?.summary && Object.keys(meta.data.summary).length > 0 && <Section title="Итог"><Json value={meta.data.summary} /></Section>}
    </div>
  );
}
