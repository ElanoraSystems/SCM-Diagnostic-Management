import { FormEvent, useState } from "react";

import { api, useLoad } from "../api";
import { Alert, Badge, Field, Table, ask, confirmBox, useAction } from "../ui";

const ROLES: Record<string, [string, string][]> = {
  consultancy: [["assessor", "Assessor"], ["reviewer", "Reviewer"], ["engagement_lead", "Engagement lead"], ["methodology_admin", "Methodology administrator"]],
  client: [["client_viewer", "Client viewer"], ["client_contributor", "Client contributor"]],
  funder: [["funder_viewer", "Funder viewer"]],
};

/** Clients, funders, people and funder access: sections of the Settings page. */
export function Companies() {
  const orgs = useLoad<any[]>("organisations/");
  return <Orgs orgs={orgs} />;
}

/** Who can sign in, as what, and which funders see which engagement. */
export function UsersAndAccess() {
  const orgs = useLoad<any[]>("organisations/");
  const users = useLoad<any[]>("users/");
  return (
    <>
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
  const rename = async (o: any) => {
    const name = await ask(`Rename ${o.name}`, { placeholder: o.name, confirm: "Rename" });
    if (name) act.run(() => api(`organisations/${o.id}/`, { method: "PATCH", body: { name } }).then(orgs.reload), "Renamed");
  };
  const retype = async (o: any) => {
    const to = o.kind === "client" ? "funder" : "client company";
    const body = { kind: o.kind === "client" ? "funder" : "client" };
    if (await confirmBox(`Change ${o.name} to a ${to}?`, o.kind === "client" ? "It will stop appearing in the client list when you create an engagement." : "It will appear in the client list when you create an engagement.", "Change type")) {
      act.run(() => api(`organisations/${o.id}/`, { method: "PATCH", body }).then(orgs.reload), `${o.name} is now a ${to}`);
    }
  };
  const remove = async (o: any) => {
    if (await confirmBox(`Delete ${o.name}?`, "This cannot be undone. It is allowed only because no people or engagements belong to it.")) {
      act.run(() => api(`organisations/${o.id}/`, { method: "DELETE" }).then(orgs.reload), `${o.name} deleted`);
    }
  };
  return (
    <section className="card">
      <h2>Client companies and funders</h2>
      <p className="muted">A <strong>client company</strong> is an enterprise being assessed: it appears in the list when you create an engagement. A <strong>funder</strong> provides funding and only sees the engagements you link to it. Pick the type carefully; you can correct it later while nothing depends on it.</p>
      <form className="grid4" onSubmit={add}>
        <Field label="Name"><input name="name" required /></Field>
        <Field label="Type"><select name="kind" defaultValue="client"><option value="client">Client company</option><option value="funder">Funder</option></select></Field>
        <div><button disabled={act.busy}>Add organisation</button></div>
      </form>
      <Alert>{act.error || orgs.error}</Alert>
      <Table
        head={["Name", "Type", "People", "Engagements", ""]}
        rows={(orgs.data ?? []).map((o) => [
          <strong>{o.name}</strong>,
          <Badge tone={o.kind === "funder" ? "blue" : "green"}>{o.kind === "funder" ? "Funder" : "Client company"}</Badge>,
          o.people, o.engagements,
          <span className="cell-actions">
            <button className="link" onClick={() => rename(o)}>Rename</button>
            {o.people === 0 && o.engagements === 0 && <button className="link" onClick={() => retype(o)}>Make {o.kind === "client" ? "funder" : "client"}</button>}
            {o.people === 0 && o.engagements === 0
              ? <button className="link danger-link" onClick={() => remove(o)}>Delete</button>
              : <span className="muted" title="Companies with people or engagements are kept as the record. Deactivate their people instead.">In use</span>}
          </span>,
        ])}
      />
    </section>
  );
}

function People({ orgs, users }: { orgs: any[]; users: ReturnType<typeof useLoad<any[]>> }) {
  const act = useAction();
  const [orgId, setOrgId] = useState("");
  const [roleF, setRoleF] = useState("");
  const [userQ, setUserQ] = useState("");
  const all = [{ id: "", name: "SCM (our own staff)", kind: "consultancy" }, ...orgs];
  const kind = all.find((o) => String(o.id) === orgId)?.kind ?? "consultancy";
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fm = e.currentTarget;
    const d: any = Object.fromEntries(new FormData(fm).entries());
    if (!d.organisation) delete d.organisation;
    await act.run(() => api("users/", { body: d }).then(() => { fm.reset(); setOrgId(""); users.reload(); }), "Invitation emailed");
  }
  const [editing, setEditing] = useState<any>(null);
  async function saveEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.currentTarget).entries());
    await act.run(() => api(`users/${editing.id}/`, { method: "PATCH", body: d }).then(() => { setEditing(null); users.reload(); }), "User updated");
  }
  const patch = (id: number, body: any) => act.run(() => api(`users/${id}/`, { method: "PATCH", body }).then(users.reload));
  return (
    <section className="card">
      <h2>Users and access</h2>
      <p className="muted">Invite someone and choose their role. They get an emailed link and set their own password. A user is never deleted, so the record of who did what stays whole: deactivate to remove access, reactivate to restore it.</p>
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
      {editing && (
        <form className="grid4 edit-user" onSubmit={saveEdit} key={editing.id}>
          <Field label="Username"><input name="username" defaultValue={editing.username} required /></Field>
          <Field label="Email"><input name="email" type="email" defaultValue={editing.email} /></Field>
          <Field label="First name"><input name="first_name" defaultValue={editing.first_name ?? ""} /></Field>
          <Field label="Last name"><input name="last_name" defaultValue={editing.last_name ?? ""} /></Field>
          <div><button disabled={act.busy}>Save {editing.username}</button> <button type="button" className="link" onClick={() => setEditing(null)}>Cancel</button></div>
        </form>
      )}
      <div className="toolbar">
        <input aria-label="Search people" placeholder="Search by username or email" value={userQ} onChange={(e) => setUserQ(e.target.value)} style={{ maxWidth: 280 }} />
        <label className="sort-by">Role
          <select value={roleF} onChange={(e) => setRoleF(e.target.value)}>
            <option value="">All roles</option>
            {[...new Set((users.data ?? []).map((u) => u.role))].filter(Boolean).map((r: any) => <option key={r} value={r}>{String(r).replace(/_/g, " ").replace(/^./, (c: string) => c.toUpperCase())}</option>)}
          </select>
        </label>
      </div>
      <Table
        head={["Username", "Email", "Organisation", "Role", "Status", ""]}
        rows={(users.data ?? []).filter((u) => (!roleF || u.role === roleF) && (!userQ || `${u.username} ${u.email}`.toLowerCase().includes(userQ.toLowerCase()))).map((u) => [
          <span className="clip" title={u.username}>{u.username}</span>, <span className="clip" title={u.email}>{u.email || "—"}</span>, u.organisation?.name ?? "—", <select aria-label={`Role of ${u.username}`} className="role-pick" value={u.role || ""} onChange={(e) => patch(u.id, { role: e.target.value })}>
            {!u.role && <option value="">No role</option>}
            {(ROLES[u.organisation?.kind ?? "consultancy"] ?? []).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>,
          <span>{u.is_active ? <Badge tone="green">active</Badge> : <Badge tone="red">deactivated</Badge>} {!u.has_password && <Badge tone="amber">invite pending</Badge>}</span>,
          <span>
            <button className="link" onClick={() => setEditing(u)}>Edit</button>{" "}
            <button className="link" onClick={() => patch(u.id, { is_active: !u.is_active })}>{u.is_active ? "Deactivate" : "Reactivate"}</button>{" "}
            {u.email && <button className="link" onClick={() => act.run(() => api(`users/${u.id}/`, { method: "POST" }), "Link emailed")}>{u.has_password ? "Send reset link" : "Resend link"}</button>}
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
