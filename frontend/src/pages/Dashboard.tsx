import type { ReactNode } from "react";
import { round1, useLoad } from "../api";
import { Icon } from "../icons";
import { Alert, Badge, EmptyState, Skeleton, Table, isStaff, useCountUp, Term } from "../ui";
import { Movement, Robustness, TradingCard } from "./Additions";

const BAND_COLOUR: Record<string, string> = { Critical: "#b3261e", Vulnerable: "#c9701a", Developing: "#a98419", Established: "#2f8a5b", Advanced: "#1f7a52", Transformational: "#15694a" };
const bandOf = (s: number) => (s >= 90 ? "Transformational" : s >= 80 ? "Advanced" : s >= 60 ? "Established" : s >= 40 ? "Developing" : s >= 20 ? "Vulnerable" : "Critical");
const bandFill = (b: string) => ({ Critical: "red", Vulnerable: "amber", Developing: "yellow" } as Record<string, string>)[b] ?? "green";
const DIMS = ["SA", "G", "C", "E", "I", "V"];
const num = (v: any) => (v === null || v === undefined || v === "" ? null : Number(v));

function Kpi({ label, value, decimals = 1, suffix = "" }: { label: ReactNode; value: number | null; decimals?: number; suffix?: string }) {
  const n = useCountUp(value, decimals);
  return <div><small>{label}</small><strong>{n}{value === null ? "" : suffix}</strong></div>;
}

