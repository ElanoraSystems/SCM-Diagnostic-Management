import { round1, useLoad } from "../api";
import { Alert, Badge, Table, isStaff } from "../ui";

const bandTone = (name?: string) =>
  ({ Critical: "red", Vulnerable: "amber", Developing: "yellow", Established: "green", Advanced: "green", Transformational: "green" } as Record<string, string>)[name ?? ""] ?? "grey";
const bandOf = (s: number) => (s >= 90 ? "Transformational" : s >= 80 ? "Advanced" : s >= 60 ? "Established" : s >= 40 ? "Developing" : s >= 20 ? "Vulnerable" : "Critical");
const DIMS = ["SA", "G", "C", "E", "I", "V"];

export default function Dashboard({ eng }: { eng: any }) {
  const d = useLoad<any>(`engagements/${eng.id}/dashboard/`);
  if (d.error) return <Alert>{d.error}</Alert>;
  if (!d.data) return <p className="muted">Loading…</p>;
  const c = d.data.calc;
  if (!d.data.heatmap) {
    return (
      <section className="card">
        <h2>Funding view</h2>
        <p className="big">{c.headline_display ?? "Classification suppressed"}</p>
        <p>FRI: {round1(c.fri)} · {c.fri_status}</p>
        <Table head={["Gate", "Status"]} rows={(d.data.gates ?? []).map((g: any) => [`${g.code} ${g.name}`, g.status])} />
      </section>
    );
  }
  const domains: [string, any][] = Object.entries(c.domains ?? {});
  return (
    <>
      <section className="card">
        {c.tier === 1 ? (
          <>
            <p className="big">Indicative screen score: {round1(c.indicative_score)} <Badge tone="amber">indicative</Badge></p>
            <p className="muted">A Rapid Screen never produces an EHI or a classification.</p>
          </>
        ) : (
          <>
            <p className="big">{c.headline_display ?? "Headline classification suppressed"}</p>
            {c.suppressed && <Alert tone="info">Coverage is below 80% or a critical indicator is unassessed, so no classification is shown. Domain results are shown with their coverage.</Alert>}
            <div className="kpis">
              <div><small>EHI</small><strong>{round1(c.ehi)}</strong></div>
              <div><small>Coverage</small><strong>{c.coverage ? round1(Number(c.coverage) * 100) : "—"}%</strong></div>
              <div><small>FRI</small><strong>{round1(c.fri)}</strong></div>
              <div><small>Readiness</small><strong>{c.fri_status}</strong></div>
              <div><small>Rating</small><strong>{(c.rating_status ?? "suppressed").replace("_", " ")}</strong></div>
              <div><small>Total gap</small><strong>{c.total_gap}</strong></div>
            </div>
            {c.open_critical_gaps?.length > 0 && <Alert>Open critical gaps: {c.open_critical_gaps.join(", ")}</Alert>}
          </>
        )}
      </section>
      <section className="card">
        <h2>Domain scores</h2>
        {domains.map(([code, v]) => (
          <div key={code} className="bar">
            <span className="barlabel">{code}</span>
            <div className="track"><div className={`fill ${bandTone(v.score === null ? undefined : bandOf(Number(v.score)))}`} style={{ width: `${Number(v.score ?? 0)}%` }} /></div>
            <span>{v.score === null ? "Not assessed" : `${round1(v.score)} · coverage ${round1(Number(v.coverage) * 100)}%`}</span>
          </div>
        ))}
      </section>
      <section className="card">
        <h2>Heatmap</h2>
        <p className="muted">Maturity 0–5. ▲ marks critical indicators. Values are printed, not colour alone.</p>
        <div className="scroll">
          <table className="heat">
            <thead><tr><th />{DIMS.map((x) => <th key={x}>{x}</th>)}</tr></thead>
            <tbody>
              {Object.entries(d.data.heatmap).map(([dom, cells]: any) => (
                <tr key={dom}>
                  <th>{dom}</th>
                  {DIMS.map((dim) => {
                    const x = cells[dim];
                    return <td key={dim} className={x?.score == null ? "h-null" : `h-${x.score}`} title={x ? `${x.code}${x.gap ? ` · gap ${x.gap}` : ""}` : ""}>{x?.na ? "N/A" : x?.score ?? "—"}{x?.critical ? "▲" : ""}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <div className="grid2">
        <section className="card">
          <h2>Maturity gaps</h2>
          {Object.entries(c.gap_by_domain ?? {}).length === 0 && <p className="muted">No targets set, or no gaps.</p>}
          {Object.entries(c.gap_by_domain ?? {}).map(([k, v]: any) => (
            <div key={k} className="bar"><span className="barlabel">{k}</span><div className="track"><div className="fill blue" style={{ width: `${Math.min(100, v * 8)}%` }} /></div><span>{v}</span></div>
          ))}
        </section>
        <section className="card">
          <h2>Priority distribution</h2>
          {Object.entries(d.data.priorities ?? {}).map(([k, v]: any) => <p key={k}><Badge tone={k === "P1" ? "red" : "grey"}>{k}</Badge> {v}</p>)}
        </section>
      </div>
      {isStaff() && (
        <section className="card">
          <h2>Progress by domain</h2>
          <Table head={["Domain", "Scored", "N/A", "Scored without evidence"]} rows={Object.entries(d.data.progress).map(([k, p]: any) => [`${k} ${p.name}`, `${p.scored}/${p.total}`, p.na, p.missing_evidence])} />
          <details><summary>Calculation trace</summary><pre>{(c.trace ?? []).join("\n")}</pre></details>
        </section>
      )}
    </>
  );
}
