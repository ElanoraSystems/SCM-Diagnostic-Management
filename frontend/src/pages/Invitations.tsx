import { FormEvent, useEffect, useState } from "react";

import { api, niceDate, useLoad, useLookups } from "../api";
import { Icon } from "../icons";
import { Alert, Badge, Field, useAction } from "../ui";
import { QuestionnaireForm, type QuestionnaireIO } from "./Participant";

const STATUS_LABEL: Record<string, string> = { invited: "Invited", opened: "Opened", in_progress: "In progress", submitted: "Submitted", expired: "Link expired", revoked: "Revoked" };
const STATUS_TONE: Record<string, any> = { submitted: "green", in_progress: "blue", opened: "blue", expired: "amber", revoked: "grey", invited: "grey" };
const PART_NAME: Record<string, string> = { A: "About you", B: "How the business runs", C: "Monthly figures", D: "Part D", E: "Part E", F: "Part F" };

export function Coverage({ eng }: { eng: any }) {
  const resp = useLoad<any[]>(`engagements/${eng.id}/responses/`);
  const rows = (resp.data ?? []).filter((r) => !r.not_applicable);
  if (!resp.data) return null;
  const heard = rows.filter((r) => r.participant_answer).length;
  const pct = rows.length ? Math.round((heard / rows.length) * 100) : 0;
  return (
    <div className="coverage">
      <strong>{heard} of {rows.length} indicators</strong> have a participant view
      <div className="pgbar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label="Indicators with a participant view"><span style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export default function Invitations({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/invitations/`);
  // Participants answer on their own phones: refresh "who has answered" and help requests while this page is open.
  useEffect(() => { const t = window.setInterval(() => { if (!document.hidden) list.reload(); }, 20000); return () => window.clearInterval(t); }, [list.reload]);
  const lk = useLookups();
  const act = useAction();
  const [assist, setAssist] = useState<number | null>(null);
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fm = e.currentTarget;
    await act.run(() => api(`engagements/${eng.id}/invitations/`, { body: Object.fromEntries(new FormData(fm).entries()) }).then(() => { fm.reset(); list.reload(); }), "Invitation sent");
  }
  const io = (id: number): QuestionnaireIO => ({
    load: () => api(`engagements/${eng.id}/invitations/${id}/`),
    consent: (c) => api(`engagements/${eng.id}/invitations/${id}/answers/`, { method: "PUT", body: { consent: c } }),
    save: (answers) => api(`engagements/${eng.id}/invitations/${id}/answers/`, { method: "PUT", body: { answers } }),
    submit: () => api(`engagements/${eng.id}/invitations/${id}/answers/`, { method: "PUT", body: { submit: true } }),
    check: (answers) => api("p/check/", { body: { answers } }).catch(() => ({ warnings: [] })),
    help: async () => undefined,
  });
  return (
    <>
      <section className="card">
        <h2>Participant questionnaire</h2>
        <p className="muted">Participants complete the questionnaire themselves from a link and one-time code sent by email, SMS or WhatsApp. Their answers pre-fill your workspace as self-reported evidence at Grade C at most; scores stay empty until you verify. Where someone asks for help, complete it with them: it is recorded as assisted.</p>
        <form className="grid4" onSubmit={send}>
          <Field label="Name"><input name="name" /></Field>
          <Field label="Send by"><select name="channel"><option value="email">Email</option><option value="sms">SMS</option><option value="whatsapp">WhatsApp</option></select></Field>
          <Field label="Email or cellphone"><input name="destination" required /></Field>
          <Field label="Which parts">
            <select name="route">
              <option value="individual">Individual (Part A)</option>
              <option value="member">Co-op member (Part A)</option>
              <option value="business">Business (Parts B–F, once per business)</option>
              <option value="individual_business">Individual with own business (A–F)</option>
            </select>
          </Field>
          <Field label="Role"><select name="role" defaultValue="worker">{lk.list("beneficiary_role").map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}</select></Field>
          <Field label="Language" hint="Questions show in this language only where a translation has been entered in Settings; otherwise English"><select name="language" defaultValue="en">{lk.list("language").map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}</select></Field>
          <div><button disabled={act.busy}>Send invitation</button></div>
        </form>
        <span className="muted">{act.note}</span>
        <Alert>{act.error || list.error}</Alert>
      </section>
      <section className="card">
        <h2>Who has answered</h2>
        <Coverage eng={eng} />
        {(list.data ?? []).length === 0 && <p className="muted">No one has been invited yet. Send the first invitation above.</p>}
        <div className="invites">
          {(list.data ?? []).map((i) => (
            <div key={i.id} className={`invite ${i.status}`}>
              <div className="row">
                <strong>{i.name || i.reference}</strong> <small className="code">{i.name ? i.reference : ""}</small>
                <Badge tone={STATUS_TONE[i.status] ?? "grey"}>{STATUS_LABEL[i.status] ?? i.status}</Badge>
                {i.help_requested && <Badge tone="amber">help requested</Badge>}
                <small className="muted">{lk.list("beneficiary_role").find((r) => r.code === i.role)?.label ?? i.role} · {i.channel}: {i.destination}</small>
              </div>
              <div className="pgbar" role="progressbar" aria-valuemin={0} aria-valuemax={i.total} aria-valuenow={i.answered} aria-label={`${i.answered} of ${i.total} answered`}>
                <span style={{ width: `${i.total ? Math.round((i.answered / i.total) * 100) : 0}%` }} />
              </div>
              <div className="parts">
                {i.parts.map((p: any) => <span key={p.part} className={p.answered === p.total ? "done" : p.answered ? "some" : ""}>{PART_NAME[p.part] ?? p.part}: {p.answered}/{p.total}</span>)}
              </div>
              <small className="muted">
                Sent {niceDate(i.created_at)}
                {i.opened_at ? ` · opened ${niceDate(i.opened_at)}` : i.status === "submitted" ? "" : " · not opened yet"}
                {i.submitted_at ? ` · submitted ${niceDate(i.submitted_at)}` : i.status === "expired" ? " · link expired" : ` · link valid until ${new Date(i.expires).toLocaleDateString()}`}
              </small>
              <div className="form-actions">
                {i.can_resend && <button className="secondary" disabled={act.busy} onClick={() => act.run(() => api(`engagements/${eng.id}/invitations/${i.id}/resend/`, { method: "POST" }).then(list.reload), "Reminder sent with a new link and code")}>{i.status === "expired" ? "Send a new link" : i.status === "invited" ? "Send reminder" : "Resend link and code"}</button>}
                {i.status !== "revoked" && <button className="link" onClick={() => setAssist(assist === i.id ? null : i.id)}>{assist === i.id ? "Close" : "Complete with participant"}</button>}
                {i.status !== "revoked" && i.status !== "submitted" && <button className="link" onClick={() => api(`engagements/${eng.id}/invitations/${i.id}/revoke/`, { method: "POST" }).then(list.reload)}>Revoke</button>}
              </div>
            </div>
          ))}
        </div>
        <div className="basis"><Icon name="info" size={18} /><div><strong>What happens to these answers</strong><br />
          <span className="muted">When a participant submits, each answer appears under the matching indicator in the Assessment tab as "What participants said". It counts as interview evidence (Grade C, provisional). It never sets a score: you read it, add documents or observations, and score the indicator. Resending a link replaces the old link and code.</span></div></div>
      </section>
      {assist !== null && (
        <section className="card">
          <h2>Assisted completion</h2>
          <QuestionnaireForm io={io(assist)} assisted onDone={list.reload} />
        </section>
      )}
    </>
  );
}