export default function Dashboard({ eng }: { eng: any }) {
  const d = useLoad<any>(`engagements/${eng.id}/dashboard/`);
  if (d.error) return <section className="card"><Alert>{d.error}</Alert></section>;
  if (!d.data) return <section className="card"><Skeleton lines={5} /></section>;
  const c = d.data.calc;

  if (!d.data.heatmap) {
    return (
      <section className="card">
        <h2>Funding view</h2>
        <p className="big">{c.headline_display ?? "Classification suppressed"}</p>
        <p><Term k="FRI">FRI</Term> {round1(c.fri)} · {c.fri_status}</p>
        <Table head={["Gate", "Status"]} rows={(d.data.gates ?? []).map((g: any) => [`${g.code} ${g.name}`, <Badge tone={g.status === "pass" ? "green" : g.status === "fail" ? "red" : "amber"}>{g.status}</Badge>])} />
      </section>
    );
  }
  if (c.status !== "ok" && c.tier !== 1) {
    return <><section className="card"><EmptyState icon="chart" title="Nothing to show yet" text="Score some indicators in the Assessment tab and the dashboard fills in." /></section>{eng.edition !== "programme" && <TradingCard eng={eng} tile={d.data.trading} onSaved={d.reload} />}</>;
  }

  const domains: [string, any][] = Object.entries(c.domains ?? {});
  const headline = c.headline ?? c.arithmetic_class;
  const colour = BAND_COLOUR[headline] ?? "#305890";
  const cells = Object.entries(d.data.heatmap);
  const dn = (code: string) => d.data.domain_names?.[code] ?? code;
  const dimName = (code: string) => d.data.dimension_names?.[code] ?? code;
  return (
    <>
      <section className="card">
        {c.tier === 1 ? (
          <div className="verdict" style={{ ["--c" as any]: "#a98419" }}>
            <Icon name="info" size={26} />
            <div><p className="big">Indicative screen score: {round1(c.indicative_score)}</p><span className="muted">A Rapid Screen never produces an EHI or a classification.</span></div>
          </div>
        ) : (
          <>
            <div className="verdict" style={{ ["--c" as any]: c.suppressed ? "#5b687c" : colour }}>
              <Icon name={c.capped || (c.open_critical_gaps ?? []).length ? "alert" : "shield"} size={28} />
              <div>
                <p className="big">{c.headline_display ?? "Headline classification suppressed"}</p>
                {c.suppressed && <span className="muted">Coverage is below 80% or a critical indicator is unassessed, so no classification is shown. Domain results are shown with their coverage.</span>}
              </div>
            </div>
            <div className="kpis">
              <Kpi label={<Term k="EHI">Enterprise Health Index</Term>} value={num(c.ehi)} />
              <Kpi label={<Term k="Coverage">Coverage</Term>} value={c.coverage ? Number(c.coverage) * 100 : null} suffix="%" />
              {eng.purpose !== "risk" && <Kpi label={<Term k="FRI">Funding Readiness</Term>} value={num(c.fri)} />}
              {eng.purpose !== "risk" && <div><small>Readiness</small><strong style={{ fontSize: "1.05rem" }}>{c.fri_status}</strong></div>}
              {eng.purpose !== "risk" && <div><small>Rating</small><strong style={{ fontSize: "1.05rem", textTransform: "capitalize" }}>{(c.rating_status ?? "suppressed").replace("_", " ")}</strong></div>}
              <Kpi label="Total maturity gap" value={num(c.total_gap)} decimals={0} />
            </div>
            {(c.open_critical_gaps ?? []).length > 0 && <Alert>Open critical gaps: {c.open_critical_gaps.join(", ")}. See Risk and actions for what each one means and the fix. These cap the classification and need containment first.</Alert>}
          </>
        )}
      </section>

      {eng.edition !== "programme" && <TradingCard eng={eng} tile={d.data.trading} onSaved={d.reload} />}

      <div className="grid2">
        <section className="card">
          <h2>Domain scores</h2>
          {domains.map(([code, v]) => {
            const s = num(v.score);
            return (
              <div key={code} className="bar">
                <span className="barlabel" title={code}>{dn(code)}</span>
                <div className="track" role="img" aria-label={`${dn(code)} ${s === null ? "not assessed" : round1(v.score)}`}><div className={`fill ${s === null ? "" : bandFill(bandOf(s))}`} style={{ width: `${s ?? 0}%` }} /></div>
                <span>{s === null ? "Not assessed" : <><strong>{round1(v.score)}</strong> <span className="muted">· coverage {round1(Number(v.coverage) * 100)}%</span></>}</span>
              </div>
            );
          })}
        </section>
        <section className="card">
          <h2>Maturity gaps vs targets</h2>
          {Object.entries(c.gap_by_domain ?? {}).length === 0 && <p className="muted">No targets set, or no gaps.</p>}
          {Object.entries(c.gap_by_domain ?? {}).map(([k, v]: any) => (
            <div key={k} className="bar"><span className="barlabel" title={k}>{dn(k)}</span><div className="track"><div className="fill blue" style={{ width: `${Math.min(100, v * 8)}%` }} /></div><strong>{v}</strong></div>
          ))}
          <h4>Intervention priorities</h4>
          <div className="row">
            {Object.entries(d.data.priorities ?? {}).map(([k, v]: any) => <Badge key={k} tone={k === "P1" && v ? "red" : "grey"}>{k}: {v}</Badge>)}
          </div>
        </section>
      </div>

      {d.data.programme_score && (
        <section className="card">
          <h2>Programme index</h2>
          {d.data.programme_score.available ? (
            <>
              <p><strong>{d.data.programme_score.index}</strong> out of 100 · <Badge tone={d.data.programme_score.capped ? "amber" : "grey"}>{d.data.programme_score.class}</Badge></p>
              <p className="muted">{d.data.programme_score.mix.maturity}% maturity index ({d.data.programme_score.maturity}) + {d.data.programme_score.mix.sites}% site index ({d.data.programme_score.site_index}: authorised {d.data.programme_score.site_parts.authorised}, trading {d.data.programme_score.site_parts.trading}, no barriers {d.data.programme_score.site_parts.barrier_free}). The maturity index is not altered.</p>
              {d.data.programme_score.notes.map((n: string) => <p key={n} className="muted">{n}</p>)}
            </>
          ) : <p className="muted">Not yet available. {d.data.programme_score.reason}</p>}
        </section>
      )}

      <section className="card">
        <h2>Heatmap</h2>
        <p className="muted">Maturity 0–5 by domain and dimension. ▲ marks critical indicators; values are printed, never colour alone.</p>
        <div className="scroll">
          <table className="heat">
            <thead><tr><th />{DIMS.map((x) => <th key={x} title={x}>{dimName(x)}</th>)}</tr></thead>
            <tbody>
              {cells.map(([dom, row]: any, r) => (
                <tr key={dom}>
                  <th title={dom}>{dn(dom)}</th>
                  {DIMS.map((dim, i) => {
                    const x = row[dim];
                    return <td key={dim} style={{ ["--i" as any]: r * 6 + i }} className={x?.score == null ? "h-null" : `h-${x.score}`} title={x ? `${dn(dom)} · ${dimName(dim)} (${x.code})${x.gap ? ` · gap ${x.gap}` : ""}` : ""}>{x?.na ? "N/A" : x?.score ?? "—"}{x?.critical ? "▲" : ""}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {isStaff() && c.tier !== 1 && <><Robustness calc={c} /><Movement eng={eng} /></>}

      {isStaff() && (
        <section className="card">
          <h2>Assessment progress</h2>
          <Table head={["Domain", "Scored", "N/A", "Scored without evidence"]} rows={Object.entries(d.data.progress).map(([k, p]: any) => [dn(k), `${p.scored} / ${p.total}`, p.na, p.missing_evidence > 0 ? <Badge tone="amber">{p.missing_evidence}</Badge> : "0"])} />
          <details><summary>Calculation trace</summary><pre>{(c.trace ?? []).length ? c.trace.join("\n") : "No calculation steps recorded for this result. Score some indicators and reload."}</pre></details>
        </section>
      )}
    </>
  );
}
