import { useLoad } from "../api";
import { Icon } from "../icons";
import { Alert, EmptyState, Skeleton, isStaff } from "../ui";

const ORDER = ["Critical", "High", "Medium", "Low"] as const;

/** The corrective action plan: what we recommend, in the order to do it. Advice for the client to confirm and carry out. */
export default function Actions({ eng }: { eng: any }) {
  const d = useLoad<any>(`engagements/${eng.id}/risk/`);
  const staff = isStaff();
  if (d.error) return <section className="card"><Alert>{d.error}</Alert></section>;
  if (!d.data) return <section className="card"><Skeleton lines={5} /></section>;
  const reg = d.data;
  const keep = (a: any) => staff || a.source === "system" || a.status === "approved";
  const groups = ORDER.map((lv) => ({
    lv,
    items: reg.rows.filter((r: any) => r.level === lv).map((r: any) => ({ r, acts: r.actions.filter(keep) })).filter((x: any) => x.acts.length),
  })).filter((g) => g.items.length);
  if (groups.length === 0) return <section className="card"><EmptyState icon="clipboard" title="No recommended actions yet" text={staff ? "Score some indicators in Assess and the recommended actions appear here." : "Your consultant will add recommended actions once the assessment is complete."} /></section>;
  return (
    <>
      <section className="card">
        <div className="row spread">
          <h2>Recommended corrective actions</h2>
          <button className="secondary no-print" onClick={() => window.print()}><Icon name="download" size={16} /> Print or save as PDF</button>
        </div>
        <p className="muted">Our recommendations, ordered by how urgent the risk is. Owners and dates are suggestions for you to confirm; you decide what to take on and when.{staff && " Actions marked draft have not been approved by a reviewer and are not shown to the client."}</p>
        <div className="rk-tiles">{groups.map((g) => <div key={g.lv} className={`rk-tile rk-${g.lv.toLowerCase()} static`}><strong>{g.items.length}</strong><span>{g.lv}</span><small>{reg.timeframe[g.lv]}</small></div>)}</div>
      </section>
      {groups.map((g) => (
        <section key={g.lv} className="card">
          <h3>{g.lv} priority <small className="muted">· {reg.timeframe[g.lv]}</small></h3>
          <ol className="plan">
            {g.items.map(({ r, acts }: any) => acts.map((a: any, i: number) => (
              <li key={r.code + i}>
                <strong>{a.text}</strong>
                <small className="muted">
                  Because: {r.domain_name}, {r.title}{r.gap ? ` (${r.gap} level${r.gap > 1 ? "s" : ""} short of where it should be)` : ""}
                  {a.owner ? ` · suggested owner ${a.owner}` : " · suggested owner: to be confirmed with you"}
                  {a.due ? ` · suggested by ${a.due}` : ""}
                  {a.kpi ? ` · you will know it worked when: ${a.kpi}` : ""}
                  {staff && a.source !== "system" && a.status !== "approved" ? " · DRAFT" : ""}
                </small>
              </li>
            )))}
          </ol>
        </section>
      ))}
    </>
  );
}
