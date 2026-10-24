import { ReactNode, useEffect, useRef, useState } from "react";
import { api } from "../../api";
import { Tag } from "../../ui";

// --------------------------------------------------------------------------- выбранный набор данных
const DS_KEY = "rating_ds";
export function getDs(): string { return localStorage.getItem(DS_KEY) || "rating_mock"; }
export function setDs(ds: string) { localStorage.setItem(DS_KEY, ds); dispatchEvent(new Event("rating-ds")); }
export function useDs(): [string, (d: string) => void] {
  const [ds, setState] = useState(getDs());
  useEffect(() => {
    const f = () => setState(getDs());
    addEventListener("rating-ds", f);
    return () => removeEventListener("rating-ds", f);
  }, []);
  return [ds, setDs];
}

// --------------------------------------------------------------------------- периодический опрос
export function usePoll<T>(path: string | null, ms = 3000, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    const load = () => api<T>(path).then((d) => alive && (setData(d), setError(null))).catch((e) => alive && setError(String(e.message)));
    load();
    const t = ms > 0 ? setInterval(load, ms) : undefined;
    return () => { alive = false; if (t) clearInterval(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ms, tick, ...deps]);
  return { data, error, reload: () => setTick((x) => x + 1) };
}

// --------------------------------------------------------------------------- лента событий задачи (SSE)
export interface REvent { i: number; ts: string; kind: string; level: string; msg: string; data: any }
export function useJobEvents(jobId: string | null, onDone?: (status: string) => void) {
  const [events, setEvents] = useState<REvent[]>([]);
  const [status, setStatus] = useState<string>("idle");
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    setEvents([]);
    if (!jobId) { setStatus("idle"); return; }
    setStatus("running");
    const es = new EventSource(`/api/rating/jobs/${jobId}/events?after=0`);
    es.onmessage = (m) => {
      const ev: REvent = JSON.parse(m.data);
      setEvents((p) => (p.some((x) => x.i === ev.i) ? p : [...p, ev]));
      if (ev.kind === "status" && ev.data?.status && ev.data.status !== "running") { setStatus(ev.data.status); es.close(); done.current?.(ev.data.status); }
    };
    es.onerror = () => es.close();
    return () => es.close();
  }, [jobId]);
  return { events, status };
}

export async function startJob(ds: string, body: Record<string, unknown>): Promise<string> {
  const r = await api<{ job_id: string }>(`/rating/${ds}/jobs`, { method: "POST", body: JSON.stringify(body) });
  localStorage.setItem(`rating_job_${ds}`, r.job_id);
  dispatchEvent(new Event("rating-job"));
  return r.job_id;
}
export function lastJob(ds: string): string | null { return localStorage.getItem(`rating_job_${ds}`); }

// --------------------------------------------------------------------------- элементы
export const TIER: Record<string, [string, string]> = {
  critical: ["критично", "bad"], shown: ["показывать", "ok"], below_floor: ["ниже порога", ""], below_pre: ["отсеяно до ИИ", ""],
};
export const DIR: Record<string, [string, string]> = {
  threat: ["угроза", "bad"], opportunity: ["возможность", "ok"], mixed: ["смешанно", "warn"], neutral: ["нейтрально", ""],
};
export const CHAN: Record<string, string> = { R_factor: "факторы риска", R_ins: "инсайты", R_tag: "теги" };

export const TierTag = ({ t }: { t: string }) => <span className={`tag tier-${t}`}>{TIER[t]?.[0] ?? t}</span>;
export const DirTag = ({ d }: { d?: string | null }) => (d ? <span className={`tag dir-${d}`}>{DIR[d]?.[0] ?? d}</span> : <span className="muted small">—</span>);

export function Bar({ v, max = 1, tone = "", marks = [], w = 120, label }: { v: number; max?: number; tone?: string; marks?: number[]; w?: number; label?: ReactNode }) {
  const p = Math.max(0, Math.min(1, v / max)) * 100;
  return (
    <span className="rbar" style={{ width: w }}>
      <span className={`rbar-fill ${tone}`} style={{ width: `${p}%` }} />
      {marks.map((m, i) => <span key={i} className="rbar-mark" style={{ left: `${(m / max) * 100}%` }} />)}
      <span className="rbar-l">{label ?? v.toFixed(2)}</span>
    </span>
  );
}

