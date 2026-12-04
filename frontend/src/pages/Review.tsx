import { useState } from "react";

import { api, useLoad } from "../api";
import { Alert, Badge, Field, Table, can, useAction } from "../ui";

const NEXT: Record<string, [string, string, string[]][]> = {
  draft: [["submitted", "Submit for review", ["assessor", "engagement_lead"]]],
  returned: [["submitted", "Resubmit", ["assessor", "engagement_lead"]]],
  submitted: [["technical_review", "Start technical review", ["reviewer"]]],
  technical_review: [["returned", "Return to assessor", ["reviewer"]], ["approved", "Approve", ["reviewer"]]],
  approved: [["published", "Publish (final)", ["engagement_lead"]], ["draft", "Reopen", ["engagement_lead"]]],
  published: [["draft", "Reopen (new revision)", ["engagement_lead"]]],
};

export default function Review({ eng, reloadEng }: { eng: any; reloadEng: () => void }) {
  const blockers = useLoad<any[]>(`engagements/${eng.id}/blockers/`, [eng.status]);
  const events = useLoad<any[]>(`engagements/${eng.id}/events/`, [eng.status]);
  const comments = useLoad<any[]>(`engagements/${eng.id}/comments/`);
  const audit = useLoad<any[]>(can("engagement_lead", "reviewer") ? `engagements/${eng.id}/audit/` : null);
  const act = useAction();
  const [comment, setComment] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const move = (to: string, provisional = false) =>
    act.run(() => api(`engagements/${eng.id}/transition/`, { body: { to, comment: note, provisional } }).then(() => { setNote(""); reloadEng(); events.reload(); blockers.reload(); }), "Done");
  return (
    <>
      <section className="card">
        <div className="row"><h2>Workflow</h2><Badge tone="blue">{eng.status.replace("_", " ")}</Badge><span className="muted">revision {eng.revision}</span></div>
        <p className="muted">Draft → submitted → technical review → returned or approved → published → superseded. The reviewer must differ from the assessor.</p>
        <Field label="Comment for the record"><input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        <div className="row">
          {(NEXT[eng.status] ?? []).filter(([, , roles]) => can(...roles)).map(([to, label]) => (
            <button key={to} disabled={act.busy} className={to === "draft" || to === "returned" ? "secondary" : ""} onClick={() => move(to)}>{label}</button>
          ))}
          {eng.status === "approved" && can("engagement_lead") && <button className="secondary" onClick={() => move("published", true)}>Publish as provisional</button>}
        </div>
        <Alert>{act.error}</Alert>
        <h3>Publication checks</h3>
        {(blockers.data ?? []).length === 0 && !blockers.error && <p>No blockers: final publication is allowed once approved.</p>}
        <Alert>{blockers.error}</Alert>
        <ul>{(blockers.data ?? []).map((b: any, i: number) => <li key={i}><Badge tone="amber">{b.code.replace(/_/g, " ")}</Badge> {b.message}</li>)}</ul>
      </section>
      <section className="card">
        <h2>Review comments</h2>
        {can("reviewer", "engagement_lead", "assessor") && (
          <div className="row">
            <input placeholder="Indicator (optional)" value={code} onChange={(e) => setCode(e.target.value)} style={{ width: 160 }} />
            <input placeholder="Comment" value={comment} onChange={(e) => setComment(e.target.value)} style={{ flex: 1 }} />
            <button onClick={() => act.run(() => api(`engagements/${eng.id}/comments/`, { body: { text: comment, code } }).then(() => { setComment(""); comments.reload(); blockers.reload(); }))}>Add</button>
          </div>
        )}
        <Table head={["Indicator", "Comment", "By", "Status", ""]} rows={(comments.data ?? []).map((c) => [c.code || "—", c.text, c.author, c.resolved ? <Badge tone="green">resolved</Badge> : <Badge tone="amber">open</Badge>,
          !c.resolved && <button className="link" onClick={() => api(`engagements/${eng.id}/comments/${c.id}/resolve/`, { method: "POST" }).then(() => { comments.reload(); blockers.reload(); })}>Resolve</button>])} />
      </section>
      <section className="card">
        <h2>History</h2>
        <Table head={["When", "From", "To", "By", "Revision", "Comment"]} rows={(events.data ?? []).map((e) => [e.at.slice(0, 16).replace("T", " "), e.from, e.to, e.by, e.revision, e.comment])} />
        {audit.data && <details><summary>Audit log (latest 200)</summary><Table head={["When", "User", "Action", "Changes"]} rows={audit.data.map((a: any) => [a.at.slice(0, 19).replace("T", " "), a.user, a.action, JSON.stringify(a.changes)])} /></details>}
      </section>
    </>
  );
}
