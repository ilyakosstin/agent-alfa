import { useEffect, useState } from "react";

export type Origin = "news_fact" | "alfa_view" | "company_data" | "model_inference";
export interface Claim { text: string; origin: Origin; refs: string[]; quote?: string | null; reasoning?: string | null }
export interface Insight {
  sources: string[]; title: string; what_happened: Claim[]; why_it_matters: Claim[]; consequences: Claim[];
  actions: string[]; bank_view: Claim[]; no_bank_view: boolean; basis: string[];
  llm_relevance: number; llm_impact: number; llm_confidence: number; importance: number;
  importance_breakdown: Record<string, number>;
}
export interface Digest {
  company_id: string; user_role?: string | null; question?: string | null; generated_at?: string | null;
  items: Insight[]; considered_but_skipped: { source: string; reason: string }[]; data_gaps: string[]; disclaimer: string;
}
export interface ChatAnswer { text: string; claims: Claim[] }
export interface ChatEntry { ts: string; question: string; answer: ChatAnswer; fragment?: string }
export interface UserT { user_id: string; name: string; role: string }
export interface CompanyRow {
  id: string; name: string; okved: string; size: string; revenue_mln_rub: number; client_type: string;
  products: string[]; drivers: string[]; users: UserT[];
}
export interface Meta {
  roles: string[]; views: string[]; default_view: string; llm_configured: boolean; now: string;
  settings: { max_tokens: number | null; max_tool_calls: number; max_requests: number; alfa_source: string; model_id: string }; news: { default: string; host: string; port: number; up: boolean }; real_alfa_available: boolean; rag_available: boolean;
  taxonomy: { macro_factors: { code: string; description: string }[]; okved_sections: { code: string; description: string }[] };
}
export interface RunMeta {
  run_id: string; company_id: string; role?: string | null; question?: string | null; view?: string; stub?: boolean | null;
  created_at?: string; status?: string; settings?: { news_source?: string | null; max_tokens?: number | null; max_tool_calls?: number | null; max_requests?: number | null; alfa_source?: string | null; model_id?: string | null };
}
export interface RunDetail {
  run: RunMeta; status: string; digest: Digest | null; partial: Partial | null; usage: Record<string, number> | null;
  chat: ChatEntry[]; busy: boolean; files: string[]; events_total: number;
}
export interface Partial {
  error: string; draft: Digest | null; draft_errors: string[]; raw_output: string | null;
  sources: { ref: string; title: string; source: string; published_at: string; read: boolean }[];
  usage: { tool_calls: number; output_retries: number };
}
export interface AgentEvent {
  i: number; ts: string; kind: string; level: string; msg: string; data?: any;
}

export const ROLE_RU: Record<string, string> = {
  owner: "Владелец", ceo: "Генеральный директор", cfo: "Финансовый директор", treasurer: "Казначей",
  accountant: "Главный бухгалтер", other: "Другая",
};
export const VIEW_RU: Record<string, string> = {
  facts: "Факты (рекомендуется)", narrative: "Описание текстом", tags: "Только теги", raw: "Сырые данные",
};

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api" + path, {
    ...init, headers: init?.body ? { "content-type": "application/json" } : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail
      : Array.isArray(j.detail) ? j.detail.map((d: any) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("; ") : JSON.stringify(j.detail); } catch { /* ignore */ }
    throw new Error(msg);
  }
  return r.json();
}

export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    setLoading(true);
    api<T>(path).then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError(String(e.message)))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, tick, ...deps]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

/** Подписка на SSE-ленту прогона. Возвращает накопленные события; при смене `session` подписывается заново с `from`. */
export function useRunEvents(runId: string, session: number, from: number, onStatus: (s: string) => void) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  useEffect(() => {
    setEvents((prev) => (from === 0 ? [] : prev));
    const es = new EventSource(`/api/runs/${runId}/events?after=${from}`);
    es.onmessage = (m) => {
      const ev: AgentEvent = JSON.parse(m.data);
      setEvents((p) => (p.some((x) => x.i === ev.i) ? p : [...p, ev]));
      if (ev.kind === "status") { onStatus(ev.data?.status); es.close(); }
    };
    es.onerror = () => es.close();
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, session]);
  return events;
}

export function refHref(ref: string, src = "mock"): string | null {
  const base = ref.split("#")[0];
  if (base.startsWith("article:")) return `#/data/news/${base.slice(8)}${src === "api" ? "?src=api" : ""}`;
  if (base.startsWith("web:")) return `#/data/web/${base.slice(4)}`;
  if (base.startsWith("alfa:")) return `#/data/alfa/${base.slice(5)}`;
  if (base.startsWith("company:")) return `#/companies/${base.split(":")[1]}`;
  return null;
}