export const Levels = ({ level, max = 4 }: { level: number; max?: number }) => (
  <span className="lvl" title={`уровень ${level} из ${max}`}>{Array.from({ length: max }, (_, i) => <i key={i} className={i < level ? "on" : ""} />)}</span>
);

export function Stat({ k, v, hint }: { k: ReactNode; v: ReactNode; hint?: string }) {
  return <div className="rstat" title={hint}><b>{v}</b><span className="muted small">{k}</span></div>;
}

const KIND_RU: Record<string, string> = { stage: "этап", onboard: "анкета", story: "сюжет", impact: "влияние", rate: "оценка", llm: "LLM", llm_retry: "повтор", warning: "внимание", error: "ошибка", status: "статус" };

export function JobLog({ events, status, compact = false }: { events: REvent[]; status: string; compact?: boolean }) {
  const [showLlm, setShowLlm] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (status === "running") end.current?.scrollIntoView({ block: "nearest" }); }, [events.length, status]);
  const rows = events.filter((e) => showLlm || e.kind !== "llm");
  const llm = events.filter((e) => e.kind === "llm");
  const cost = llm.reduce((s, e) => s + (e.data?.cost_rub ?? 0), 0);
  const tok = llm.reduce((s, e) => s + (e.data?.tokens_in ?? 0) + (e.data?.tokens_out ?? 0), 0);
  return (
    <div className={`panel rlog ${compact ? "compact" : ""}`}>
      <div className="row between wrap gap">
        <h3 style={{ margin: 0 }}>Ход работы {status === "running" && <span className="spin" />}</h3>
        <label className="small muted"><input type="checkbox" checked={showLlm} onChange={(e) => setShowLlm(e.target.checked)} /> вызовы LLM</label>
      </div>
      <div className="rstats">
        <Stat k="событий" v={events.length} /><Stat k="вызовов LLM" v={llm.length} />
        <Stat k="из кэша" v={llm.filter((e) => e.data?.cached).length} /><Stat k="токенов" v={tok.toLocaleString("ru")} /><Stat k="₽ по API" v={cost.toFixed(2)} />
      </div>
      <div className="rlog-body">
        {rows.length === 0 && <div className="muted small">Событий пока нет.</div>}
        {rows.map((e) => (
          <div key={e.i} className={`rev k-${e.kind} l-${e.level}`}>
            <span className="rev-t">{e.ts.slice(11, 19)}</span>
            <span className="rev-k">{KIND_RU[e.kind] ?? e.kind}</span>
            <span className="rev-m">{e.msg}</span>
            {e.kind === "story" && e.data?.candidates?.length > 0 && <div className="rev-d">кандидаты: {e.data.candidates.map((c: any) => `${c.story_id} ${c.cand}`).join(" · ")}</div>}
            {e.kind === "impact" && e.data?.impact && <div className="rev-d">{Object.entries(e.data.impact).map(([f, l]) => `${f}=${l}`).join(" · ")}</div>}
            {e.kind === "onboard" && e.data?.top && <div className="rev-d">{e.data.top.map((t: any) => `${t.factor}=${t.level}`).join(" · ")}</div>}
          </div>
        ))}
        <div ref={end} />
      </div>
    </div>
  );
}

export const Section = ({ title, children, right }: { title: ReactNode; children: ReactNode; right?: ReactNode }) => (
  <div className="panel"><div className="row between wrap gap"><h3>{title}</h3>{right}</div>{children}</div>
);

export const Chips = ({ items, tone }: { items: ReactNode[]; tone?: string }) => <span className="row wrap" style={{ gap: 4 }}>{items.map((x, i) => <Tag key={i} tone={tone}>{x}</Tag>)}</span>;
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);
export const f2 = (x: number | null | undefined) => (x == null ? "—" : x.toFixed(2));
