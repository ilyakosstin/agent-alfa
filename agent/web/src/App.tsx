import { useEffect, useState } from "react";
import { Meta, useApi } from "./api";
import { Companies, CompanyDetail } from "./pages/Companies";
import { DataBrowser } from "./pages/DataBrowser";
import { NewRun, RunsList } from "./pages/Runs";
import { RunView } from "./pages/RunView";
import { Client } from "./pages/Client";
import { RatingApp } from "./pages/rating/RatingApp";

function useHash() {
  const [h, setH] = useState(location.hash || "#/companies");
  useEffect(() => {
    const f = () => setH(location.hash || "#/companies");
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  const [path, query = ""] = h.replace(/^#\/?/, "").split("?");
  return { parts: path.split("/").filter(Boolean).map(decodeURIComponent), src: new URLSearchParams(query).get("src") ?? "mock" };
}

const NAV: [string, string, string][] = [
  ["companies", "Компании", "#/companies"], ["data", "Мок-данные", "#/data/news"],
  ["rating", "Рейтинг сюжетов", "#/rating/overview"], ["new", "Запустить агента", "#/new"], ["runs", "Прогоны", "#/runs"], ["client", "Экран клиента →", "#/client"],
];

export default function App() {
  const { parts, src } = useHash();
  const meta = useApi<Meta>("/meta");
  const [section, a, b] = [parts[0] ?? "companies", parts[1], parts[2]];
  const m = meta.data;
  if (section === "client") return m ? <Client parts={parts} meta={m} /> : <p className="muted">Загрузка…</p>;
  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="dot" />Агент новостей</div>
        <nav>
          {NAV.map(([k, label, href]) => (
            <a key={k} href={href} className={section === k || (k === "new" && section === "new") ? "on" : ""}>{label}</a>
          ))}
        </nav>
        <div className="side-foot">
          {m && <>
            <div>«Сейчас»: {m.now.slice(0, 16).replace("T", " ")}</div>
            <div className={m.llm_configured ? "ok" : "warn"}>{m.llm_configured ? "LLM настроена" : "LLM не настроена — только заглушка"}</div>
          </>}
          {meta.error && <div className="warn">API недоступен: {meta.error}</div>}
        </div>
      </aside>
      <main className="main">
        {!m ? <p className="muted">Загрузка…</p> : <>
          {section === "companies" && (a ? <CompanyDetail id={a} /> : <Companies meta={m} />)}
          {section === "data" && <DataBrowser tab={a ?? "news"} id={b} src={src} />}
          {section === "new" && <NewRun meta={m} presetCompany={a} />}
          {section === "runs" && (a ? <RunView runId={a} meta={m} /> : <RunsList />)}
          {section === "rating" && <RatingApp parts={parts} meta={m} />}
        </>}
      </main>
    </div>
  );
}
