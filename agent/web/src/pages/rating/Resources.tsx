import { useState } from "react";
import { useApi } from "../../api";
import { Collapsible, Err, Json, Tabs, Tag } from "../../ui";
import { Bar, Section } from "./shared";

const FACET_RU: Record<string, string> = { INDUSTRY: "Отрасль", REGION: "Регион", COUNTRY: "Страна", COMMODITY: "Товар", PROPERTY: "Свойства бизнеса" };

export function Resources({ tab }: { tab: string }) {
  const q = useApi<any>("/rating/resources");
  const t = tab || "factors";
  const r = q.data;
  if (q.error) return <Err e={q.error} />;
  if (!r) return <p className="muted">Загрузка…</p>;
  return (
    <div className="stack">
      <div className="row between wrap"><h2 style={{ margin: 0 }}>Справочники (JSON)</h2>
        <span className={r.validation.length ? "warn" : "ok"}>{r.validation.length ? `ошибок валидации: ${r.validation.length}` : "справочники валидны"}</span></div>
      <div className="muted small">Вся «семантика» лежит в файлах <code>{r.root}</code>; код её не содержит. Текущие списки — временные (placeholder): их заменят командой словарей без правок кода.</div>
      {r.validation.length > 0 && <div className="alert">{r.validation.map((e: string) => <div key={e}>{e}</div>)}</div>}
      <Tabs tabs={[["factors", `Факторы риска (${r.factors.factors.length}/${r.factors.max_factors})`], ["tags", `Теги (${r.tags.tags.length}/${r.tags.max_tags})`], ["scales", "Шкалы оценок ИИ"],
        ["questionnaire", "Анкета"], ["scoring", "Параметры"], ["priors", "Приоры и подсказки"]]} value={t} onChange={(k) => (location.hash = `#/rating/resources/${k}`)} />
      {t === "factors" && <Factors r={r} />}
      {t === "tags" && <TagsView r={r} />}
      {t === "scales" && <Scales r={r} />}
      {t === "questionnaire" && <Quest r={r} />}
      {t === "scoring" && <Section title="scoring.json — веса, пороги, режимы"><Json value={r.scoring} /></Section>}
      {t === "priors" && <><Section title="Отраслевые приоры зависимости от факторов (industry_priors.json)"><Json value={r.priors} /></Section>
        <Section title="Подсказки факторов по типу события (event_type_hints.json)"><Json value={r.hints} /></Section></>}
    </div>
  );
}

function Factors({ r }: { r: any }) {
  const cats = r.factors.categories;
  return <div className="stack">{cats.map((c: any) => {
    const fs = r.factors.factors.filter((f: any) => f.category === c.id);
    return <Section key={c.id} title={<>{c.name} <span className="muted small">({c.steeple}) · {fs.length}</span></>}>
      <table className="tbl"><tbody>{fs.map((f: any) => <tr key={f.id}><td style={{ width: "30%" }}><b>{f.name}</b><div className="mono muted">{f.id}</div></td>
        <td>{f.kind === "category_residual" && <Tag tone="ai">остаток категории</Tag>} <span className="small">{f.description}</span>{f.examples?.length > 0 && <div className="muted small">Примеры: {f.examples.join("; ")}</div>}</td></tr>)}</tbody></table></Section>;
  })}</div>;
}

function TagsView({ r }: { r: any }) {
  const [facet, setFacet] = useState("PROPERTY");
  const ts = r.tags.tags.filter((t: any) => t.facet === facet);
  const f = r.tags.facets.find((x: any) => x.id === facet);
  const counts: Record<string, number> = {};
  r.tags.tags.forEach((t: any) => (counts[t.facet] = (counts[t.facet] || 0) + 1));
  return <Section title="Фасеты + деревья + SPECIAL (вариант C)">
    <div className="row wrap" style={{ gap: 6, marginBottom: 8 }}>{r.tags.facets.map((x: any) => <button key={x.id} className={`chip ${facet === x.id ? "on" : ""}`} onClick={() => setFacet(x.id)}>{FACET_RU[x.id]} {counts[x.id] ?? 0}/{x.budget}</button>)}</div>
    <div className="muted small">{f.source}{f.roles ? ` · роли: ${f.roles.join(", ")}` : ""}. Сходство тегов одного фасета — по дереву (Ву–Палмер); SPECIAL(text) — свободный текст ≤ {r.tags.special.max_per_company} на компанию, сравнивается эмбеддингами.</div>
    <div className="tree">{ts.map((t: any) => <div key={t.id} style={{ paddingLeft: (t.depth - 1) * 18 }}><span className="mono muted">{t.id.split(".").slice(1).join(".")}</span> {t.name}{t.aliases.length > 0 && <span className="muted small"> · {t.aliases.join(", ")}</span>}</div>)}</div>
  </Section>;
}

function Scales({ r }: { r: any }) {
  return <div className="stack">
    <div className="muted small">ИИ выбирает только <b>уровень</b> из таблицы; число берёт код из этого файла. Таблицы целиком подставляются в промпты.</div>
    {Object.entries(r.scales.scales).map(([id, s]: any) => (
      <Section key={id} title={<><span className="mono">{id}</span> <span className="muted small">{s.type}</span></>}>
        <div className="small" style={{ marginBottom: 6 }}>{s.description}{s.usage ? ` ${s.usage}` : ""}</div>
        <table className="tbl"><thead><tr><th>{s.type === "nominal" ? "code" : "level"}</th><th>значение</th><th>метка</th><th>когда выбирать</th><th>пример</th></tr></thead>
          <tbody>{s.levels.map((l: any, i: number) => <tr key={i}><td className="mono">{l.level ?? l.code}</td><td>{l.value ?? "—"}</td><td>{l.label}</td><td className="small">{l.criteria}</td><td className="small muted">{l.example}</td></tr>)}</tbody></table>
      </Section>))}
  </div>;
}

function Quest({ r }: { r: any }) {
  return <div className="stack">{r.questionnaire.questions.map((q: any) => (
    <Collapsible key={q.id} title={<><span className="mono">{q.id}</span> {q.text} <Tag>{q.type}</Tag>{q.required && <Tag tone="warn">обязательный</Tag>}{q.tier === "extra" && <Tag>уточняющий</Tag>}</>}>
      <Json value={q} /></Collapsible>))}</div>;
}
