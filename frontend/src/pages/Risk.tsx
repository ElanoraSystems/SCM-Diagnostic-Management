import { useMemo, useState } from "react";

import { useLoad } from "../api";
import { Alert, Badge, EmptyState, Skeleton } from "../ui";

const LEVELS = ["Critical", "High", "Medium", "Low"] as const;
const SHORT: Record<string, string> = { Critical: "Critical", High: "High", Medium: "Medium", Low: "Low", "Not assessed": "Not assessed", "N/A": "N/A" };
const cls = (l: string) => "rk-" + l.toLowerCase().replace(/[^a-z]/g, "");

/** The problem, how serious it is, how far it is from where it should be, and what to do: one screen. */
export default function Risk({ eng, goReports }: { eng: any; goReports?: () => void }) {
  const d = useLoad<any>(`engagements/${eng.id}/risk/`);
  const [level, setLevel] = useState<string>("");
  const [area, setArea] = useState<string>("");
  const [cell, setCell] = useState<string>("");

  const rows: any[] = d.data?.rows ?? [];
  const shown = useMemo(
    () => rows.filter((r) => (!level || r.level === level) && (!area || r.domain === area) && (!cell || r.code === cell))
      .sort((a, b) => (b.risk ?? -1) - (a.risk ?? -1) || a.code.localeCompare(b.code)),
    [rows, level, area, cell],
  );
  if (d.error) return <section className="card"><Alert>{d.error}</Alert></section>;
  if (!d.data) return <section className="card"><Skeleton lines={6} /></section>;
  const reg = d.data;
  const total = reg.summary.total.counts;
  if (rows.length === 0) return <section className="card"><EmptyState icon="chart" title="No risk to show yet" text="Score some indicators in the Assessment tab and the risk map fills in." /></section>;

  const dims: [string, string][] = Object.entries(reg.dimension_names);
  const areas: [string, any][] = Object.entries(reg.summary.domains);
  const byCell: Record<string, any> = Object.fromEntries(rows.map((r) => [r.code, r]));
  const clear = () => { setLevel(""); setArea(""); setCell(""); };
  const filtered = !!(level || area || cell);

  return (
    <>
      <section className="card">
        <h2>Risk assessment</h2>
        <p className="lead-line">{reg.headline}</p>
        <div className="rk-tiles">
          {LEVELS.map((l) => (
            <button key={l} className={`rk-tile ${cls(l)} ${level === l ? "on" : ""}`} aria-pressed={level === l} onClick={() => { setCell(""); setArea(""); setLevel(level === l ? "" : l); }}>
              <strong>{total[l]}</strong><span>{l}</span><small>{reg.timeframe[l]}</small>
            </button>
          ))}
          <button className={`rk-tile rk-notassessed ${level === "Not assessed" ? "on" : ""}`} aria-pressed={level === "Not assessed"} onClick={() => { setCell(""); setArea(""); setLevel(level === "Not assessed" ? "" : "Not assessed"); }}>
            <strong>{total["Not assessed"]}</strong><span>Not assessed</span><small>Risk unknown</small>
          </button>
        </div>
      </section>

      <section className="card">
        <h2>Risk heat map</h2>
        <p className="muted">Each row is a business area; each column is a way of looking at it. The level is written in every cell, so it never depends on colour alone. Select a cell or an area to see the problem, the gap and the fix below. ▲ marks critical indicators.</p>
        <div className="scroll">
          <table className="heat rk-heat">
            <thead>
              <tr><th>Business area</th><th>Overall</th>{dims.map(([c, n]) => <th key={c}>{n}</th>)}</tr>
            </thead>
            <tbody>
              {areas.map(([dc, a]) => (
                <tr key={dc}>
                  <th><button className={`link ${area === dc ? "on" : ""}`} onClick={() => { setLevel(""); setCell(""); setArea(area === dc ? "" : dc); }}>{a.name}</button></th>
                  <td className={`rk ${cls(a.level)}`}><b>{SHORT[a.level]}</b></td>
                  {dims.map(([c]) => {
                    const r = byCell[`${dc}-${c}`];
                    return r ? (
                      <td key={c} className={`rk ${cls(r.level)} ${cell === r.code ? "sel" : ""}`} title={`${r.title}${r.risk != null ? ` · likelihood ${r.likelihood} × impact ${r.impact} = ${r.risk}` : ""}`}>
                        <button onClick={() => { setLevel(""); setArea(""); setCell(cell === r.code ? "" : r.code); }} aria-label={`${a.name}, ${r.title}: ${r.level}`}>
                          {SHORT[r.level]}{r.risk != null && <small> {r.risk}</small>}{r.critical ? " ▲" : ""}
                        </button>
                      </td>
                    ) : <td key={c} className="rk rk-na">–</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details>
          <summary>How the rating works</summary>
          <ul className="plain">{Object.values(reg.method).map((m: any) => <li key={m}>{m}</li>)}</ul>
          <ul className="plain">{[...LEVELS, "Not assessed"].map((l) => <li key={l}><Badge tone={l === "Critical" ? "red" : l === "High" || l === "Medium" ? "amber" : l === "Low" ? "green" : "grey"}>{l}</Badge> {reg.meaning[l]}</li>)}</ul>
        </details>
      </section>

      <section className="card">
        <div className="row spread">
          <h2>Problems, gaps and corrective actions {filtered && <span className="muted">· {shown.length} of {rows.length}</span>}</h2>
          <span className="row">
            {filtered && <button className="secondary" onClick={clear}>Show all</button>}
            {goReports && <button className="secondary" onClick={goReports}>Generate the risk report</button>}
          </span>
        </div>
        {shown.length === 0 && <p className="muted">Nothing matches that selection.</p>}
        <div className="rk-list">
          {shown.map((r) => (
            <article key={r.code} className={`rk-card ${cls(r.level)}`}>
              <header>
                <span className={`rk-pill ${cls(r.level)}`}>{r.level}{r.risk != null ? ` · ${r.risk}` : ""}</span>
                <strong>{r.domain_name}: {r.title}</strong>
                <small className="muted">{r.dimension_name} · {r.code}{r.critical ? " · critical indicator" : ""}</small>
              </header>
              {r.level === "N/A" ? <p className="muted">Excluded from this assessment (approved as not applicable).</p> : (
                <div className="rk-body">
                  <div>
                    <h4>The problem</h4>
                    <p>{r.today || "No score yet, so the problem cannot be described."}</p>
                    {r.override && <p className="muted">{r.override}</p>}
                    {r.rationale && <p className="muted">Assessor: {r.rationale}</p>}
                    {r.confidence === "low" && <Badge tone="amber">Grade C evidence: confirm before relying on this rating</Badge>}
                  </div>
                  <div>
                    <h4>The gap</h4>
                    {r.score == null ? <p>Unknown</p> : (
                      <>
                        <div className="rk-gap" aria-label={`Level ${r.score} of required ${r.required}`}>
                          {[0, 1, 2, 3, 4, 5].map((n) => <i key={n} className={`${n <= r.score ? "have" : ""} ${n === r.required ? "need" : ""}`}>{n}</i>)}
                        </div>
                        <p>{r.gap ? <><b>{r.gap}</b> level{r.gap > 1 ? "s" : ""} short of the required level {r.required}</> : <>Meets the required level {r.required}</>} <span className="muted">({r.required_source === "target" ? "target set for this engagement" : "default minimum"})</span></p>
                        {r.gap > 0 && r.needed && <p className="muted">Needed: {r.needed}</p>}
                      </>
                    )}
                  </div>
                  <div>
                    <h4>Corrective action <span className="muted">· {r.timeframe}</span></h4>
                    {r.actions.length === 0 && <p className="muted">{r.level === "Low" ? "None needed; keep it under review." : "No action recorded yet."}</p>}
                    <ul className="plain">
                      {r.actions.map((a: any, i: number) => (
                        <li key={i}>
                          {a.text}
                          <div className="muted">
                            {a.source === "suggested" ? "Suggested from the knowledge base; needs approval" : a.source === "intervention" ? `${a.status}${a.priority ? ` · ${a.priority}` : ""}` : "Required"}
                            {a.owner ? ` · owner ${a.owner}` : ""}{a.due ? ` · by ${a.due}` : ""}{a.kpi ? ` · success: ${a.kpi}` : ""}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      </section>
    </>
  );
}
