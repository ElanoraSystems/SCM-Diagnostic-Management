import { useMemo, useState } from "react";

import { download, useLoad } from "../api";
import { Alert, Badge, EmptyState, Skeleton, isStaff } from "../ui";
import { AuthoredRisks } from "./Additions";

const LEVELS = ["Critical", "High", "Medium", "Low"] as const;
const SHORT: Record<string, string> = { Critical: "Critical", High: "High", Medium: "Medium", Low: "Low", "Not assessed": "Not assessed", "N/A": "N/A" };
const cls = (l: string) => "rk-" + l.toLowerCase().replace(/[^a-z]/g, "");

/** The problem, how serious it is, how far it is from where it should be, and what to do: one screen. */
export default function Risk({ eng, goReports }: { eng: any; goReports?: () => void }) {
  const d = useLoad<any>(`engagements/${eng.id}/risk/`);
  const reports = useLoad<any[]>(`engagements/${eng.id}/reports/`);
  const finalRisk = (reports.data ?? []).filter((r) => r.type === "risk" && r.status === "approved").sort((a, b) => b.id - a.id)[0];
  const [level, setLevel] = useState<string>("");
  const [area, setArea] = useState<string>("");
  const [cell, setCell] = useState<string>("");
  const [mode, setMode] = useState<"current" | "target">("current");
  const [mx, setMx] = useState<string>(""); // "likelihood-impact" cell selected on the matrix
  const [dimF, setDimF] = useState<string>("");
  const [critOnly, setCritOnly] = useState(false);
  const [all, setAll] = useState(false);
  const [appetite, setAppetite] = useState<number>(() => Number(localStorage.getItem("rk-appetite") ?? 6));
  const setApp = (v: number) => { setAppetite(v); localStorage.setItem("rk-appetite", String(v)); };
  const pos = (r: any): [number, number] | null => {
    const l = mode === "current" ? r.likelihood : r.target_likelihood;
    return l == null || r.impact == null ? null : [l, r.impact];
  };

  const rows: any[] = d.data?.rows ?? [];
  const shown = useMemo(
    () => rows.filter((r) => (!level || r.level === level) && (!area || r.domain === area) && (!cell || r.code === cell)
        && (!dimF || r.dimension === dimF) && (!critOnly || r.critical) && (!mx || pos(r)?.join("-") === mx))
      .sort((a, b) => (b.risk ?? -1) - (a.risk ?? -1) || a.code.localeCompare(b.code)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, level, area, cell, dimF, critOnly, mx, mode],
  );
  if (d.error) return <section className="card"><Alert>{d.error}</Alert></section>;
  if (!d.data) return <section className="card"><Skeleton lines={6} /></section>;
  const reg = d.data;
  const total = reg.summary.total.counts;
  if (rows.length === 0) return <section className="card"><EmptyState icon="chart" title="No risk to show yet" text="Score some indicators in the Assessment tab and the risk map fills in." /></section>;

  const dims: [string, string][] = Object.entries(reg.dimension_names);
  const areas: [string, any][] = Object.entries(reg.summary.domains);
  const byCell: Record<string, any> = Object.fromEntries(rows.map((r) => [r.code, r]));
  const clear = () => { setLevel(""); setArea(""); setCell(""); setMx(""); setDimF(""); setCritOnly(false); };
  const filtered = !!(level || area || cell || mx || dimF || critOnly);
  // Matrix population: the risks that pass the area / dimension / critical filters, placed by the chosen view.
  const pool = rows.filter((r) => pos(r) && (!area || r.domain === area) && (!dimF || r.dimension === dimF) && (!critOnly || r.critical));
  const at = (l: number, i: number) => pool.filter((r) => pos(r)!.join("-") === `${l}-${i}`);
  const outside = pool.filter((r) => (mode === "current" ? r.risk : r.target_risk) > appetite);
  const unrated = rows.filter((r) => r.level === "Not assessed").length;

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
        <h2>Where to act first</h2>
        <ol className="top5">
          {(reg.top as string[]).slice(0, 5).map((c) => byCell[c]).filter(Boolean).map((r: any) => (
            <li key={r.code}>
              <span className={`rk-pill ${cls(r.level)}`}>{r.level} · {r.risk}</span>
              <div><strong>{r.domain_name}: {r.title}</strong><small className="muted"> {r.gap ? `${r.gap} level${r.gap > 1 ? "s" : ""} short of required` : "meets required level"} · {r.timeframe}</small>
                {r.actions[0] && <div className="muted">Recommended: {r.actions[0].text}</div>}</div>
            </li>
          ))}
        </ol>
        {isStaff() && goReports && <button className="secondary no-print" onClick={goReports}>Generate the risk report</button>}
        {!isStaff() && (finalRisk
          ? <button className="secondary no-print" onClick={() => download(`engagements/${eng.id}/reports/${finalRisk.id}/download/pdf/`, `${eng.reference}-risk.pdf`)}>Download the risk report (PDF)</button>
          : goReports && <button className="secondary no-print" onClick={goReports}>See your reports</button>)}
      </section>

      <section className="card">
        <div className="row spread">
          <h2>Risk matrix</h2>
          <div className="seg" role="group" aria-label="Which position to plot">
            <button className={mode === "current" ? "on" : ""} aria-pressed={mode === "current"} onClick={() => { setMx(""); setMode("current"); }}>Current</button>
            <button className={mode === "target" ? "on" : ""} aria-pressed={mode === "target"} onClick={() => { setMx(""); setMode("target"); }}>Target after actions</button>
          </div>
        </div>
        <p className="muted">{mode === "current" ? "Where each risk stands today." : "Where each risk should land once its corrective action brings the practice up to the required level. A plan, not a result."} Select a square to list its risks below.</p>
        <div className="rk-mx-wrap">
          <div className="rk-mx-grid" role="grid" aria-label="Likelihood by impact risk matrix">
            <span className="rk-axis y">Likelihood</span>
            {[5, 4, 3, 2, 1].map((l) => (
              <div key={l} className="rk-mx-row" role="row">
                <span className="rk-tick" role="rowheader">{l}</span>
                {[1, 2, 3, 4, 5].map((i) => {
                  const here = at(l, i);
                  const lv = reg.matrix[`${l}-${i}`];
                  const out = l * i > appetite;
                  return (
                    <button key={i} role="gridcell" className={`rk-mx ${cls(lv)} ${out ? "out" : ""} ${mx === `${l}-${i}` ? "sel" : ""}`} disabled={here.length === 0}
                      aria-label={`Likelihood ${l}, impact ${i}, ${lv}${out ? ", outside appetite" : ""}: ${here.length} risk${here.length === 1 ? "" : "s"}`}
                      title={here.length ? here.slice(0, 8).map((r) => `${r.domain_name}: ${r.title}`).join("\n") + (here.length > 8 ? `\n+${here.length - 8} more` : "") : `${lv} (${l} × ${i} = ${l * i})`}
                      onClick={() => { setLevel(""); setArea(""); setCell(""); setMx(mx === `${l}-${i}` ? "" : `${l}-${i}`); }}>
                      <b>{here.length || ""}</b><small>{l * i}</small>
                    </button>
                  );
                })}
              </div>
            ))}
            <div className="rk-mx-row"><span className="rk-tick" />{[1, 2, 3, 4, 5].map((i) => <span key={i} className="rk-tick">{i}</span>)}</div>
            <span className="rk-axis x">Impact</span>
          </div>
          <aside className="rk-mx-side">
            {isStaff() && <label className="rk-field">Risk appetite: tolerate up to <b>{appetite}</b>
              <input type="range" min={1} max={20} value={appetite} onChange={(e) => setApp(Number(e.target.value))} aria-label="Risk appetite score" />
              <small className="muted">Squares with a dashed edge score above this. Saved on this device only.</small>
            </label>}
            <p className={outside.length ? "rk-out" : "muted"}><b>{outside.length}</b> of {pool.length} risk{pool.length === 1 ? "" : "s"} outside appetite</p>
            <label className="rk-field">Business area
              <select value={area} onChange={(e) => { setMx(""); setArea(e.target.value); }}><option value="">All areas</option>{areas.map(([c, a]) => <option key={c} value={c}>{a.name}</option>)}</select>
            </label>
            <label className="rk-field">Dimension
              <select value={dimF} onChange={(e) => { setMx(""); setDimF(e.target.value); }}><option value="">All dimensions</option>{dims.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select>
            </label>
            <label className="rk-check"><input type="checkbox" checked={critOnly} onChange={(e) => { setMx(""); setCritOnly(e.target.checked); }} /> Critical indicators only</label>
            {unrated > 0 && <p className="muted">{unrated} indicator{unrated === 1 ? " is" : "s are"} not assessed and not plotted.</p>}
          </aside>
        </div>
      </section>

      <section className="card">
        <h2>Risk heat map by area</h2>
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
            
          </span>
        </div>
        {shown.length === 0 && <p className="muted">Nothing matches that selection.</p>}
        <div className="rk-list">
          {(filtered || all ? shown : shown.slice(0, 10)).map((r) => (
            <details key={r.code} className={`rk-card ${cls(r.level)}`} open={!!filtered}>
              <summary><header>
                <span className={`rk-pill ${cls(r.level)}`}>{r.level}{r.risk != null ? ` · ${r.risk}` : ""}</span>
                <strong>{r.domain_name}: {r.title}</strong>
                <small className="muted">{r.dimension_name} · {r.code}{r.critical ? " · critical indicator" : ""}</small>
              </header></summary>
              {r.level === "N/A" ? <p className="muted">Excluded from this assessment (approved as not applicable).</p> : (
                <div className="rk-body">
                  <div>
                    <h4>The problem</h4>
                    <p>{r.today || "No score yet, so the problem cannot be described."}</p>
                    {r.override && <p className="muted">{r.override}</p>}
                    {r.rationale && <p className="muted">Assessor: {r.rationale}</p>}
                    {r.confidence === "low" && <Badge tone="amber">Grade C evidence: confirm before relying on this rating</Badge>}
                    {r.stale_evidence && <Badge tone="amber">Evidence is over a year old: ask for current records</Badge>}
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
                    <h4>Recommended corrective action <span className="muted">· {r.timeframe}</span></h4>
                    {r.actions.length === 0 && <p className="muted">{r.level === "Low" ? "None needed; keep it under review." : isStaff() ? "No action recorded yet." : "Recommendation to be confirmed with your consultant."}</p>}
                    <ul className="plain">
                      {r.actions.map((a: any, i: number) => (
                        <li key={i}>
                          {a.text}
                          <div className="muted">
                            {a.source === "suggested" ? "Draft suggestion from the knowledge base; not yet approved" : a.source === "intervention" ? `${a.status === "approved" ? "Approved recommendation" : "Draft recommendation, not yet approved"}${a.priority ? ` · ${a.priority}` : ""}` : "Evidence needed"}
                            {a.owner ? ` · suggested owner ${a.owner}` : ""}{a.due ? ` · suggested by ${a.due}` : ""}{a.kpi ? ` · success: ${a.kpi}` : ""}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </details>
          ))}
        </div>
        {!filtered && !all && shown.length > 10 && <button className="secondary no-print" onClick={() => setAll(true)}>Show all {shown.length} indicators</button>}
      </section>
      {isStaff() && <AuthoredRisks eng={eng} />}
    </>
  );
}
