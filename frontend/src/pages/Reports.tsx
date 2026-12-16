import { useState } from "react";

import { api, download, niceDate, niceDateTime, useLoad } from "../api";
import { Icon } from "../icons";
import { Alert, Badge, Table, statusLabel, can, isStaff, useAction } from "../ui";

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
const ABOUT: Record<string, [string, string]> = {
  owner: ["For the business owner", "Plain language: what is working, the three fixes that matter most, and the next 30 days."],
  funder: ["For funders", "Results, eligibility gates, key risks and conditions. The only report a funder user can open."],
  investment: ["For a funder deciding", "The proposal and its support envelope, whether support can lawfully be given, market, risks, roadmap and graduation."],
  slides: ["For a meeting", "Up to ten slides (PowerPoint) from the same figures. A slide with nothing to say is left out."],
  full: ["For the assessment file", "Everything: method, every domain with its reasoning, findings, roadmap, market, spend, governance and annexures."],
  risk: ["For corrective action", "The risk register with likelihood, impact, containment and owners."],
  vcam: ["For hand-over to delivery", "Baseline and development plans by stage, with the rules that sequence them."],
  annexure: ["For auditors", "Scores, evidence register with hashes, approval history and how the result was calculated. Funders see it only with the owner's consent."],
};
const label = Object.fromEntries(TYPES);

export default function Reports({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/reports/`);
  const act = useAction();
  const [making, setMaking] = useState("");
  const [q, setQ] = useState("");
  const base = `engagements/${eng.id}/reports/`;
  return (
    <>
    <section className="card center-head">
      <div>
        <h2>Reports Center</h2>
        <p className="muted">Every report is rendered from one approved snapshot, so figures reconcile across every report. A report is a draft until the engagement lead approves it; drafts and provisional publications carry a DRAFT watermark.</p>
      </div>
    </section>
    <section className="card">
      {isStaff() && <h3 className="section-label">Available reports</h3>}
      {isStaff() && (
        <div className="report-grid">
          {TYPES.filter(([k]) => !(eng.purpose === "risk" && ["funder", "investment"].includes(k))).map(([k, l]) => (
            <div key={k} className="report-card">
              <span className="rc-icon" aria-hidden="true"><Icon name={k === "slides" ? "chart" : k === "risk" ? "alert" : "clipboard"} size={20} /></span>
              <strong>{l}</strong>
              <small className="muted">{ABOUT[k][0]}</small>
              <p>{ABOUT[k][1]}</p>
              <button className="secondary" disabled={act.busy} aria-busy={making === k}
                onClick={async () => { setMaking(k); await act.run(() => api(base, { body: { type: k } }).then(list.reload), `${l} generated`); setMaking(""); }}>
                {making === k ? "Generating… this can take a moment" : "Generate"}<span className="sr-only"> {l}</span>
              </button>
            </div>
          ))}
        </div>
      )}
      <span className="muted">{act.note}</span>
      <Alert>{act.error || list.error}</Alert>
      <div className="report-list-head">
        <h3>Generated reports ({(list.data ?? []).length})</h3>
        <label className="search" aria-label="Search generated reports"><Icon name="search" size={16} /><input placeholder="Search reports…" value={q} onChange={(e) => setQ(e.target.value)} /></label>
      </div>
      <Table
        head={["Report", "Status", "Generated", "Snapshot", "Download", ""]}
        rows={(list.data ?? []).filter((r) => !q.trim() || `${label[r.type]} ${statusLabel(r.status)}`.toLowerCase().includes(q.trim().toLowerCase())).map((r) => [
          <span className="doc-name"><span className="doc-icon" aria-hidden="true"><Icon name="clipboard" size={16} /></span>{label[r.type]}</span>,
          <span><Badge tone={r.status === "approved" ? "green" : r.status === "superseded" ? "red" : "grey"}>{statusLabel(r.status)}</Badge> {r.provisional && <Badge tone="amber">provisional</Badge>}</span>,
          niceDateTime(r.created_at),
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
    </>
  );
}
