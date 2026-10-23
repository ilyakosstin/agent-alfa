import { createContext, ReactNode, useContext, useState } from "react";
import { Claim, Origin, refHref } from "./api";

export const Tag = ({ children, tone }: { children: ReactNode; tone?: string }) => <span className={`tag ${tone ?? ""}`}>{children}</span>;

export function Tabs({ tabs, value, onChange }: { tabs: [string, string][]; value: string; onChange: (k: string) => void }) {
  return (
    <div className="tabs">
      {tabs.map(([k, l]) => <button key={k} className={k === value ? "on" : ""} onClick={() => onChange(k)}>{l}</button>)}
    </div>
  );
}

export const Json = ({ value }: { value: unknown }) => <pre className="json">{JSON.stringify(value, null, 2)}</pre>;

export function Collapsible({ title, children, open = false }: { title: ReactNode; children: ReactNode; open?: boolean }) {
  const [o, setO] = useState(open);
  return (
    <div className="coll">
      <button className="coll-h" onClick={() => setO(!o)}><span>{o ? "▾" : "▸"}</span> {title}</button>
      {o && <div className="coll-b">{children}</div>}
    </div>
  );
}

export const Err = ({ e }: { e: string | null }) => (e ? <div className="alert">{e}</div> : null);

export function Md({ text }: { text: string }) {
  // минимальный рендер: заголовки #/##, абзацы
  return (
    <div className="md">
      {text.split(/\n{2,}/).map((blk, i) => {
        const m = blk.match(/^(#{1,3})\s+(.*)$/s);
        if (m) { const H = (`h${Math.min(m[1].length + 1, 4)}`) as "h2"; return <H key={i}>{m[2]}</H>; }
        const lines = blk.split("\n");
        const [h, ...rest] = lines;
        if (h.startsWith("#")) return <div key={i}><h3>{h.replace(/^#+\s*/, "")}</h3><p>{rest.join("\n")}</p></div>;
        return <p key={i}>{blk}</p>;
      })}
    </div>
  );
}

const ORIGIN: Record<Origin, [string, string]> = {
  news_fact: ["новость", "news"], alfa_view: ["банк", "bank"], company_data: ["компания", "co"], model_inference: ["AI", "ai"],
};

/** Откуда новости текущего прогона: mock или api (news_parser) — от этого зависит, куда ведёт ссылка article:<id>. */
export const NewsSrc = createContext("mock");

export function Ref({ r }: { r: string }) {
  const href = refHref(r, useContext(NewsSrc));
  return href ? <a className="ref" href={href}>{r}</a> : <span className="ref">{r}</span>;
}

export function ClaimList({ claims }: { claims: Claim[] }) {
  return <ul className="claims">{claims.map((c, i) => <ClaimRow key={i} c={c} />)}</ul>;
}

/** Утверждение в краткой форме; по клику — цитата, рассуждение и ссылки. */
function ClaimRow({ c }: { c: Claim }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`claim ${open ? "open" : ""}`}>
      <button className="claim-h" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="claim-t">{c.text}</span>
        <span className="chev">{open ? "▴" : "▾"}</span>
      </button>
      {open && (
        <div className="claim-more">
          <div className="muted small">Источник: {ORIGIN[c.origin][0]}</div>
          {c.quote && <blockquote>«{c.quote}»</blockquote>}
          {c.reasoning && <div className="reasoning"><b>Как получен вывод:</b> {c.reasoning}</div>}
          {c.origin === "model_inference" && !c.reasoning && <div className="muted small">Вывод модели; пояснение не приложено.</div>}
          <div className="refs">{c.refs.map((r) => <Ref key={r} r={r} />)}</div>
        </div>
      )}
    </li>
  );
}

export const fmtDate = (s?: string | null) => (s ? s.slice(0, 16).replace("T", " ") : "—");
