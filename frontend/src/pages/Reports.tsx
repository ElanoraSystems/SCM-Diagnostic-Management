import { api, download, useLoad } from "../api";
import { Alert, Badge, Table, can, isStaff, useAction } from "../ui";

const TYPES: [string, string][] = [
  ["owner", "SMME Owner Feedback Brief"],
  ["funder", "Funder / Executive Brief"],
  ["investment", "Investment Case"],
  ["slides", "Executive Slides"],
  ["full", "Full Diagnostic Report"],
  ["risk", "Risk Assessment & Corrective Action Report"],
  ["vcam", "VCAM Hand-over Pack"],
  ["annexure", "Technical Annexure"],
];
const label = Object.fromEntries(TYPES);

export default function Reports({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/reports/`);
  const act = useAction();
  const base = `engagements/${eng.id}/reports/`;
  return (
    <section className="card">
      <h2>Reports</h2>
      <p className="muted">Every report is rendered from one approved snapshot, so figures reconcile across all five. A report is a draft until the engagement lead approves it; drafts and provisional publications carry a DRAFT watermark.</p>
      {isStaff() && (
        <div className="row">
          {TYPES.map(([k, l]) => (
            <button key={k} className="secondary" disabled={act.busy} onClick={() => act.run(() => api(base, { body: { type: k } }).then(list.reload), `${l} generated`)}>
              Generate {l}
            </button>
          ))}
        </div>
      )}
      <span className="muted">{act.note}</span>
      <Alert>{act.error || list.error}</Alert>
      <Table
        head={["Report", "Status", "Generated", "Snapshot", "Download", ""]}
        rows={(list.data ?? []).map((r) => [
          label[r.type],
          <span><Badge tone={r.status === "approved" ? "green" : r.status === "superseded" ? "red" : "grey"}>{r.status}</Badge> {r.provisional && <Badge tone="amber">provisional</Badge>}</span>,
          r.created_at.slice(0, 16).replace("T", " "),
          `#${r.snapshot}`,
          <span>
            {r.type === "slides" ? (
              <button className="link" onClick={() => download(`${base}${r.id}/download/pptx/`, `${eng.reference}-${r.type}.pptx`)}>PPTX</button>
            ) : (
              <>
                <button className="link" onClick={() => download(`${base}${r.id}/download/pdf/`, `${eng.reference}-${r.type}.pdf`)}>PDF</button>{" "}
                <button className="link" onClick={() => download(`${base}${r.id}/download/docx/`, `${eng.reference}-${r.type}.docx`)}>DOCX</button>
              </>
            )}
          </span>,
          can("engagement_lead") && r.status === "draft" ? <button className="link" onClick={() => act.run(() => api(`${base}${r.id}/approve/`, { method: "POST" }).then(list.reload))}>Approve</button> : "",
        ])}
      />
    </section>
  );
}
