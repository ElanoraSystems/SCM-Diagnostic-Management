import { useState } from "react";

import { api, niceDate, niceDateTime, useLoad } from "../api";
import { Alert, Badge, Field, Table, can, goTo, statusLabel, useAction, withCodeTips } from "../ui";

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
  const cat = useLoad<any>(`methodology/current/?engagement=${eng.id}`);
  const names: Record<string, string> = Object.fromEntries((cat.data?.indicators ?? []).map((i: any) => [i.code, i.title]));
  const act = useAction();
  const [comment, setComment] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const move = (to: string, provisional = false) =>
    act.run(() => api(`engagements/${eng.id}/transition/`, { body: { to, comment: note, provisional } }).then(() => { setNote(""); reloadEng(); events.reload(); blockers.reload(); }), "Done");
  return (
    <>
      <section className="card">
        <div className="row"><h2>Workflow</h2><Badge tone="blue">{statusLabel(eng.status)}</Badge><span className="muted">revision {eng.revision}</span></div>
        <p className="muted">Draft → submitted → technical review → returned or approved → published → superseded. The reviewer must differ from the assessor.</p>
        <h3>Publication checks</h3>
        {(blockers.data ?? []).length === 0 && !blockers.error && <p>No blockers: final publication is allowed once approved.</p>}
        <Alert>{blockers.error}</Alert>
        {(blockers.data ?? []).length > 0 && !["draft", "returned"].includes(eng.status) && <p className="muted">Each check has a link that takes you to the item. Scores and ratings are locked once an assessment is approved, so an engagement lead must reopen it to make the change, then submit and approve it again.</p>}
        <ul className="check-list">{(blockers.data ?? []).map((b: any, i: number) => <li key={i}><Badge tone="amber plain">{checkLabel(b.code)}</Badge> {withCodeTips(b.message.replace(/([^.])$/, "$1."), names)}{fixLink(b, eng)}</li>)}</ul>
        <h3>Decision</h3>
        <Field label="Comment for the record"><input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        <div className="row">
          {(NEXT[eng.status] ?? []).filter(([, , roles]) => can(...roles)).map(([to, label]) => (
            <button key={to} disabled={act.busy} className={to === "draft" || to === "returned" ? "secondary" : ""} onClick={() => move(to)}>{label}</button>
          ))}
          {eng.status === "approved" && can("engagement_lead") && <button className="secondary" onClick={() => move("published", true)}>Publish as provisional</button>}
        </div>
        {(NEXT[eng.status] ?? []).length > 0 && (NEXT[eng.status] ?? []).every(([, , roles]) => !can(...roles)) && (
          <p className="muted">The next step ({(NEXT[eng.status] ?? []).map(([, l]) => l.toLowerCase()).join(" or ")}) is for a {[...new Set((NEXT[eng.status] ?? []).flatMap(([, , r]) => r))].map((r) => r.replace("_", " ")).join(" or ")}. Your role cannot do it.</p>
        )}
        {["draft", "returned"].includes(eng.status) && (blockers.data ?? []).length > 0 && <p className="muted">You can submit now, but the reviewer cannot approve until the {(blockers.data ?? []).length} check{(blockers.data ?? []).length === 1 ? "" : "s"} above {(blockers.data ?? []).length === 1 ? "is" : "are"} cleared.</p>}
        <Alert>{act.error}</Alert>
        {eng.status === "approved" && (blockers.data ?? []).length > 0 && <p className="muted">Publishing as final is blocked until the {(blockers.data ?? []).length} check{(blockers.data ?? []).length === 1 ? "" : "s"} above {(blockers.data ?? []).length === 1 ? "is" : "are"} cleared; "Publish as provisional" is the way to release with caveats.</p>}
      </section>
      <section className="card">
        <h2>Review comments</h2>
        {can("reviewer", "engagement_lead", "assessor") && (
          <div className="row">
            <input aria-label="Indicator code (optional)" placeholder="Indicator (optional)" value={code} onChange={(e) => setCode(e.target.value)} style={{ width: 160 }} />
            <input aria-label="Review comment" placeholder="Comment" value={comment} onChange={(e) => setComment(e.target.value)} style={{ flex: 1 }} />
            <button onClick={() => act.run(() => api(`engagements/${eng.id}/comments/`, { body: { text: comment, code } }).then(() => { setComment(""); comments.reload(); blockers.reload(); }))}>Add</button>
          </div>
        )}
        <Table head={["Indicator", "Comment", "By", "Status", ""]} rows={(comments.data ?? []).map((c) => [c.code || "—", c.text, c.author, c.resolved ? <Badge tone="green">resolved</Badge> : <Badge tone="amber">open</Badge>,
          !c.resolved && <button className="link" onClick={() => api(`engagements/${eng.id}/comments/${c.id}/resolve/`, { method: "POST" }).then(() => { comments.reload(); blockers.reload(); })}>Resolve</button>])} />
      </section>
      <section className="card">
        <h2>History</h2>
        <Table head={["When", "From", "To", "By", "Revision", "Comment"]} rows={(events.data ?? []).map((e) => [niceDateTime(e.at), statusLabel(e.from), statusLabel(e.to), e.by, e.revision, e.comment])} />
        {audit.data && <details><summary>Audit log (latest 200)</summary><Table head={["When", "User", "Action", "Changes"]} rows={audit.data.map((a: any) => [niceDateTime(a.at), a.user, a.action, JSON.stringify(a.changes)])} /></details>}
      </section>
    </>
  );
}

/** Where to go to fix a publication check. Returns null when the fix is on this page or needs no navigation. */
function fixLink(b: { code: string; message: string }, eng: any) {
  const iv = b.message.match(/#(\d+)/)?.[1];
  const ind = b.message.match(/\b(D\d{2}-[A-Z]{1,2})\b/)?.[1];
  const gate = b.message.match(/Gate (G\d+)/)?.[1];
  let to: [string, string, string?] | null = null;  // [label, hash, focus]
  if (b.code === "legal_register") {
    if (!can("methodology_admin")) return <span className="muted"> A methodology administrator reviews these in Settings → Legal register.</span>;
    to = ["Open the legal register", "/settings/legal"];
  }
  else if (iv) to = [`Open intervention #${iv}`, `/e/${eng.id}/delivery`, `iv:${iv}`];
  else if (gate) to = [`Open gate ${gate}`, `/e/${eng.id}/workspace`, `gate:${gate}`];
  else if (b.code === "critical_gap_no_p1") to = ["Open interventions", `/e/${eng.id}/delivery`, ind ? `ivs:${ind}` : "ivs:"];
  else if (ind) to = [`Open ${ind}`, `/e/${eng.id}/workspace`, `ind:${ind}`];
  else if (b.code === "critical_unassessed") to = ["Open scoring", `/e/${eng.id}/workspace`];
  if (!to) return null;
  const [label, hash, focus] = to;
  return <button className="link fix-link" onClick={() => goTo(hash, focus)}>{label} →</button>;
}

const CHECK_LABEL: Record<string, string> = { critical_evidence: "Critical evidence", rationale_missing: "Rationale missing", legal_register: "Legal register", ips_missing: "Action priority missing", critical_unassessed: "Critical unassessed", critical_gap_no_p1: "Critical gap, no P1 action", open_comments: "Open review comments" };
const checkLabel = (code: string) => CHECK_LABEL[code] ?? (code.charAt(0).toUpperCase() + code.slice(1).replace(/_/g, " "));
