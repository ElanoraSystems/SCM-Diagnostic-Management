import { FormEvent, useState } from "react";

import { api, useLoad } from "../api";
import { Alert, Badge, Field, Table, useAction } from "../ui";
import { QuestionnaireForm, type QuestionnaireIO } from "./Participant";

export default function Invitations({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/invitations/`);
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
          <Field label="Role"><select name="role"><option value="worker">Worker</option><option value="owner">Owner / manager</option><option value="prospective_owner">Prospective owner</option><option value="member">Co-op member</option><option value="waste_picker">Waste picker</option></select></Field>
          <Field label="Language"><select name="language"><option value="en">English</option><option value="zu">isiZulu</option><option value="xh">isiXhosa</option><option value="st">Sesotho</option><option value="tn">Setswana</option><option value="nso">Sepedi</option><option value="af">Afrikaans</option></select></Field>
          <div><button disabled={act.busy}>Send invitation</button></div>
        </form>
        <span className="muted">{act.note}</span>
        <Alert>{act.error || list.error}</Alert>
        <Table head={["Participant", "Sent to", "Parts", "Status", ""]} rows={(list.data ?? []).map((i) => [
          i.reference, `${i.channel}: ${i.destination}`, i.route.replace("_", " "),
          <span><Badge tone={i.status === "submitted" ? "green" : "grey"}>{i.status.replace("_", " ")}</Badge> {i.help_requested && <Badge tone="amber">help requested</Badge>}</span>,
          <span>
            <button className="link" onClick={() => setAssist(assist === i.id ? null : i.id)}>{assist === i.id ? "Close" : "Complete with participant"}</button>{" "}
            <button className="link" onClick={() => api(`engagements/${eng.id}/invitations/${i.id}/revoke/`, { method: "POST" }).then(list.reload)}>Revoke</button>
          </span>,
        ])} />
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
