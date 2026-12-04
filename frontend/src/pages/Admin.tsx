import { FormEvent, useState } from "react";

import { api, useLoad } from "../api";
import { Alert, Badge, Field, Table, useAction } from "../ui";

const ROLES: Record<string, [string, string][]> = {
  consultancy: [["assessor", "Assessor"], ["reviewer", "Reviewer"], ["engagement_lead", "Engagement lead"], ["methodology_admin", "Methodology administrator"]],
  client: [["client_viewer", "Client viewer"], ["client_contributor", "Client contributor"]],
  funder: [["funder_viewer", "Funder viewer"]],
};

export default function Admin() {
  const orgs = useLoad<any[]>("organisations/");
  const users = useLoad<any[]>("users/");
  return (
    <>
      <section className="card">
        <h1>Administration</h1>
        <p className="muted">Set up client companies and funders, invite people, and control who sees what. New users receive an email link and choose their own password.</p>
      </section>
      <Orgs orgs={orgs} />
      <People orgs={orgs.data ?? []} users={users} />
      <FunderAccess funders={(orgs.data ?? []).filter((o) => o.kind === "funder")} />
    </>
  );
}

function Orgs({ orgs }: { orgs: ReturnType<typeof useLoad<any[]>> }) {
  const act = useAction();
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fm = e.currentTarget;
    await act.run(() => api("organisations/", { body: Object.fromEntries(new FormData(fm).entries()) }).then(() => { fm.reset(); orgs.reload(); }), "Created");
  }
  return (
    <section className="card">
      <h2>Client companies and funders</h2>
      <form className="grid4" onSubmit={add}>
        <Field label="Name"><input name="name" required /></Field>
        <Field label="Type"><select name="kind"><option value="client">Client company</option><option value="funder">Funder</option></select></Field>
        <div><button disabled={act.busy}>Add organisation</button> <span className="muted">{act.note}</span></div>
      </form>
      <Alert>{act.error || orgs.error}</Alert>
      <Table head={["Name", "Type"]} rows={(orgs.data ?? []).map((o) => [o.name, <Badge tone={o.kind === "funder" ? "blue" : "grey"}>{o.kind}</Badge>])} />
    </section>
  );
}

function People({ orgs, users }: { orgs: any[]; users: ReturnType<typeof useLoad<any[]>> }) {
  const act = useAction();
  const [orgId, setOrgId] = useState("");
  const all = [{ id: "", name: "SCM (our own staff)", kind: "consultancy" }, ...orgs];
  const kind = all.find((o) => String(o.id) === orgId)?.kind ?? "consultancy";
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fm = e.currentTarget;
    const d: any = Object.fromEntries(new FormData(fm).entries());
    if (!d.organisation) delete d.organisation;
    await act.run(() => api("users/", { body: d }).then(() => { fm.reset(); setOrgId(""); users.reload(); }), "Invitation emailed");
  }
  const patch = (id: number, body: any) => act.run(() => api(`users/${id}/`, { method: "PATCH", body }).then(users.reload));
  return (
    <section className="card">
      <h2>People</h2>
      <form className="grid4" onSubmit={add}>
        <Field label="Username"><input name="username" required /></Field>
        <Field label="Email"><input name="email" type="email" required /></Field>
        <Field label="Organisation">
          <select name="organisation" value={orgId} onChange={(e) => setOrgId(e.target.value)}>
            {all.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </Field>
        <Field label="Role">
          <select name="role" key={kind}>{ROLES[kind].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </Field>
        <div><button disabled={act.busy}>Invite</button> <span className="muted">{act.note}</span></div>
      </form>
      <Alert>{act.error || users.error}</Alert>
      <Table
        head={["Username", "Email", "Organisation", "Role", "Status", ""]}
        rows={(users.data ?? []).map((u) => [
          u.username, u.email || "—", u.organisation?.name ?? "—", u.role.replace("_", " "),
          <span>{u.is_active ? <Badge tone="green">active</Badge> : <Badge tone="red">deactivated</Badge>} {!u.has_password && <Badge tone="amber">invite pending</Badge>}</span>,
          <span>
            <button className="link" onClick={() => patch(u.id, { is_active: !u.is_active })}>{u.is_active ? "Deactivate" : "Reactivate"}</button>{" "}
            {!u.has_password && <button className="link" onClick={() => act.run(() => api(`users/${u.id}/`, { method: "POST" }), "Link resent")}>Resend link</button>}
          </span>,
        ])}
      />
    </section>
  );
}

function FunderAccess({ funders }: { funders: any[] }) {
  const engs = useLoad<any[]>("engagements/");
  const [eid, setEid] = useState("");
  const linked = useLoad<any[]>(eid ? `engagements/${eid}/funders/` : null, [eid]);
  const act = useAction();
  const [fid, setFid] = useState("");
  const change = (funder: string, action: string) =>
    act.run(() => api(`engagements/${eid}/funders/`, { body: { funder, action } }).then(linked.reload));
  return (
    <section className="card">
      <h2>Funder access</h2>
      <p className="muted">A funder sees gate status, FRI and the funder brief of an engagement only after it is linked here and published. The technical annexure also needs the owner's consent.</p>
      <div className="grid4">
        <Field label="Engagement">
          <select value={eid} onChange={(e) => setEid(e.target.value)}>
            <option value="">Choose…</option>
            {(engs.data ?? []).map((e) => <option key={e.id} value={e.id}>{e.reference} · {e.name}</option>)}
          </select>
        </Field>
        <Field label="Funder">
          <select value={fid} onChange={(e) => setFid(e.target.value)}>
            <option value="">Choose…</option>
            {funders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
        </Field>
        <div><button disabled={!eid || !fid || act.busy} onClick={() => change(fid, "add")}>Link funder</button></div>
      </div>
      <Alert>{act.error}</Alert>
      {eid && <Table head={["Linked funders", ""]} rows={(linked.data ?? []).map((f) => [f.name, <button className="link" onClick={() => change(String(f.id), "remove")}>Remove</button>])} />}
    </section>
  );
}
