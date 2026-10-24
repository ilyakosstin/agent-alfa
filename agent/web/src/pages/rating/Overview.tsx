import { useEffect, useState } from "react";
import { api, useApi } from "../../api";
import { Err } from "../../ui";
import { JobLog, lastJob, Section, startJob, Stat, usePoll, useJobEvents } from "./shared";

interface DsInfo {
  id: string; title: string; description: string; mode: "builder" | "parser"; has_expectations: boolean; up: boolean; busy_job: string | null;
  counts: { articles: number | null; stories: number | null; analyzed: number | null; profiles: number; results: Record<string, number> };
}
interface DsList { datasets: DsInfo[]; llm_configured: boolean; llm_mode: string }

export function Overview({ ds, setDs }: { ds: string; setDs: (d: string) => void }) {
  const list = usePoll<DsList>("/rating/datasets", 3000);
  const res = useApi<any>("/rating/resources");
  const [llm, setLlm] = useState("auto");
  const [force, setForce] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [job, setJob] = useState<string | null>(lastJob(ds));
  useEffect(() => { setJob(lastJob(ds)); }, [ds]);
  useEffect(() => { const f = () => setJob(lastJob(ds)); addEventListener("rating-job", f); return () => removeEventListener("rating-job", f); }, [ds]);
  const { events, status } = useJobEvents(job, () => list.reload());
  const d = list.data?.datasets.find((x) => x.id === ds);
  const busy = !!d?.busy_job || status === "running";

  async function run(kind: string, extra: Record<string, unknown> = {}) {
    setErr(null);
    try { setJob(await startJob(ds, { kind, force, llm: llm === "auto" ? null : llm, ...extra })); } catch (e: any) { setErr(e.message); }
  }
  const c = d?.counts;
  const nRated = c ? Object.values(c.results).reduce((a, b) => a + b, 0) : 0;
  const steps: [string, string, string, boolean, string, () => void][] = d ? [
    ["1", "Анкеты → профили", `${c!.profiles} профилей`, c!.profiles > 0, "Профиль: теги (фасеты+деревья), SPECIAL и вектор зависимости от факторов риска (правила → приор → ИИ)", () => run("onboard")],
    ...(d.mode === "builder" ? [
      ["2", "Статьи → сюжеты", `${c!.stories ?? 0} сюжетов из ${c!.articles ?? "?"} статей`, (c!.stories ?? 0) > 0, "Склейка статей об одном событии: близость + LLM-судья в серой зоне; карточка сюжета (факты с цитатами)", () => run("ingest")] as [string, string, string, boolean, string, () => void],
      ["3", "Анализ влияния", `${c!.analyzed ?? 0} из ${c!.stories ?? 0}`, (c!.analyzed ?? 0) > 0 && c!.analyzed === c!.stories, "Вектор сюжета по факторам риска (сила влияния, без знака), теги-адресат, инсайты", () => run("analyze")] as [string, string, string, boolean, string, () => void],
    ] : [["2–3", "Сюжеты строит news_parser", d.up ? `${c!.stories ?? 0} сюжетов по API` : "news_parser недоступен", !!d.up && (c!.stories ?? 0) > 0, "Склейка, карточка и анализ влияния выполнены в парсере (стадия stories)", () => undefined] as [string, string, string, boolean, string, () => void]]),
    ["4", "Оценка «сюжет × компания»", `${nRated} оценок`, nRated > 0, "R_tag, R_factor, R_ins → S_pre; если выше порога — ИИ-проверка пары → S", () => run("rate")],
  ] : [];

  return (
    <div className="stack">
      <div className="rcards">
        {list.data?.datasets.map((x) => (
          <button key={x.id} className={`rcard ${x.id === ds ? "on" : ""}`} onClick={() => setDs(x.id)}>
            <div className="row between"><b>{x.title}</b>{x.busy_job && <span className="spin" />}</div>
            <div className="muted small">{x.description}</div>
            <div className="row wrap gap small">
              <span>{x.counts.stories ?? "—"} сюжетов</span><span>{x.counts.profiles} профилей</span>
              <span>{Object.values(x.counts.results).reduce((a, b) => a + b, 0)} оценок</span>
              {x.mode === "parser" && <span className={x.up ? "ok" : "warn"}>{x.up ? "парсер доступен" : "парсер недоступен"}</span>}
            </div>
          </button>
        ))}
      </div>
      <Err e={err || list.error} />
      {d && <Section title={`Конвейер: ${d.title}`} right={
        <div className="row gap wrap">
          <label className="small">LLM{" "}
            <select value={llm} onChange={(e) => setLlm(e.target.value)}>
              <option value="auto">авто ({list.data?.llm_configured ? "настоящая модель" : "записанные ответы"})</option>
              <option value="live" disabled={!list.data?.llm_configured}>настоящая модель</option>
              <option value="replay">записанные ответы (без токенов)</option>
              <option value="off">без LLM</option>
            </select></label>
          <label className="small"><input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} /> пересчитать заново</label>
        </div>}>
        <div className="rsteps">
          {steps.map(([n, t, st, done, hint, fn]) => (
            <div key={n} className={`rstep ${done ? "done" : ""}`}>
              <div className="rstep-n">{n}</div>
              <div className="col" style={{ gap: 2, flex: 1 }}><b>{t}</b><span className="small">{st}</span><span className="muted small">{hint}</span></div>
              {n !== "2–3" && <button className="btn ghost" disabled={busy} onClick={fn}>Запустить</button>}
            </div>
          ))}
        </div>
        <div className="row gap wrap" style={{ marginTop: 12 }}>
          <button className="btn primary" disabled={busy} onClick={() => run("pipeline")}>{busy ? "Выполняется…" : "Запустить весь конвейер"}</button>
          <button className="btn" disabled={busy} onClick={() => { if (confirm("Удалить сюжеты, профили и оценки этого набора?")) run("reset", { scope: "all" }); }}>Очистить набор</button>
          <a className="btn" href="#/rating/profiles/new">Новая компания (анкета) →</a>
        </div>
        {d.mode === "builder" && <div className="muted small" style={{ marginTop: 6 }}>Склейка статей и анализ влияния используют LLM; в режиме «записанные ответы» повторяется прогон мок-данных без расхода токенов.</div>}
      </Section>}
      {job && <JobLog events={events} status={status} />}
      {res.data && <Section title="Как считается релевантность сюжета">
        <pre className="json">{`S = 1 − (1 − w_f·R_factor) · (1 − w_i·R_ins) · (1 − w_t·R_tag)
w_f = ${res.data.scoring.channels.w_factor}  w_i = ${res.data.scoring.channels.w_insight}  w_t = ${res.data.scoring.channels.w_tag}

R_factor: m_k = √(сила влияния сюжета_k × зависимость компании_k), без знака; свёртка по факторам — затухающий noisy-OR (β = ${res.data.scoring.factor_channel.beta})
R_tag:    теги-адресат сюжета (клаузы «ИЛИ из И») против тегов компании: сходство по дереву (Ву–Палмер) × редкость; SPECIAL — эмбеддинги
R_ins:    инсайты сюжета, отобранные по тегам и оценённые ИИ по шкале 0–3 (затухающий noisy-OR)

S_pre < ${res.data.scoring.thresholds.t_pre} → пара отсеивается без LLM;  иначе ИИ-проверка пары (применимость факторов, инсайтов, угроза/возможность) → S
S ≥ ${res.data.scoring.thresholds.t_crit} — критично;  S ≥ ${res.data.scoring.thresholds.t_floor} — показывать`}</pre>
      </Section>}
    </div>
  );
}
