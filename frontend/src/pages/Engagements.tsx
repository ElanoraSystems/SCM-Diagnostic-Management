import { FormEvent, useEffect, useMemo, useState } from "react";

import { api, useLoad, useLookups } from "../api";
import { Icon, IconName } from "../icons";
import { Alert, Badge, EmptyState, Field, FormGroup, PageHeader, Skeleton, Table, ask, can, statusLabel, statusTone, useAction, useCountUp } from "../ui";

const GROUPS: [string, string[]][] = [
  ["all", []],
  ["in progress", ["draft", "submitted", "technical_review", "returned"]],
  ["approved", ["approved"]],
  ["published", ["published"]],
];

function Stat({ label, value, icon, accent }: { label: string; value: number; icon: IconName; accent: string }) {
  const n = useCountUp(value);
  return (
    <div className="stat" style={{ ["--accent" as any]: accent }}>
      <span className="stat-icon"><Icon name={icon} size={20} /></span>
      <small>{label}</small>
      <strong>{n}</strong>
    </div>
  );
}

export default function Engagements() {
  const list = useLoad<any[]>("engagements/");
  const [open, setOpen] = useState(false);
  const [group, setGroup] = useState("all");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("newest");
  const [limit, setLimit] = useState(25);
  const [view, setView] = useState<"cards" | "list">(() => { try { return localStorage.getItem("scm.engView") === "list" ? "list" : "cards"; } catch { return "cards"; } });
  const pickView = (v: "cards" | "list") => { setView(v); try { localStorage.setItem("scm.engView", v); } catch { /* ignore */ } };
  const [hint, setHint] = useState(() => { try { return localStorage.getItem("scm.startHere") !== "off"; } catch { return true; } });
  const all = list.data ?? [];
  const count = (names: string[]) => all.filter((e) => names.includes(e.status)).length;
  const rows = useMemo(() => {
    const names = GROUPS.find(([k]) => k === group)![1];
    const needle = q.trim().toLowerCase();
    const kept = all.filter((e) => (!names.length || names.includes(e.status)) &&
      (!needle || `${e.reference} ${e.name} ${e.client.name}`.toLowerCase().includes(needle)));
    const by: Record<string, (a: any, b: any) => number> = {
      newest: (a, b) => b.id - a.id, oldest: (a, b) => a.id - b.id,
      name: (a, b) => String(a.name).localeCompare(String(b.name)), client: (a, b) => String(a.client.name).localeCompare(String(b.client.name)),
      status: (a, b) => String(a.status).localeCompare(String(b.status)),
    };
    return [...kept].sort(by[sort]);
  }, [all, group, q, sort]);
  const shown = rows.slice(0, limit);
  const canCreate = can("engagement_lead", "assessor");
  const client = can("client_viewer", "client_contributor", "funder_viewer");

  return (
    <>
      <PageHeader
        title="Engagements"
        sub={client ? "Published assessments shared with you." : "Every assessment, from first screen to published report."}
        actions={canCreate && <button onClick={() => setOpen(!open)}><Icon name={open ? "close" : "plus"} size={16} /> {open ? "Close" : "New engagement"}</button>}
      />
      {hint && !client && (
        <section className="card start-here" aria-label="How it works">
          <h2>Getting started</h2>
          <ol className="checklist">
            {([
              ["Gather", "Create an engagement and invite the client's people to answer the questionnaire.", all.length > 0, "Create your first engagement with the button above."],
              ["Assess", "Score the indicators from their answers and the evidence you hold. Changes save by themselves.", count(["submitted", "technical_review", "returned", "approved", "published"]) > 0, "Open an engagement and use the 'Next' card at the top."],
              ["Review", "Clear the readiness checks, send it for review and approve it.", count(["approved", "published"]) > 0, ""],
              ["Report", "Download the report. It is built automatically from the scores.", count(["published"]) > 0 || count(["approved"]) > 0, ""],
            ] as [string, string, boolean, string][]).map(([t, d, done, tip], i, arr) => (
              <li key={t} className={done ? "done" : arr.findIndex((x) => !x[2]) === i ? "now" : ""}>
                <span aria-hidden="true" className="tick">{done ? "✓" : i + 1}</span>
                <div><strong>{t}.</strong> {d}{!done && arr.findIndex((x) => !x[2]) === i && tip ? <em className="muted"> {tip}</em> : null}<span className="sr-only">{done ? " (done)" : ""}</span></div>
              </li>
            ))}
          </ol>
          <p className="muted">Each engagement shows a "Next" card that tells you what to do at every step.</p>
          <button className="secondary" onClick={() => { setHint(false); try { localStorage.setItem("scm.startHere", "off"); } catch { /* ignore */ } }}>Got it, hide this</button>
        </section>
      )}
      {open && <section className="card"><NewEngagement onDone={() => { setOpen(false); list.reload(); }} /></section>}
      <div className="stats">
        <Stat label="Total engagements" value={all.length} icon="clipboard" accent="#305890" />
        <Stat label="In progress" value={count(GROUPS[1][1])} icon="trend" accent="#d9822b" />
        <Stat label="Approved" value={count(["approved"])} icon="check" accent="#1b7a52" />
        <Stat label="Published" value={count(["published"])} icon="shield" accent="#102038" />
      </div>
      <Attention all={all} />
      <section className="card">
        <div className="toolbar">
          <label className="search" aria-label="Search engagements">
            <Icon name="search" size={16} />
            <input placeholder="Search by reference, name or client" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
          <div className="chips" style={{ margin: 0 }}>
            {GROUPS.map(([k]) => (
              <button key={k} className={k === group ? "chip on" : "chip"} onClick={() => setGroup(k)} style={{ textTransform: "capitalize" }}>{k}</button>
            ))}
          </div>
          <span className="view-switch" role="group" aria-label="View">
            <button type="button" className={view === "cards" ? "on" : ""} aria-pressed={view === "cards"} aria-label="Card view" title="Card view" onClick={() => pickView("cards")}><Icon name="grid" size={16} /></button>
            <button type="button" className={view === "list" ? "on" : ""} aria-pressed={view === "list"} aria-label="List view" title="List view" onClick={() => pickView("list")}><Icon name="list" size={16} /></button>
          </span>
          <label className="sort-by">Sort
            <select value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="name">Engagement name</option><option value="client">Client</option><option value="status">Status</option>
            </select>
          </label>
        </div>
        <Alert>{list.error}</Alert>
        {list.loading && !list.data ? <Skeleton lines={5} /> : all.length === 0 ? (
          <EmptyState icon="clipboard" title="No engagements yet" text={canCreate ? "Create your first engagement to start an assessment." : "Nothing has been shared with you yet."}
            action={canCreate && <button onClick={() => setOpen(true)}><Icon name="plus" size={16} /> New engagement</button>} />
        ) : rows.length === 0 ? (
          <EmptyState icon="search" title="No matches" text="Try a different search or filter." />
        ) : view === "cards" ? (
          <div className="eng-grid">
            {shown.map((e) => (
              <a key={e.id} className="eng-card" href={`#/e/${e.id}/${client ? "dashboard" : "workspace"}`}>
                <span className={`ribbon ${statusTone(e.status)}`}>{statusLabel(e.status)}</span>
                <h3>{e.name}</h3>
                <div className="meta-row"><Icon name="clipboard" size={15} /><span className="clip" title={e.client.name}>{e.client.name}</span></div>
                <div className="foot"><span><strong>{e.reference}</strong>Tier {e.tier}</span><span>{e.size_class ? `${e.size_class}${e.size_provisional ? " (provisional)" : ""}` : "Size not set"}</span></div>
              </a>
            ))}
          </div>
        ) : (
          <Table
            head={["Reference", "Engagement", "Client", "Tier", "Size", "Status"]}
            onRow={(i) => (window.location.hash = `/e/${shown[i].id}/${client ? "dashboard" : "workspace"}`)}
            rows={shown.map((e) => [
              <strong className="nowrap">{e.reference}</strong>, <span className="clip" title={e.name}>{e.name}</span>, <span className="clip" title={e.client.name}>{e.client.name}</span>, <span className="nowrap">{`Tier ${e.tier}`}</span>,
              e.size_class ? `${e.size_class}${e.size_provisional ? " (provisional)" : ""}` : "—",
              <Badge tone={statusTone(e.status)}>{statusLabel(e.status)}</Badge>,
            ])}
          />
        )}
        {rows.length > shown.length && (
          <p className="more-row"><span className="muted">Showing {shown.length} of {rows.length}.</span> <button className="secondary" onClick={() => setLimit(limit + 25)}>Show 25 more</button> <button className="link" onClick={() => setLimit(rows.length)}>Show all</button></p>
        )}
      </section>
    </>
  );
}

