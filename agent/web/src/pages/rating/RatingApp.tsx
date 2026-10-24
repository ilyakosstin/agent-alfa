import { Meta, useApi } from "../../api";
import { Overview } from "./Overview";
import { JobsList, JobView } from "./Jobs";
import { LlmJournal } from "./LlmJournal";
import { Quality } from "./Quality";
import { Ranking } from "./Ranking";
import { OnboardForm, ProfileDetail, ProfilesList } from "./Profiles";
import { Resources } from "./Resources";
import { StoriesList, StoryDetail } from "./Stories";
import { useDs } from "./shared";

const TABS: [string, string][] = [["overview", "Обзор и конвейер"], ["profiles", "Компании"], ["stories", "Сюжеты"], ["rank", "Рейтинг"], ["quality", "Качество"],
  ["resources", "Справочники"], ["llm", "LLM"], ["jobs", "Задачи"]];

export function RatingApp({ parts }: { parts: string[]; meta: Meta }) {
  const [ds, setDs] = useDs();
  const info = useApi<any>("/rating/datasets", [ds]);
  const tab = parts[1] ?? "overview";
  const a = parts[2];
  const cur = info.data?.datasets.find((d: any) => d.id === ds);
  return (
    <div className="stack">
      <div className="page-h" style={{ marginBottom: 0 }}>
        <div><h1>Рейтинг сюжетов под бизнес</h1>
          <div className="muted small">Теги (фасеты + деревья + SPECIAL) · векторы факторов риска (сила влияния × зависимость, без знака) · инсайты · ИИ-проверка пары. Модуль <code>news_rating</code>.</div></div>
        <label className="small">Набор данных{" "}
          <select value={ds} onChange={(e) => setDs(e.target.value)}>{info.data?.datasets.map((d: any) => <option key={d.id} value={d.id}>{d.title}</option>) ?? <option>{ds}</option>}</select>
          {cur?.busy_job && <span className="spin" style={{ marginLeft: 8 }} />}</label>
      </div>
      <div className="tabs" style={{ margin: "0 0 4px" }}>
        {TABS.map(([k, l]) => <button key={k} className={k === tab ? "on" : ""} onClick={() => (location.hash = `#/rating/${k}`)}>{l}</button>)}
      </div>
      {tab === "overview" && <Overview ds={ds} setDs={setDs} />}
      {tab === "profiles" && (a === "new" ? <OnboardForm ds={ds} /> : a ? <ProfileDetail ds={ds} id={a} /> : <ProfilesList ds={ds} />)}
      {tab === "stories" && (a ? <StoryDetail ds={ds} id={a} /> : <StoriesList ds={ds} />)}
      {tab === "rank" && <Ranking ds={ds} cid={a} />}
      {tab === "quality" && <Quality ds={ds} />}
      {tab === "resources" && <Resources tab={a ?? "factors"} />}
      {tab === "llm" && <LlmJournal ds={ds} />}
      {tab === "jobs" && (a ? <JobView id={a} /> : <JobsList />)}
    </div>
  );
}
