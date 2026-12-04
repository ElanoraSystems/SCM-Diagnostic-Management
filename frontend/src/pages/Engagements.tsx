import { FormEvent, useState } from "react";

import { api, useLoad } from "../api";
import { Alert, Badge, Field, Table, can, statusTone, useAction } from "../ui";

export default function Engagements() {
  const list = useLoad<any[]>("engagements/");
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState("");
  const rows = (list.data ?? []).filter((e) => !status || e.status === status);
  return (
    <section className="card">
      <div className="row">
        <h1>Engagements</h1>
        <select aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {["draft", "submitted", "technical_review", "returned", "approved", "published"].map((s) => (
            <option key={s} value={s}>{s.replace("_", " ")}</option>
          ))}
        </select>
        {can("engagement_lead", "assessor") && <button onClick={() => setOpen(!open)}>{open ? "Close" : "New engagement"}</button>}
      </div>
      <Alert>{list.error}</Alert>
      {open && <NewEngagement onDone={() => { setOpen(false); list.reload(); }} />}
      <Table
        head={["Reference", "Name", "Client", "Tier", "Size", "Status", ""]}
        rows={rows.map((e) => [
          e.reference, e.name, e.client.name, `Tier ${e.tier}`,
          e.size_class ? `${e.size_class}${e.size_provisional ? " (provisional)" : ""}` : "—",
          <Badge tone={statusTone(e.status)}>{e.status.replace("_", " ")}</Badge>,
          <a href={`#/e/${e.id}/${can("client_viewer", "client_contributor", "funder_viewer") ? "dashboard" : "workspace"}`}>Open</a>,
        ])}
      />
    </section>
  );
}

function NewEngagement({ onDone }: { onDone: () => void }) {
  const clients = useLoad<any[]>("clients/");
  const act = useAction();
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body: any = Object.fromEntries(f.entries());
    body.segments = String(body.segments || "").split(",").map((s) => s.trim()).filter(Boolean);
    body.tier = Number(body.tier);
    body.client = Number(body.client);
    if ((await act.run(() => api("engagements/", { body }))) !== undefined) onDone();
  }
  return (
    <form className="grid2" onSubmit={submit}>
      <Field label="Name"><input name="name" required /></Field>
      <Field label="Client company">
        <select name="client" required>
          {(clients.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </Field>
      <Field label="Tier">
        <select name="tier" defaultValue="2">
          <option value="1">Tier 1 Rapid Screen</option>
          <option value="2">Tier 2 Standard Diagnostic</option>
          <option value="3">Tier 3 Deep-dive</option>
        </select>
      </Field>
      <Field label="Segments" hint="e.g. S2, S4"><input name="segments" /></Field>
      <Field label="Employees (FTE)"><input name="fte" type="number" min="0" /></Field>
      <Field label="Annual turnover (R)"><input name="turnover_zar" type="number" min="0" /></Field>
      <Field label="Funding requested (R)"><input name="funding_requested_zar" type="number" min="0" /></Field>
      <Field label="Period start"><input name="period_start" type="date" /></Field>
      <Field label="Period end"><input name="period_end" type="date" /></Field>
      <Field label="Scope"><input name="scope" /></Field>
      <div><button disabled={act.busy}>Create engagement</button></div>
      <Alert>{act.error}</Alert>
    </form>
  );
}