/** What this person should do next, by role. Hidden when there is nothing waiting. */
function Attention({ all }: { all: any[] }) {
  const who = can("assessor") ? { title: "To score", note: "Engagements open for scoring", names: ["draft", "returned"], tab: "workspace" }
    : can("reviewer") ? { title: "Waiting for your review", note: "Submitted and in technical review", names: ["submitted", "technical_review"], tab: "review" }
    : can("engagement_lead") ? { title: "Needs your decision", note: "Submitted, in review or approved, not yet published", names: ["submitted", "technical_review", "approved"], tab: "review" }
    : can("client_viewer", "client_contributor") ? { title: "Your reports", note: "Published and ready to read", names: ["published"], tab: "dashboard" }
    : null;
  const mine = who ? all.filter((e) => who.names.includes(e.status)) : [];
  if (!who || mine.length === 0) return null;
  return (
    <section className="card attention" aria-label={who.title}>
      <h2>{who.title} <Badge tone="blue">{mine.length}</Badge></h2>
      <p className="muted">{who.note}</p>
      <ul>
        {mine.slice(0, 5).map((e) => (
          <li key={e.id}><a href={`#/e/${e.id}/${who.tab}`}><strong>{e.name}</strong> <span className="muted">{e.client.name} · {e.reference}</span></a></li>
        ))}
      </ul>
    </section>
  );
}

