import { useLoad } from "../api";
import { Alert, Table, Term } from "../ui";

export default function Portfolio() {
  const p = useLoad<any>("portfolio/");
  if (p.error) return <Alert>{p.error}</Alert>;
  if (!p.data) return <p className="muted">Loading…</p>;
  const d = p.data;
  const b = d.beneficiaries;
  return (
    <>
      <section className="card">
        <h1>Portfolio</h1>
        <p className="muted">Cohort views protect identity: benchmarks and beneficiary figures appear only when at least {d.minimum_cohort} records are behind them.</p>
        <div className="kpis">
          <div><small>Approved or published</small><strong>{d.engagements}</strong></div>
          <div><small>With an <Term k="EHI">EHI</Term></small><strong>{d.assessed}</strong></div>
          <div><small>Average <Term k="EHI">EHI</Term></small><strong>{d.average_ehi ?? "withheld"}</strong></div>
        </div>
        <h3>Benchmarks by segment</h3>
        <Table head={["Segment", "Average EHI"]} rows={Object.entries(d.benchmarks_by_segment).map(([k, v]: any) => [k, v])} />
      </section>
      <section className="card">
        <h2>Beneficiary cohort</h2>
        {b.withheld ? <p className="muted">Fewer than {b.minimum_cohort} people have answered so far: figures are withheld to protect identity.</p> : (
          <>
            <p>{b.total} answered · youth {b.youth ?? `under ${b.minimum_cohort}, withheld`} · with disability {b.disability ?? `under ${b.minimum_cohort}, withheld`}</p>
            <Table head={["Gender", "Count"]} rows={Object.entries(b.gender).map(([k, v]: any) => [k === "not stated" ? "Profile not yet provided" : k, v ?? `Under ${b.minimum_cohort} (withheld)`])} />
            <p className="muted">Only people who have submitted their questionnaire are counted. A figure is hidden whenever fewer than {b.minimum_cohort} people sit behind it, so no individual can be picked out.</p>
          </>
        )}
      </section>
    </>
  );
}
