import { Err } from "../../ui";
import { Bar, Section, Stat, usePoll } from "./shared";

export function LlmJournal({ ds }: { ds: string }) {
  const q = usePoll<any>(`/rating/${ds}/llm`, 4000, [ds]);
  const d = q.data;
  if (q.error) return <Err e={q.error} />;
  if (!d) return <p className="muted">Загрузка…</p>;
  return (
    <div className="stack">
      <h2 style={{ margin: 0 }}>Журнал вызовов LLM</h2>
      <div className="panel rstats">
        <Stat k="вызовов" v={d.total.calls} /><Stat k="из кэша" v={d.total.cached} /><Stat k="токенов" v={d.total.tokens.toLocaleString("ru")} /><Stat k="₽ по API (всего)" v={d.total.cost_rub} />
        <div className="col" style={{ gap: 4, minWidth: 220 }}><span className="small">Дневной бюджет модуля: {d.budget.spent_today_rub.toFixed(2)} из {d.budget.daily_rub} ₽</span>
          <Bar v={d.budget.spent_today_rub} max={d.budget.daily_rub} w={220} tone={d.budget.spent_today_rub > d.budget.daily_rub * 0.8 ? "bad" : "ok"} /></div>
      </div>
      <Section title="По задачам">
        <table className="tbl"><thead><tr><th>Задача</th><th>Модель (роль)</th><th>Вызовов</th><th>Из кэша</th><th>Токенов вх. / исх.</th><th>₽</th><th>Среднее время</th></tr></thead>
          <tbody>{d.by_task.map((t: any) => <tr key={t.task}><td className="mono">{t.task}</td><td>{t.role}</td><td>{t.calls}</td><td>{t.cached}</td><td>{t.tokens_in.toLocaleString("ru")} / {t.tokens_out.toLocaleString("ru")}</td><td>{t.cost_rub}</td><td>{t.calls - t.cached > 0 ? `${(t.latency_ms / (t.calls - t.cached) / 1000).toFixed(1)} с` : "—"}</td></tr>)}</tbody></table>
      </Section>
      <Section title="Последние вызовы"><table className="tbl small"><thead><tr><th>Время</th><th>Задача</th><th>Метка</th><th>Модель</th><th>Токены</th><th>₽</th><th>мс</th><th /></tr></thead>
        <tbody>{d.recent.map((r: any, i: number) => <tr key={i}><td>{new Date(r.ts * 1000).toLocaleTimeString("ru")}</td><td className="mono">{r.task}</td><td className="mono muted">{r.tag}</td><td>{r.model}</td><td>{r.tokens_in}/{r.tokens_out}</td><td>{r.cost_rub.toFixed(3)}</td><td>{r.latency_ms}</td><td>{r.cached ? "кэш" : ""}</td></tr>)}</tbody></table></Section>
    </div>
  );
}