/** Every choice on this form comes from Settings: clients, sectors and segments. The tier is fixed by the method. */
function NewEngagement({ onDone }: { onDone: () => void }) {
  const clients = useLoad<any[]>("clients/");
  const lk = useLookups();
  const act = useAction();
  const [segments, setSegments] = useState<string[]>([]);
  const [clientId, setClientId] = useState("");
  const [sector, setSector] = useState("");
  const [programme, setProgramme] = useState(false);
  const [purpose, setPurpose] = useState("funding");
  const canAddClient = can("engagement_lead", "methodology_admin");
  useEffect(() => { if (!sector && lk.sectors.length) setSector(lk.sectors.find((s) => s.startsWith("Community")) ?? lk.sectors[0]); }, [lk.sectors, sector]);
  useEffect(() => { if (!clientId && clients.data?.length) setClientId(String(clients.data[0].id)); }, [clients.data, clientId]);

  async function addClient() {
    const name = await ask("Add a client company", { message: "The company being assessed. You can add its users later under Settings.", placeholder: "Company name", confirm: "Add client" });
    if (!name) return;
    const created = await act.run(() => api<{ id: number }>("organisations/", { body: { name, kind: "client" } }), "Client added");
    if (created) { await clients.reload(); setClientId(String(created.id)); }
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body: any = Object.fromEntries([...f.entries()].filter(([, v]) => v !== ""));
    body.segments = segments;
    body.tracking_enabled = body.tracking_enabled === "on";
    body.tier = Number(body.tier);
    body.client = Number(clientId);
    body.sector = sector;
    if (programme) { body.edition = "programme"; body.segments = ["PRG"]; body.sector = lk.sectors.find((x) => x.startsWith("Community")) ?? lk.sectors[0]; }
    if ((await act.run(() => api("engagements/", { body }), "Engagement created")) !== undefined) onDone();
  }
  const noClients = clients.data && clients.data.length === 0;
  return (
    <form className="form-grid" onSubmit={submit}>
      <h2 className="span2" style={{ margin: 0 }}>New engagement</h2>
      <FormGroup title="Who and what" hint="Required: a name, the client and the kind of assessment.">
      <Field label="Name"><input name="name" required placeholder="e.g. Acme Recyclers: baseline diagnostic" /></Field>
      <Field label="Client company" hint={noClients ? "No clients yet: add the first one" : undefined}>
        <div className="input-with-action">
          <select value={clientId} onChange={(e) => setClientId(e.target.value)} required>
            {noClients && <option value="">No clients yet</option>}
            {(clients.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {canAddClient && <button type="button" className="secondary" onClick={addClient}><Icon name="plus" size={16} /> Add</button>}
        </div>
      </Field>
      <Field label="Edition" hint="Programme: a funded programme run across several host sites, assessed as one">
        <select value={programme ? "programme" : "enterprise"} onChange={(e) => setProgramme(e.target.value === "programme")}>
          <option value="enterprise">Enterprise: one waste enterprise</option>
          <option value="programme">Programme: multi-site programme</option>
        </select>
      </Field>
      <Field label="Assessment tier" hint="Set by the diagnostic method">
        <select name="tier" defaultValue="2">
          <option value="1">Tier 1: Rapid Screen</option>
          <option value="2">Tier 2: Standard Diagnostic</option>
          <option value="3">Tier 3: Deep-dive</option>
        </select>
      </Field>
      <Field label="Purpose" hint={purpose === "risk" ? "No funding decision, so gates, funding readiness and the funder reports are left out. Scoring, risk and the action plan stay." : "Everything: scoring, risk and the action plan, plus eligibility gates, funding readiness and the funder reports."}>
        <select name="purpose" value={purpose} onChange={(e) => setPurpose(e.target.value)}>
          <option value="funding">Funding decision and risk (full)</option>
          <option value="risk">Risk and maturity only (no funding decision)</option>
        </select>
      </Field>
      {!programme && <Field label="Sector" hint="Decides the size-class limits">
        <select value={sector} onChange={(e) => setSector(e.target.value)} required>
          {lk.sectors.map((s) => <option key={s}>{s}</option>)}
        </select>
      </Field>}
      </FormGroup>
      {!programme && <FormGroup title="Kind of enterprise">
      <div className="span2">
        <Field label="Segments" hint="The kinds of waste enterprise this is. Choose any that apply.">
          <div className="check-grid">
            {lk.segments.map((s) => (
              <label key={s.code} className="check-chip">
                <input type="checkbox" checked={segments.includes(s.code)} onChange={(e) => setSegments(e.target.checked ? [...segments, s.code] : segments.filter((x) => x !== s.code))} />
                <span><strong>{s.code}</strong> {s.name}</span>
              </label>
            ))}
          </div>
        </Field>
      </div>
      </FormGroup>}
      <FormGroup title="Size and funding" optional hint="Can be filled in later; size class is worked out from these.">
      <Field label="Employees (FTE)"><input name="fte" type="number" min="0" /></Field>
      <Field label="Annual turnover (R)"><input name="turnover_zar" type="number" min="0" /></Field>
      {purpose !== "risk" && <Field label="Funding requested (R)"><input name="funding_requested_zar" type="number" min="0" /></Field>}
      <Field label="Scope"><input name="scope" /></Field>
      <label className="inline span2"><input type="checkbox" name="tracking_enabled" /> Also track delivery after the report (development plans, KPIs, baseline, re-assessments, imports). Leave off for advice-only work; you can change it later.</label>
      <Field label="Period start"><input name="period_start" type="date" /></Field>
      <Field label="Period end"><input name="period_end" type="date" /></Field>
      </FormGroup>
      <div className="form-actions span2 sticky-actions">
        <button disabled={act.busy || !clientId}>Create engagement</button>
        <Alert>{act.error}</Alert>
      </div>
    </form>
  );
}
