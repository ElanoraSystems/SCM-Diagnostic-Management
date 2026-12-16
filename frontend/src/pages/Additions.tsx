import { FormEvent, useState } from "react";

import { api, money, niceDate, round1, useLoad } from "../api";
import { Alert, Badge, Field, FormGroup, Table, ask, can, confirmBox, useAction } from "../ui";

const LEVEL_TONE: Record<string, string> = { Critical: "red", High: "red", Medium: "amber", Low: "green" };
const editableNow = (eng: any) => ["draft", "returned"].includes(eng.status) && can("assessor", "engagement_lead");

/** Could the indicators not yet scored change the verdict? Plus the shape of the scores and any critical gaps resting on Grade C. */
export function Robustness({ calc }: { calc: any }) {
  const sv = calc.sensitivity;
  const pcg: string[] = calc.provisional_critical_gaps ?? [];
  const prof = calc.profile;
  if (!sv && !pcg.length && !prof) return null;
  const maxN = Math.max(1, ...Object.values<number>(prof?.levels ?? { 0: 1 }));
  return (
    <section className="card">
      <h2>How firm is this rating?</h2>
      {sv && sv.meaningful === false ? (
        <p className="muted">{sv.unscored.length} indicators ({round1(Number(sv.weight_share) * 100)}% of the weight) are not yet scored: too many for a what-if test to mean anything. The classification stays suppressed until 80% of the weight is scored.</p>
      ) : sv ? (
        <>
          <Alert tone={sv.holds ? "info" : "amber"}>
            {sv.unscored.length} indicator{sv.unscored.length === 1 ? "" : "s"} ({round1(Number(sv.weight_share) * 100)}% of the weight) not yet scored: {sv.unscored.slice(0, 12).join(", ")}{sv.unscored.length > 12 ? ` and ${sv.unscored.length - 12} more` : ""}.{" "}
            {sv.holds ? `Whatever they turn out to score, the classification stays ${sv.baseline_class}.` : "The classification could change depending on how they score, so treat it as provisional."}
          </Alert>
          <Table head={["If every unscored indicator scored", "Index would be", "Classification"]}
            rows={sv.scenarios.map((x: any) => [`Level ${x.level}`, round1(x.ehi), <Badge tone={x.class === sv.baseline_class ? "grey" : "amber"}>{x.class}</Badge>])} />
          <p className="muted">Arithmetic only: the cap for open critical gaps is a separate rule.</p>
        </>
      ) : <p className="muted">Every applicable indicator is scored, so there is nothing left to test.</p>}
      {pcg.length > 0 && <Alert tone="amber">Critical indicators scored 0 or 1 on Grade C (self-declared) evidence: {pcg.join(", ")}. They do not trigger the cap until Grade A or B evidence confirms them, so get that evidence first.</Alert>}
      {prof && (
        <div className="grid2">
          <div>
            <h3>Scored indicators by maturity level ({prof.scored})</h3>
            {Object.entries<number>(prof.levels).map(([l, n]) => (
              <div key={l} className="bar"><span className="barlabel">Level {l}</span><div className="track"><div className="fill" style={{ width: `${(n / maxN) * 100}%` }} /></div><span className="barvalue">{n}</span></div>
            ))}
          </div>
          <div>
            <h3>Average level by dimension</h3>
            {Object.entries<any>(prof.dimension_means).map(([d, v]) => (
              <div key={d} className="bar"><span className="barlabel">{d}</span><div className="track"><div className="fill" style={{ width: `${(Number(v) / 5) * 100}%` }} /></div><span className="barvalue">{round1(v)}</span></div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

/** What changed since the previous approved assessment (an earlier round for the same enterprise, else an earlier revision). */
/** The index at each approved round, as a small line so direction is visible at a glance. */
function Trend({ points }: { points?: { label: string; ehi: number | null }[] }) {
  const pts = (points ?? []).filter((p) => p.ehi !== null) as { label: string; ehi: number }[];
  if (pts.length < 2) return null;
  const W = 360, H = 100, pad = 24;
  const lo = Math.min(...pts.map((p) => p.ehi)), hi = Math.max(...pts.map((p) => p.ehi));
  const span = hi - lo || 1;
  const x = (i: number) => pad + (i * (W - 2 * pad)) / (pts.length - 1);
  const y = (v: number) => H - pad - ((v - lo) / span) * (H - 2 * pad);
  const desc = `Index over ${pts.length} assessments: ${pts.map((p) => `${p.label} ${round1(p.ehi)}`).join(", ")}.`;
  return (
    <figure className="trend">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={desc}>
        <polyline fill="none" stroke="var(--primary)" strokeWidth="2.5" points={pts.map((p, i) => `${x(i)},${y(p.ehi)}`).join(" ")} />
        {pts.map((p, i) => <g key={i}><circle cx={x(i)} cy={y(p.ehi)} r={i === pts.length - 1 ? 5 : 3.5} fill={i === pts.length - 1 ? "var(--primary)" : "var(--surface)"} stroke="var(--primary)" strokeWidth="2"><title>{`${p.label}: ${round1(p.ehi)}`}</title></circle>
          <text x={x(i)} y={y(p.ehi) - 9} textAnchor="middle" fontSize="11" fill="currentColor">{round1(p.ehi)}</text></g>)}
      </svg>
      <figcaption className="muted">{pts.map((p) => p.label).join(" → ")}</figcaption>
    </figure>
  );
}

export function Movement({ eng }: { eng: any }) {
  const m = useLoad<any>(`engagements/${eng.id}/movement/`);
  const mv = m.data?.movement;
  if (!mv) return null;
  const d = mv.delta;
  return (
    <section className="card">
      <h2>Change since the previous assessment</h2>
      <p className="muted">Compared with {mv.baseline.label.toLowerCase()} ({mv.baseline.reference}), approved {niceDate(mv.baseline.at)}.</p>
      <Trend points={mv.history} />
      <p className="big">{round1(mv.ehi_before)} → {round1(mv.ehi_now)} {d === null ? "" : <Badge tone={d > 0 ? "green" : d < 0 ? "red" : "grey"}>{d > 0 ? "+" : ""}{d}</Badge>}</p>
      <p>{mv.summary.up} improved · {mv.summary.down} fell · {mv.summary.newly_scored} newly scored{mv.summary.grade_changed ? ` · ${mv.summary.grade_changed} changed evidence grade` : ""}</p>
      <Table head={["Business area", "Before", "Now", "Change"]}
        rows={mv.domains.map((x: any) => [x.name, x.before === null ? "—" : round1(x.before), x.now === null ? "—" : round1(x.now),
          x.delta === null ? "—" : <Badge tone={x.delta > 0 ? "green" : x.delta < 0 ? "red" : "grey"}>{x.delta > 0 ? "+" : ""}{x.delta}</Badge>])} />
      {mv.changes.length > 0 && (
        <details><summary>{mv.changes.length} indicators moved</summary>
          <Table head={["Indicator", "Before", "Now", "Movement", "Grade"]}
            rows={mv.changes.map((c: any) => [`${c.code}${c.critical ? " ▲" : ""} ${c.title}`, c.before ?? "—", c.now ?? "—", c.direction, `${c.grade_before || "—"} → ${c.grade_now || "—"}`])} />
        </details>
      )}
    </section>
  );
}

/** Risks the assessors record by hand, rated like the indicator risks (likelihood x impact). */
export function AuthoredRisks({ eng }: { eng: any }) {
  const list = useLoad<any>(`engagements/${eng.id}/authored-risks/`);
  const act = useAction();
  const editable = editableNow(eng);
  const rows: any[] = list.data?.risks ?? [];
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form).entries());
    await act.run(() => api(`engagements/${eng.id}/authored-risks/`, { method: "POST", body: { ...f, likelihood: Number(f.likelihood), impact: Number(f.impact) } }).then(() => { form.reset(); list.reload(); }), "Risk added");
  }
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/authored-risks/${id}/`, { method: "PATCH", body }).then(list.reload), "Saved");
  async function remove(r: any) {
    if (await confirmBox("Delete this risk?", r.title, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/authored-risks/${r.id}/`, { method: "DELETE" }).then(list.reload), "Deleted");
  }
  if (!editable && !rows.length) return null;
  return (
    <section className="card">
      <h2>Risks added by the assessment team</h2>
      <p className="muted">For exposures a maturity score does not show: a legal liability, a missing decision forum, a data-protection breach. Rated likelihood × impact, each 1 to 5.</p>
      <Alert>{list.error}</Alert>
      {editable && (
        <form className="form-grid" onSubmit={add}>
          <Field label="Risk"><input name="title" required maxLength={200} /></Field>
          <Field label="Likelihood (1–5)"><input name="likelihood" type="number" min={1} max={5} defaultValue={3} required /></Field>
          <Field label="Impact (1–5)"><input name="impact" type="number" min={1} max={5} defaultValue={3} required /></Field>
          <Field label="Related indicator" hint="Optional, e.g. D02-G"><input name="indicator_code" /></Field>
          <Field label="Do now (containment)"><input name="containment" /></Field>
          <Field label="Mitigation"><input name="mitigation" /></Field>
          <Field label="Owner"><input name="owner" /></Field>
          <Field label="Due"><input name="due_date" type="date" /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Add risk</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Table empty="No risks added yet."
        head={["Risk", "Rating", "Do now / mitigation", "Owner", "Due", "Status", ""]}
        rows={rows.map((r) => [
          <span><strong>{r.title}</strong>{r.indicator_code ? <small className="muted"> · {r.indicator_code}</small> : null}{r.description ? <div className="muted">{r.description}</div> : null}</span>,
          <Badge tone={LEVEL_TONE[r.level]}>{r.level} · {r.likelihood}×{r.impact}={r.score}</Badge>,
          r.containment || r.mitigation || "—", r.owner || "—",
          r.due_date ? <span>{r.due_date}{r.overdue ? <Badge tone="red">overdue</Badge> : null}</span> : "—",
          editable ? (
            <select aria-label={`Status of ${r.title ?? r.name ?? "this row"}`} value={r.status} onChange={(e) => patch(r.id, { status: e.target.value })}>
              <option value="open">Open</option><option value="mitigating">Being mitigated</option><option value="closed">Closed</option>
            </select>
          ) : r.status,
          editable ? <button className="link" onClick={() => remove(r)}>Delete</button> : "",
        ])} />
    </section>
  );
}

/** Documents or records still needed: from whom, by when, and which indicators they would firm up. */
export function EvidenceRequests({ eng }: { eng: any }) {
  const list = useLoad<any>(`engagements/${eng.id}/evidence-requests/`);
  const act = useAction();
  const editable = editableNow(eng);
  const rows: any[] = list.data?.requests ?? [];
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form).entries());
    const codes = String(f.indicator_codes || "").split(",").map((s) => s.trim()).filter(Boolean);
    await act.run(() => api(`engagements/${eng.id}/evidence-requests/`, { method: "POST", body: { ...f, indicator_codes: codes } }).then(() => { form.reset(); list.reload(); }), "Request added");
  }
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/evidence-requests/${id}/`, { method: "PATCH", body }).then(list.reload), "Saved");
  async function remove(r: any) {
    if (await confirmBox("Delete this request?", r.description, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/evidence-requests/${r.id}/`, { method: "DELETE" }).then(list.reload), "Deleted");
  }
  const open = rows.filter((r) => r.status === "open").length;
  return (
    <section className="card">
      <h2>Evidence still required {open > 0 && <Badge tone="amber">{open} outstanding</Badge>}</h2>
      <p className="muted">What is needed to firm up the rating, who should supply it, and which indicators it would settle. These appear in the report annexure.</p>
      <Alert>{list.error}</Alert>
      {editable && (
        <form className="form-grid" onSubmit={add}>
          <Field label="What is needed"><input name="description" required maxLength={300} /></Field>
          <Field label="From whom"><input name="requested_from" /></Field>
          <Field label="Due"><input name="due_date" type="date" /></Field>
          <Field label="Would settle" hint="Indicator codes, e.g. D03-G, D03-E"><input name="indicator_codes" /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Add request</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Table empty="Nothing outstanding."
        head={["Needed", "From", "Due", "Would settle", "Status", ""]}
        rows={rows.map((r) => [
          r.description, r.requested_from || "—",
          r.due_date ? <span>{r.due_date}{r.overdue ? <Badge tone="red">overdue</Badge> : null}</span> : "—",
          r.indicator_codes.length ? r.indicator_codes.map((c: string) => <Badge key={c} tone={r.unlocks.includes(c) ? "amber" : "grey"}>{c}</Badge>) : "—",
          editable ? (
            <select aria-label={`Status of ${r.title ?? r.name ?? "this row"}`} value={r.status} onChange={(e) => patch(r.id, { status: e.target.value })}>
              <option value="open">Outstanding</option><option value="received">Received</option><option value="waived">Not needed</option>
            </select>
          ) : r.status,
          editable ? <button className="link" onClick={() => remove(r)}>Delete</button> : "",
        ])} />
    </section>
  );
}


const AUTH_LABEL: Record<string, string> = { not_started: "Not started", applied: "Applied", granted: "Granted", not_required: "Not required", unknown: "Not documented", refused: "Refused", expired: "Expired" };
const ACTIVITY_LABEL: Record<string, string> = { planned: "Planned", equipped: "Equipped", trading: "Trading", paused: "Paused", closed: "Closed" };

/** Programme Edition: every host site, what it is authorised to do, whether it is trading and what blocks it. */
export function ProgrammeSites({ eng }: { eng: any }) {
  const list = useLoad<any>(`engagements/${eng.id}/programme-sites/`);
  const act = useAction();
  const editable = editableNow(eng);
  const rows: any[] = list.data?.sites ?? [];
  const ro = list.data?.rollup;
  const barrierOptions: any[] = list.data?.barrier_options ?? [];
  const auths: any[] = list.data?.authorisations ?? [];
  const linkable: any[] = list.data?.linkable ?? [];
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    const body: any = Object.fromEntries([...fd.entries()].filter(([k, v]) => v !== "" && k !== "enterprise" && !k.startsWith("auth:") && k !== "barriers" && k !== "inspected"));
    body.authorisations = Object.fromEntries(auths.map((a) => [a.code, { status: fd.get(`auth:${a.code}`) || "not_started" }]));
    body.barriers = fd.getAll("barriers");
    body.inspected = fd.get("inspected") === "on";
    if (body.distance_to_buyer_km !== undefined) body.distance_to_buyer_km = Number(body.distance_to_buyer_km);
    if (fd.get("enterprise")) body.enterprise = Number(fd.get("enterprise"));
    await act.run(() => api(`engagements/${eng.id}/programme-sites/`, { method: "POST", body }).then(() => { form.reset(); list.reload(); }), "Site added");
  }
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/programme-sites/${id}/`, { method: "PATCH", body }).then(list.reload), "Saved");
  async function remove(r: any) {
    if (await confirmBox("Delete this site?", r.name, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/programme-sites/${r.id}/`, { method: "DELETE" }).then(list.reload), "Deleted");
  }
  return (
    <section className="card">
      <h2>Programme sites</h2>
      <p className="muted">One row per host site. The roll-up below goes into the programme report.</p>
      <Alert>{list.error}</Alert>
      {ro && (
        <>
          <p><strong>{ro.total}</strong> sites · <strong>{ro.equipped}</strong> equipped · <strong>{ro.trading}</strong> trading · <strong>{ro.authorised}</strong> fully authorised · <strong>{ro.inspected}</strong> inspected</p>
          {ro.trading_without_authorisation.length > 0 && <Alert tone="amber">Trading without every authorisation: {ro.trading_without_authorisation.join(", ")}.</Alert>}
          {ro.barriers.length > 0 && <Table head={["Barrier", "Sites affected"]} rows={ro.barriers.map((b: any) => [b.label, b.sites])} />}
          <Table head={["District", "Sites", "Fully authorised", "Trading"]} rows={ro.districts.map((d: any) => [d.district, d.sites, d.authorised, d.trading])} />
        </>
      )}
      {editable && (
        <form className="form-grid" onSubmit={add}>
          <FormGroup title="The site">
          <Field label="Site"><input name="name" required maxLength={200} /></Field>
          <Field label="District"><input name="district" /></Field>
          <Field label="Municipality"><input name="municipality" /></Field>
          <Field label="Host site"><input name="host_site" /></Field>
          </FormGroup>
          <FormGroup title="Authorisations and activity" hint="Where the site stands today. Leave at the defaults if not yet known.">
          {auths.map((a) => (
            <Field key={a.code} label={`${a.label} authorisation`}>
              <select name={`auth:${a.code}`} defaultValue="not_started">{Object.entries(AUTH_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </Field>
          ))}
          <Field label="Activity"><select name="activity" defaultValue="planned">{Object.entries(ACTIVITY_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          </FormGroup>
          <FormGroup title="Links and barriers" optional>
          <Field label="Distance to buyer (km)"><input name="distance_to_buyer_km" type="number" min={0} /></Field>
          <Field label="Enterprise assessment of this business">
            <select name="enterprise" defaultValue=""><option value="">None linked</option>{linkable.filter((l) => !l.linked).map((l) => <option key={l.id} value={l.id}>{l.name} ({l.reference})</option>)}</select>
          </Field>
          <div className="span2 check-grid">
            {barrierOptions.map((b) => <label key={b.code} className="check-chip"><input type="checkbox" name="barriers" value={b.code} /> <span>{b.label}</span></label>)}
          </div>
          <label className="inline span2"><input type="checkbox" name="inspected" /> Inspected by the assessment team</label>
          </FormGroup>
          <div className="form-actions span2"><button disabled={act.busy}>Add site</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Table empty="No sites registered yet." hint="Add a site with the form above; it then feeds the map and the report."
        head={["Site", "District", "Activity", "Authorisations", "Barriers", "Enterprise assessment", "Inspected", ""]}
        rows={rows.map((r) => [
          <strong>{r.name}</strong>, r.district || "—",
          editable ? <select aria-label={`Activity at ${r.name}`} value={r.activity} onChange={(e) => patch(r.id, { activity: e.target.value })}>{Object.entries(ACTIVITY_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select> : ACTIVITY_LABEL[r.activity],
          <span>{auths.map((a) => <div key={a.code}><small className="muted">{a.label}: </small>{AUTH_LABEL[r.authorisations?.[a.code]?.status ?? "not_started"]}</div>)}</span>,
          r.barriers.length ? r.barriers.map((c: string) => <Badge key={c} tone="amber">{barrierOptions.find((b) => b.code === c)?.label ?? c}</Badge>) : "—",
          <span>
            {editable ? <select aria-label={`Enterprise assessment for ${r.name}`} value={r.enterprise?.id ?? ""} onChange={(e) => patch(r.id, { enterprise: e.target.value ? Number(e.target.value) : null })}>
              <option value="">None linked</option>{linkable.filter((l) => !l.linked || l.id === r.enterprise?.id).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select> : (r.enterprise ? r.enterprise.name : "—")}
            {r.enterprise && <div><small>{r.enterprise.headline ?? (r.enterprise.approved === false ? "Assessment not yet approved" : "No classification yet")}{r.enterprise.ehi != null ? ` · EHI ${r.enterprise.ehi}` : ""}</small>{r.enterprise.name_mismatch && <Badge tone="amber">Name differs: confirm</Badge>}</div>}
          </span>,
          editable ? <input aria-label={`${r.name} inspected`} type="checkbox" checked={r.inspected} onChange={(e) => patch(r.id, { inspected: e.target.checked })} /> : (r.inspected ? "Yes" : "No"),
          editable ? <button className="link" onClick={() => remove(r)}>Delete</button> : "",
        ])} />
    </section>
  );
}

const GOV_TITLES: Record<string, [string, string]> = {
  design_risk: ["Design risks against the evidence", "Each risk the programme design foresaw, the mitigation it promised, and what the evidence now shows."],
  deliverable: ["Planned deliverables", "What the programme design said would be produced, and whether evidence of it has been supplied."],
  cadence: ["Governance cadence", "The rhythm of oversight: how often, which forum, what happens."],
  decision: ["Decisions for the client", "Printed as a decision sheet in the report. The outcome and date are recorded when taken."],
  stakeholder: ["Stakeholders and responsibilities", "Who has a part in the work, and their role for each action: R does it, A answers for it (exactly one per action), C is consulted, I is informed."],
};

/** The governance pack: design versus evidence, deliverables, cadence and the decision sheet. */
export function Governance({ eng }: { eng: any }) {
  const list = useLoad<any>(`engagements/${eng.id}/governance/`);
  const act = useAction();
  const editable = editableNow(eng);
  const [kind, setKind] = useState("design_risk");
  const statuses: Record<string, any[]> = list.data?.statuses ?? {};
  const ivs = useLoad<any[]>(`engagements/${eng.id}/interventions/`);
  const approved = (ivs.data ?? []).filter((i) => i.status === "approved" || i.status === "done");
  const roles: any[] = list.data?.roles ?? [];
  async function addResp(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    const st = (list.data?.stakeholder ?? []).find((x: any) => String(x.id) === fd.get("who"));
    if (!st) return;
    const pick = String(fd.get("action") ?? "");
    const iv = approved.find((i) => i.action === pick);
    const entry: any = { action: pick, role: fd.get("role") };
    if (iv) entry.intervention = iv.id;
    await act.run(() => api(`engagements/${eng.id}/governance/${st.id}/`, { method: "PATCH", body: { responsibilities: [...(st.responsibilities ?? []).filter((r: any) => r.action !== pick), entry] } }).then(() => { form.reset(); list.reload(); }), "Responsibility saved");
  }
  async function dropResp(st: any, action: string) {
    await act.run(() => api(`engagements/${eng.id}/governance/${st.id}/`, { method: "PATCH", body: { responsibilities: st.responsibilities.filter((r: any) => r.action !== action) } }).then(list.reload), "Removed");
  }
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries([...new FormData(form).entries()].filter(([, v]) => v !== ""));
    await act.run(() => api(`engagements/${eng.id}/governance/`, { method: "POST", body: { ...f, kind } }).then(() => { form.reset(); list.reload(); }), "Added");
  }
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/governance/${id}/`, { method: "PATCH", body }).then(list.reload), "Saved");
  async function remove(r: any) {
    if (await confirmBox("Delete this item?", r.title, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/governance/${r.id}/`, { method: "DELETE" }).then(list.reload), "Deleted");
  }
  const labels: Record<string, [string, string, string]> = {
    design_risk: ["Risk", "Planned rating (e.g. High)", "Mitigation promised"],
    deliverable: ["Deliverable", "Reference", "What it should contain"],
    cadence: ["Activity", "How often (e.g. Monthly)", "Detail"],
    decision: ["Decision", "Links to (indicators or gates)", "What it commits"],
    stakeholder: ["Stakeholder", "Type (e.g. Municipality)", "Why they matter"],
  };
  const l = labels[kind];
  return (
    <section className="card">
      <h2>Governance pack</h2>
      <p className="muted">Goes into the full report as one section. Items stay in the order they were added.</p>
      <Alert>{list.error}</Alert>
      {editable && (
        <form className="form-grid" onSubmit={add}>
          <Field label="Add a"><select value={kind} onChange={(e) => setKind(e.target.value)}>{(list.data?.kinds ?? []).map((k: any) => <option key={k.code} value={k.code}>{k.label}</option>)}</select></Field>
          <Field label={l[0]}><input name="title" required maxLength={300} /></Field>
          <Field label={l[1]}><input name="reference" maxLength={80} /></Field>
          <Field label={l[2]}><input name="detail" /></Field>
          {kind === "design_risk" || kind === "deliverable" ? <Field label="What the evidence shows"><input name="evidence_note" /></Field> : null}
          {kind === "cadence" || kind === "stakeholder" ? <Field label={kind === "cadence" ? "Forum or owner" : "Our contact"}><input name="owner" /></Field> : null}
          {kind === "stakeholder" ? <Field label="Their position or commitment"><input name="evidence_note" /></Field> : null}
          {kind === "decision" ? <Field label="Due"><input name="due_date" type="date" /></Field> : null}
          <div className="form-actions span2"><button disabled={act.busy}>Add</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      {editable && (list.data?.stakeholder ?? []).length > 0 && (
        <form className="form-grid" onSubmit={addResp}>
          <Field label="Give a stakeholder a role"><select name="who" required>{(list.data?.stakeholder ?? []).map((x: any) => <option key={x.id} value={x.id}>{x.title}</option>)}</select></Field>
          <Field label="For this action" hint="Pick an approved intervention or type your own"><input name="action" list="gov-actions" required maxLength={300} /></Field>
          <datalist id="gov-actions">{approved.map((i) => <option key={i.id} value={i.action} />)}</datalist>
          <Field label="Role"><select name="role" defaultValue="R">{roles.map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}</select></Field>
          <div className="form-actions"><button disabled={act.busy}>Save role</button></div>
        </form>
      )}
      {(list.data?.responsibility_gaps ?? []).map((g: any) => <Alert key={g.action} tone="amber">{g.action}: {g.problem.toLowerCase()}{g.accountable.length ? ` (${g.accountable.join(", ")})` : ""}.</Alert>)}
      {Object.keys(GOV_TITLES).map((k) => {
        const rows: any[] = list.data?.[k] ?? [];
        const sm = list.data?.summary?.[k];
        return (
          <div key={k}>
            <h3>{GOV_TITLES[k][0]} {sm?.total ? <Badge tone="grey">{sm.settled} of {sm.total} settled</Badge> : null}</h3>
            <p className="muted">{GOV_TITLES[k][1]}</p>
            <Table empty="Nothing recorded yet."
              head={["Item", k === "cadence" ? "How often · forum" : k === "decision" ? "Links to" : k === "stakeholder" ? "Type" : "Rating", k === "stakeholder" ? "Responsible for" : "Detail", k === "stakeholder" ? "Position" : "Evidence", "Status", ""]}
              rows={rows.map((r) => [
                <strong>{r.title}</strong>,
                k === "cadence" ? [r.reference, r.owner].filter(Boolean).join(" · ") || "—" : r.reference || "—",
                k === "stakeholder" ? <span>{r.detail || ""}{(r.responsibilities ?? []).map((x: any) => <div key={x.action}><Badge tone="grey">{x.role}</Badge> {x.action}{editable && <button className="link" aria-label={`Remove ${x.action} from ${r.title}`} onClick={() => dropResp(r, x.action)}> remove</button>}</div>)}</span> : r.detail || "—", r.evidence_note || "—",
                editable ? (
                  <select aria-label={`Status of ${r.title ?? r.name ?? "this row"}`} value={r.status} onChange={(e) => patch(r.id, { status: e.target.value })}>
                    {(statuses[k] ?? []).map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
                  </select>
                ) : <span>{r.status_label}{r.overdue ? <Badge tone="red">overdue</Badge> : null}</span>,
                editable ? <button className="link" onClick={() => remove(r)}>Delete</button> : "",
              ])} />
          </div>
        );
      })}
    </section>
  );
}

/** Roadmap and recovery trajectory: the projected index after each tranche of work, dated windows, checkpoints and targets. */
export function Roadmap({ eng }: { eng: any }) {
  const rm = useLoad<any>(`engagements/${eng.id}/roadmap/`);
  const act = useAction();
  const editable = editableNow(eng);
  const d = rm.data;
  const cps: any[] = d?.checkpoints ?? [];
  const steps: any[] = (d?.scenarios ?? []).filter((x: any) => x.available);
  const post = (path: string, body: any, ok: string, form?: HTMLFormElement) =>
    act.run(() => api(`engagements/${eng.id}/roadmap/${path}`, { method: "POST", body }).then(() => { form?.reset(); rm.reload(); }), ok);
  const patch = (path: string, body: any) => act.run(() => api(`engagements/${eng.id}/roadmap/${path}`, { method: "PATCH", body }).then(rm.reload), "Saved");
  async function del(path: string, what: string) {
    if (await confirmBox("Delete this?", what, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/roadmap/${path}`, { method: "DELETE" }).then(rm.reload), "Deleted");
  }
  function addCheckpoint(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    post("checkpoints/", Object.fromEntries([...new FormData(e.currentTarget).entries()].filter(([, v]) => v !== "")), "Checkpoint added", e.currentTarget);
  }
  const [kind, setKind] = useState("measure");
  const all: any[] = d?.measures ?? [];
  const grad = all.filter((m) => m.kind === "graduation");
  const stages = all.filter((m) => m.kind === "funnel");
  function addMeasure(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const body: any = { name: fd.get("name"), baseline: fd.get("baseline"), kind };
    if (kind === "measure") body.targets = Object.fromEntries(cps.map((c) => [String(c.id), String(fd.get(`t:${c.id}`) ?? "")]).filter(([, v]) => v));
    if (kind === "graduation") body.criterion = fd.get("criterion");
    if (kind === "funnel") { body.count = fd.get("count") === "" ? null : Number(fd.get("count")); if (fd.get("goal") !== "") body.goal = Number(fd.get("goal")); body.nested = fd.get("nested") === "on"; }
    post("measures/", body, "Added", e.currentTarget);
  }
  return (
    <section className="card">
      <h2>Roadmap and recovery trajectory</h2>
      <p className="muted">Projections assume each approved intervention reaches its stated target. They are what-ifs on the same basis as the index, not forecasts. Set start and due dates on the interventions themselves.</p>
      <Alert>{rm.error}</Alert>
      {steps.length >= 2 ? (
        <>
          <Table head={["Scenario", "Index", "Classification", "Change"]}
            rows={steps.map((x) => [x.label, round1(x.ehi), <Badge tone="grey">{x.class}</Badge>, x.delta ? `${x.delta > 0 ? "+" : ""}${x.delta}` : "—"])} />
          {d.next_band && <p className="muted">Next band: <strong>{d.next_band.name}</strong> from {d.next_band.lower}. {d.next_band.levels_needed ? `Needs roughly ${d.next_band.levels_needed} further maturity levels.` : "Not reachable by raising scored indicators alone."}</p>}
        </>
      ) : <p className="muted">The trajectory appears once the assessment is scored and interventions are approved.</p>}

      <h3>Dated windows</h3>
      <Table empty="No approved interventions yet."
        head={["Indicator", "Action", "Priority", "Start", "Due", "Owner"]}
        rows={(d?.windows ?? []).map((w: any) => [w.indicator || "—", <span>{w.action}{w.containment ? <Badge tone="red">containment</Badge> : null}</span>, w.priority || "—", w.start || "—", w.due || <Badge tone="amber">no date</Badge>, w.owner || "—"])} />

      <h3>Checkpoints</h3>
      {editable && (
        <form className="form-grid" onSubmit={addCheckpoint}>
          <Field label="Checkpoint"><input name="title" required maxLength={200} placeholder="e.g. Stage 2 gate" /></Field>
          <Field label="Date"><input name="date" type="date" required /></Field>
          <Field label="Note"><input name="note" maxLength={300} /></Field>
          <div className="form-actions"><button disabled={act.busy}>Add checkpoint</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Table empty="No checkpoints yet."
        head={["Checkpoint", "Date", "Interventions due by then", "Projected index", ""]}
        rows={cps.map((c) => [<span><strong>{c.title}</strong>{c.note ? <small className="muted"> · {c.note}</small> : null}</span>, c.date, c.interventions,
          c.projected ? `${round1(c.projected.ehi)} (${c.projected.class})` : "—",
          editable ? <button className="link" onClick={() => del(`checkpoints/${c.id}/`, c.title)}>Delete</button> : ""])} />

      <h3>Measures, graduation criteria and activation stages</h3>
      {editable && (
        <form className="form-grid" onSubmit={addMeasure}>
          <Field label="Kind"><select value={kind} onChange={(e) => setKind(e.target.value)}><option value="measure">Target by checkpoint</option><option value="graduation">Graduation criterion</option><option value="funnel">Activation stage</option></select></Field>
          <Field label={kind === "funnel" ? "Stage" : "Measure"}><input name="name" required maxLength={200} placeholder={kind === "graduation" ? "e.g. Cash flow" : kind === "funnel" ? "e.g. Buyers engaged" : "e.g. Sites fully authorised"} /></Field>
          <Field label={kind === "graduation" ? "Position today" : "Today"}><input name="baseline" maxLength={200} /></Field>
          {kind === "graduation" && <Field label="What must be true" hint="e.g. Three consecutive months of positive cash flow"><input name="criterion" required maxLength={300} /></Field>}
          {kind === "funnel" && <>
            <Field label="Count now"><input name="count" type="number" min={0} required /></Field>
            <Field label="Goal"><input name="goal" type="number" min={0} /></Field>
            <label className="inline span2"><input type="checkbox" name="nested" /> Counted out of the stage before it (leave off if these are separate measures)</label>
          </>}
          {kind === "measure" && cps.map((c) => <Field key={c.id} label={c.title}><input name={`t:${c.id}`} maxLength={200} /></Field>)}
          <div className="form-actions span2"><button disabled={act.busy}>Add</button></div>
        </form>
      )}
      <Table empty="No measures yet."
        head={["Measure", "Today", ...cps.map((c) => c.title), ""]}
        rows={all.filter((m) => m.kind === "measure").map((m: any) => [<strong>{m.name}</strong>, m.baseline || "—", ...cps.map((c) => m.targets?.[String(c.id)] || "—"),
          editable ? <button className="link" onClick={() => del(`measures/${m.id}/`, m.name)}>Delete</button> : ""])} />
      {grad.length > 0 && (
        <>
          <h3>Graduation criteria</h3>
          <p className="muted">{grad.filter((m) => m.met).length} of {grad.length} met. Support is withdrawn only when every criterion is met.</p>
          <Table head={["Criterion", "Position today", "Met", ""]}
            rows={grad.map((m) => [<span><strong>{m.name}</strong><div><small>{m.criterion}</small></div></span>, m.baseline || "—",
              <label className="inline"><input type="checkbox" aria-label={`${m.name} met`} checked={m.met} disabled={!editable} onChange={(e) => patch(`measures/${m.id}/`, { met: e.target.checked })} /> {m.met ? `Met${m.met_on ? " " + m.met_on : ""}` : "Not yet"}</label>,
              editable ? <button className="link" onClick={() => del(`measures/${m.id}/`, m.name)}>Delete</button> : ""])} />
        </>
      )}
      {stages.length > 0 && (
        <>
          <h3>Activation stages</h3>
          <Table head={["Stage", "Now", "Goal", "Conversion", ""]}
            rows={stages.map((m, i) => [<strong>{m.name}</strong>,
              editable ? <input type="number" min={0} defaultValue={m.count ?? 0} aria-label={`${m.name} count`} onBlur={(e) => Number(e.target.value) !== m.count && patch(`measures/${m.id}/`, { count: Number(e.target.value) })} /> : m.count,
              m.goal ?? "—", m.nested && i > 0 && stages[i - 1].count ? `${Math.round((m.count / stages[i - 1].count) * 100)}% of the stage before` : "—",
              editable ? <button className="link" onClick={() => del(`measures/${m.id}/`, m.name)}>Delete</button> : ""])} />
        </>
      )}
    </section>
  );
}

const TRAJ_LABEL: Record<string, string> = { progressed: "Progressed", no_movement: "No movement", regressed: "Regressed", unknown: "First reading" };
const TRAJ_TONE: Record<string, string> = { progressed: "green", no_movement: "grey", regressed: "red", unknown: "grey" };

/** Per-site compliance tracker: each site's own authorisations, what gates the next step, and how it has moved between readings. */
export function ComplianceTracker({ eng }: { eng: any }) {
  const q = useLoad<any>(`engagements/${eng.id}/compliance/`);
  const act = useAction();
  const editable = editableNow(eng);
  const [open, setOpen] = useState<number | null>(null);
  const hist = useLoad<any>(open ? `engagements/${eng.id}/programme-sites/${open}/history/` : null, [open]);
  const t = q.data?.tracker;
  const states: any[] = q.data?.authorisation_states ?? [];
  const barriers: any[] = q.data?.barrier_options ?? [];
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/programme-sites/${id}/`, { method: "PATCH", body }).then(() => { q.reload(); if (open === id) hist.reload(); }), "Saved");
  async function logUpdate(r: any) {
    const note = await ask(`Log an update for ${r.name}`, { message: "What changed, or what the latest evidence shows. Today's position is recorded as a dated reading.", placeholder: "e.g. SAPS inspected; permit printed but not released", confirm: "Log update" });
    if (note) patch(r.id, { update_note: note });
  }
  if (q.data && !t) return <section className="card"><h2>Site compliance tracker</h2><p className="muted">The tracker belongs to Programme Edition assessments.</p></section>;
  return (
    <section className="card">
      <h2>Site compliance tracker</h2>
      <p className="muted">Each change of status, blocker or activity is stored as a dated reading, so movement between readings is measured, never overwritten. Add sites on the Sites tab.</p>
      <Alert>{q.error || act.error}</Alert>
      {t && (
        <>
          <p>{Object.entries<number>(t.trajectory).map(([k, n]) => <Badge key={k} tone={TRAJ_TONE[k]}>{TRAJ_LABEL[k]}: {n}</Badge>)}</p>
          {t.operating_unauthorised.length > 0 && <Alert tone="amber">Trading without every authorisation: {t.operating_unauthorised.join(", ")}.</Alert>}
          {t.stuck.length > 0 && <Alert tone="amber">Blocked {t.stuck_days}+ days on the same blocker: {t.stuck.join(", ")}.</Alert>}
          {t.expiring.length > 0 && <Alert tone="amber">Expired or expiring within 90 days: {t.expiring.map((e: any) => `${e.site} (${e.label}, ${e.expires})`).join("; ")}.</Alert>}
          <div className="scroll"><Table empty="No sites registered yet."
            head={["Site", ...t.authorisations.map((a: any) => a.label), "Gating issue", "Primary blocker", "Movement", "Next step", ""]}
            rows={t.rows.map((r: any) => [
              <span><strong>{r.name}</strong>{r.district ? <small className="muted"> · {r.district}</small> : null}</span>,
              ...t.authorisations.map((a: any) => editable ? (
                <select aria-label={`${a.label} authorisation at ${r.name}`} style={{ minWidth: 130 }} value={r.authorisations[a.code].status} onChange={(e) => patch(r.id, { authorisations: { [a.code]: { status: e.target.value } } })}>
                  {states.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
                </select>
              ) : (states.find((o) => o.code === r.authorisations[a.code].status)?.label ?? "—")),
              editable ? <input style={{ minWidth: 160 }} defaultValue={r.gating_issue} onBlur={(e) => e.target.value !== r.gating_issue && patch(r.id, { gating_issue: e.target.value })} /> : (r.gating_issue || "—"),
              editable ? (
                <select aria-label={`Main barrier at ${r.name}`} style={{ minWidth: 170 }} value={r.primary_blocker} onChange={(e) => patch(r.id, { primary_blocker: e.target.value })}>
                  <option value="">None</option>{barriers.map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}
                </select>
              ) : (r.primary_blocker_label || "—"),
              <span><Badge tone={TRAJ_TONE[r.trajectory]}>{TRAJ_LABEL[r.trajectory]}</Badge>{r.stuck ? <Badge tone="red">stuck {r.days_in_blocker} d</Badge> : null}</span>,
              r.next_step || "—",
              <span className="cell-actions">
                {editable && <button className="link" onClick={() => logUpdate(r)}>Log update</button>}
                <button className="link" onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? "Hide history" : `History (${r.readings})`}</button>
              </span>,
            ])} /></div>
          {open && (
            <Table empty="No readings yet." head={["Date", "Activity", "Blocker", "Authorisations", "Note"]}
              rows={(hist.data?.events ?? []).map((e: any) => [e.on, ACTIVITY_LABEL[e.snapshot.activity] ?? e.snapshot.activity, barriers.find((b) => b.code === e.snapshot.blocker)?.label || "—",
                Object.entries<string>(e.snapshot.authorisations ?? {}).map(([k, v]) => `${t.authorisations.find((a: any) => a.code === k)?.label ?? k}: ${states.find((o) => o.code === v)?.label ?? v}`).join(", "), e.note || "—"])} />
          )}
        </>
      )}
    </section>
  );
}

export const rand = money;

/** The proposed support envelope: budgets on the recommended actions, grouped by funding line. Reloads when `stamp` changes. */
export function SupportEnvelope({ eng, stamp }: { eng: any; stamp: string }) {
  const q = useLoad<any>(`engagements/${eng.id}/envelope/`, [stamp]);
  const e = q.data;
  if (!e || !e.priced) return <p className="muted">No action carries a budget yet. Add one under each action to build the support envelope.</p>;
  return (
    <div className="card tight">
      <h3>Proposed support envelope</h3>
      <p className="muted">A proposal for the funder to approve, not a cash grant. Budgets are planning figures until quotations are obtained. Rejected actions are left out.</p>
      <span className="badges">
        <Badge tone="blue">Total: {rand(e.total)}</Badge><Badge tone="green">Approved: {rand(e.approved)}</Badge><Badge tone="amber">Proposed: {rand(e.proposed)}</Badge>
        <Badge tone="neutral">Released against evidence: {rand(e.conditional)}</Badge>{e.unpriced ? <Badge tone="amber">{e.unpriced} without a budget</Badge> : null}
      </span>
      {e.requested != null && <p>The client asked for {rand(e.requested)}; the envelope is {rand(Math.abs(Number(e.against_request)))} {Number(e.against_request) > 0 ? "above" : Number(e.against_request) < 0 ? "below" : "equal to"} the request.</p>}
      <Table head={["Funding line", "Actions", "Amount", "Released against evidence"]} rows={e.lines.map((r: any) => [r.line, r.actions, rand(r.amount), Number(r.conditional) ? rand(r.conditional) : "No condition"])} />
    </div>
  );
}

/** Spend and unit costs: money by phase and category, the counts it is divided by, and how far the figures can be trusted. */
export function Spend({ eng }: { eng: any }) {
  const q = useLoad<any>(`engagements/${eng.id}/spend/`);
  const act = useAction();
  const editable = editableNow(eng);
  const [cur, setCur] = useState("ZAR");
  const sm = q.data?.summary;
  const lines: any[] = q.data?.lines ?? [];
  const bases: any[] = q.data?.bases ?? [];
  async function addLine(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    const body: any = Object.fromEntries([...fd.entries()].filter(([, v]) => v !== ""));
    body.verified = fd.get("verified") === "on";
    body.assumed = fd.get("assumed") === "on";
    await act.run(() => api(`engagements/${eng.id}/spend/lines/`, { method: "POST", body }).then(() => { form.reset(); setCur("ZAR"); q.reload(); }), "Line added");
  }
  async function addBasis(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const body: any = Object.fromEntries([...new FormData(form).entries()].filter(([, v]) => v !== ""));
    body.count = Number(body.count);
    await act.run(() => api(`engagements/${eng.id}/spend/bases/`, { method: "POST", body }).then(() => { form.reset(); q.reload(); }), "Count added");
  }
  const patch = (id: number, body: any) => act.run(() => api(`engagements/${eng.id}/spend/lines/${id}/`, { method: "PATCH", body }).then(q.reload), "Saved");
  async function del(path: string, what: string) {
    if (await confirmBox("Delete this?", what, "Delete", true)) await act.run(() => api(`engagements/${eng.id}/spend/${path}`, { method: "DELETE" }).then(q.reload), "Deleted");
  }
  return (
    <section className="card">
      <h2>Spend and unit costs</h2>
      <p className="muted">Enter money as it appears in the source documents. Foreign amounts are converted at the rate you record on the line. Unit costs divide by the counts below{eng.edition === "programme" ? " and by the site register" : ""}.</p>
      <Alert>{q.error}</Alert>
      {sm && (
        <>
          <p>{["budget", "spent", "committed", "uncommitted"].filter((k) => Number(sm.phase[k])).map((k) => <Badge key={k} tone="grey">{k}: {rand(sm.phase[k])}</Badge>)}{sm.burn_rate != null && <Badge tone="blue">{sm.burn_rate}% of budget spent</Badge>}</p>
          {sm.shares.length > 0 && <Table head={["Spent by category", "Amount", "Share"]} rows={sm.shares.map((x: any) => [x.category, rand(x.amount), x.share != null ? `${x.share}%` : "—"])} />}
          {sm.unit_costs.length > 0 && (
            <Table head={["Per ...", ...sm.numerators, "Count", "Count from"]}
              rows={sm.unit_costs.map((u: any) => [<span>{u.basis}{u.small ? <Badge tone="amber">small base</Badge> : null}</span>, ...sm.numerators.map((n: string) => (u.costs[n] ? rand(u.costs[n]) : "—")), u.count, u.source || "Not stated"])} />
          )}
          {Number(sm.quality.unverified_spent) > 0 && <Alert tone="amber">{rand(sm.quality.unverified_spent)} of the spend is not yet backed by records you have seen.</Alert>}
          {Number(sm.quality.assumed_spent) > 0 && <Alert tone="amber">{rand(sm.quality.assumed_spent)} rests on an assumed split.</Alert>}
        </>
      )}
      {editable && (
        <form className="form-grid" onSubmit={addLine}>
          <Field label="Phase"><select name="phase" defaultValue="spent">{(q.data?.phases ?? []).map((p: any) => <option key={p.code} value={p.code}>{p.label}</option>)}</select></Field>
          <Field label="Category" hint="e.g. Activity, Indirect, M&E, Contingency"><input name="category" maxLength={80} list="spend-cats" /></Field>
          <datalist id="spend-cats"><option value="Activity" /><option value="Indirect" /><option value="M&E and support" /><option value="Management fee" /><option value="Contingency" /></datalist>
          <Field label="What"><input name="description" required maxLength={300} /></Field>
          <Field label="Currency"><select name="currency" value={cur} onChange={(e) => setCur(e.target.value)}>{(q.data?.currencies ?? []).map((c: any) => <option key={c.code} value={c.code}>{c.label}</option>)}</select></Field>
          <Field label="Amount"><input name="amount_original" type="number" step="0.01" min="0" required /></Field>
          {cur !== "ZAR" && <Field label="Rand per unit" hint="The rate used, with its date in the note"><input name="fx_rate" type="number" step="0.0001" min="0" required /></Field>}
          <Field label="Source document"><input name="source" maxLength={300} /></Field>
          <Field label="Note"><input name="note" maxLength={300} /></Field>
          <label className="inline"><input type="checkbox" name="verified" /> Backed by disbursement or bank records I have seen</label>
          <label className="inline"><input type="checkbox" name="assumed" /> An assumed split, not a recorded amount</label>
          <div className="form-actions span2"><button disabled={act.busy}>Add line</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Table empty="No spend recorded yet."
        head={["Phase", "Category", "What", "Amount", "Rand", "Source", "Checks", ""]}
        rows={lines.map((l) => [l.phase_label, l.category || "—", l.description,
          l.currency === "ZAR" ? "—" : `${l.currency} ${Number(l.amount_original).toLocaleString()} @ ${l.fx_rate}`, rand(l.amount_zar), l.source || "—",
          editable ? <span><label><input type="checkbox" checked={l.verified} onChange={(e) => patch(l.id, { verified: e.target.checked })} /> seen</label>{" "}<label><input type="checkbox" checked={l.assumed} onChange={(e) => patch(l.id, { assumed: e.target.checked })} /> assumed</label></span> : `${l.verified ? "seen" : "not seen"}${l.assumed ? ", assumed" : ""}`,
          editable ? <button className="link" onClick={() => del(`lines/${l.id}/`, l.description)}>Delete</button> : ""])} />

      <h3>Counts to divide by</h3>
      {editable && (
        <form className="form-grid" onSubmit={addBasis}>
          <Field label="Count of"><input name="name" required maxLength={120} placeholder="e.g. Self-reported new jobs" /></Field>
          <Field label="Number"><input name="count" type="number" min={1} required /></Field>
          <Field label="Where it comes from"><input name="source" maxLength={300} /></Field>
          <div className="form-actions"><button disabled={act.busy}>Add count</button></div>
        </form>
      )}
      <Table empty="No counts yet."
        head={["Count of", "Number", "Source", ""]}
        rows={bases.map((b) => [b.name, b.count, b.source || "—", b.auto ? <Badge tone="grey">from site register</Badge> : editable ? <button className="link" onClick={() => del(`bases/${b.id}/`, b.name)}>Delete</button> : ""])} />
    </section>
  );
}

const BAND_LABEL: Record<string, string> = { near: "Near", mid: "Middle distance", far: "Far", no_buyer: "No buyer on file", not_located: "Not located" };
const BAND_TONE: Record<string, string> = { near: "green", mid: "amber", far: "red", no_buyer: "grey", not_located: "grey" };

/** Market mapping: where each site is, which buyers are in reach, whether the area supplies enough, and break-even. */
function HubForm({ onSubmit, busy }: { onSubmit: (e: FormEvent<HTMLFormElement>) => void; busy: boolean }) {
  return (
    <form className="form-grid" onSubmit={onSubmit}>
      <FormGroup title="The site">
      <Field label="Site"><input name="name" required maxLength={200} placeholder="e.g. the container or depot" /></Field>
      <Field label="Municipality" hint="Matches a supply estimate below"><input name="municipality" maxLength={120} /></Field>
      <Field label="District"><input name="district" maxLength={120} /></Field>
      </FormGroup>
      <FormGroup title="Map position" optional hint="Needed for the map and for distance to buyers.">
      <Field label="Latitude"><input name="lat" type="number" step="any" /></Field>
      <Field label="Longitude"><input name="lon" type="number" step="any" /></Field>
      <Field label="Position is"><select name="geocode_grade" defaultValue=""><option value="">—</option><option value="A">A street address</option><option value="B">B village or suburb</option><option value="C">C nearest town</option></select></Field>
      </FormGroup>
      <div className="form-actions span2"><button disabled={busy}>Add site</button></div>
    </form>
  );
}

/** What one hub's market means in rand and kilograms. Every number is the entered assumptions worked through. */
function HubEconomics({ m }: { m: any }) {
  return (
    <>
      {m.rows.map((r: any) => {
        const e = r.economics;
        return (
          <div key={r.id} className="card tight">
            <h3>{r.name}{r.municipality ? ` (${r.municipality})` : ""}</h3>
            {e.supply.length > 0 && (
              <>
                <p className="muted">The area generates an estimated {Number(e.generation_t_year).toLocaleString()} tonnes a year{e.generation_basis ? ` (${e.generation_basis})` : ""}. Generated is not contracted: these are the amounts a site would handle at each capture rate.</p>
                <Table head={["Capture", "Tonnes a year", "Tonnes a month", ...(e.supply[0].gross.map((g: any) => `Sales a month at R${g.price}/kg`))]}
                  rows={e.supply.map((x: any) => [`${x.pct}%`, x.tonnes_year.toLocaleString(), x.tonnes_month.toLocaleString(), ...x.gross.map((g: any) => rand(g.amount))])} />
              </>
            )}
            {e.trip_cost != null && (
              <>
                <p>A round trip to {r.nearest} costs about <strong>{rand(e.trip_cost)}</strong> ({r.km * 2} km). Per kilogram:</p>
                <Table head={["Load (kg)", "Transport per kg"]} rows={e.loads.map((x: any) => [x.kg.toLocaleString(), `R${x.per_kg.toFixed(2)}`])} />
              </>
            )}
            {e.break_even.length > 0 && (
              <>
                <p className="muted">Monthly load that covers the target income and running costs{e.includes_transport ? " plus transport" : " (transport not included: no distance or rate yet)"}:</p>
                <Table head={["Selling price (R/kg)", "Break-even load (kg a month)"]} rows={e.break_even.map((b: any) => [b.price.toFixed(2), b.kg ? b.kg.toLocaleString() : "Never: price does not exceed the cost of the material"])} />
                {e.ratio != null && <p>The area supplies <strong>{e.ratio}×</strong> the break-even load at the capture rate entered{e.ratio < 1 ? ". Below 1 means it cannot supply enough." : "."}</p>}
              </>
            )}
            {e.ambition?.times_reference != null && <Alert tone="amber">The income and volume wanted imply R{e.ambition.implied_price.toLocaleString()} a kilogram, {e.ambition.times_reference}× the reference price of R{e.ambition.reference_price}. At that price {e.ambition.kg_needed.toLocaleString()} kg a month would be needed.</Alert>}
            {!e.supply.length && !e.break_even.length && e.trip_cost == null && <p className="muted">Enter the assumptions below, a supply estimate for the municipality and a buyer with a position to see the economics.</p>}
          </div>
        );
      })}
    </>
  );
}

export function MarketMap({ eng }: { eng: any }) {
  const q = useLoad<any>(`engagements/${eng.id}/market/`);
  const act = useAction();
  const editable = editableNow(eng);
  const m = q.data?.map;
  const model = q.data?.model;
  const buyers: any[] = q.data?.buyers ?? [];
  const supply: any[] = q.data?.supply ?? [];
  const hub = eng.edition !== "programme";
  const sitePath = hub ? "market/hub/" : "programme-sites/";
  const sites = useLoad<any>(`engagements/${eng.id}/${sitePath}`);
  const run = (fn: () => Promise<any>, ok: string) => act.run(() => fn().then(() => { q.reload(); sites.reload(); }), ok);
  const form = (path: string, ok: string, conv?: (b: any) => any) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = e.currentTarget;
    const body = Object.fromEntries([...new FormData(f).entries()].filter(([, v]) => v !== ""));
    run(() => api(`engagements/${eng.id}/market/${path}`, { method: "POST", body: conv ? conv(body) : body }).then(() => f.reset()), ok);
  };
  const saveModel = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    run(() => api(`engagements/${eng.id}/market/`, { method: "PUT", body: Object.fromEntries(new FormData(e.currentTarget).entries()) }), "Assumptions saved");
  };
  const patchSite = (id: number, body: any) => run(() => api(`engagements/${eng.id}/${sitePath}${id}/`, { method: "PATCH", body }), "Saved");
  const addHub = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = e.currentTarget;
    run(() => api(`engagements/${eng.id}/market/hub/`, { method: "POST", body: Object.fromEntries([...new FormData(f).entries()].filter(([, v]) => v !== "")) }).then(() => f.reset()), "Site added");
  };
  async function del(path: string, what: string) {
    if (await confirmBox("Delete this?", what, "Delete", true)) run(() => api(`engagements/${eng.id}/market/${path}`, { method: "DELETE" }), "Deleted");
  }
  if (q.data && !m && !(sites.data?.sites ?? []).length) return <section className="card"><h2>Market mapping</h2>{hub ? <p className="muted">Add the site this enterprise trades from, below, to measure its distance to buyers and work out its economics.</p> : <p className="muted">Register the host sites on the Sites tab first.</p>}{hub && editable && <HubForm onSubmit={addHub} busy={act.busy} />}</section>;
  return (
    <section className="card">
      <h2>{hub ? "Market and economics" : "Market mapping"}</h2>
      <p className="muted">Distances are straight-line distance × a road factor, so they are estimates. Give each site a position and its grade: A street address, B village or suburb, C nearest town.</p>
      <Alert>{q.error || act.error}</Alert>
      {m && (
        <>
          <p>{Object.entries<number>(m.counts).filter(([, n]) => n > 0).map(([k, n]) => <Badge key={k} tone={BAND_TONE[k]}>{BAND_LABEL[k]}: {n}</Badge>)}</p>
          {m.need_t_month != null && <p className="muted">Break-even: about <strong>{m.need_t_month} t a month</strong> per site. {m.supply_tested ? `${m.enough_supply} of ${m.supply_tested} sites with a supply estimate have enough material within reach.` : "No area estimate matches a site's municipality yet."}</p>}
          <Table empty="No sites yet."
            head={["Site", "Nearest specialist buyer", "Distance", "Band", "Collectable t/month", "Enough?"]}
            rows={m.rows.map((r: any) => [<strong>{r.name}</strong>, r.nearest || "—", r.km != null ? `${r.km} km` : "—", <Badge tone={BAND_TONE[r.band]}>{BAND_LABEL[r.band]}</Badge>,
              r.supply_t_month ?? "—", r.enough_supply == null ? "—" : r.enough_supply ? "Yes" : "No"])} />
        </>
      )}

      {hub && m && <HubEconomics m={m} />}
      <h3>{hub ? "Where the enterprise trades from" : "Site positions"}</h3>
      {hub && editable && <HubForm onSubmit={addHub} busy={act.busy} />}
      <Table empty="No sites yet." head={["Site", "Municipality", "Latitude", "Longitude", "Grade"]}
        rows={(sites.data?.sites ?? []).map((s: any) => [<strong>{s.name}</strong>,
          editable ? <input aria-label={`Municipality of ${s.name}`} defaultValue={s.municipality} onBlur={(e) => e.target.value !== s.municipality && patchSite(s.id, { municipality: e.target.value })} /> : s.municipality || "—",
          editable ? <input aria-label={`Latitude of ${s.name}`} type="number" step="any" defaultValue={s.lat ?? ""} onBlur={(e) => String(s.lat ?? "") !== e.target.value && patchSite(s.id, { lat: e.target.value })} /> : s.lat ?? "—",
          editable ? <input aria-label={`Longitude of ${s.name}`} type="number" step="any" defaultValue={s.lon ?? ""} onBlur={(e) => String(s.lon ?? "") !== e.target.value && patchSite(s.id, { lon: e.target.value })} /> : s.lon ?? "—",
          editable ? <select aria-label={`Position grade for ${s.name}`} value={s.geocode_grade} onChange={(e) => patchSite(s.id, { geocode_grade: e.target.value })}><option value="">—</option><option>A</option><option>B</option><option>C</option></select> : s.geocode_grade || "—"])} />

      <h3>Assumptions</h3>
      {model && editable && (
        <form className="form-grid" onSubmit={saveModel} key={JSON.stringify(model)}>
          <Field label="Road factor" hint="Road km = straight line × this"><input name="road_factor" type="number" step="0.01" defaultValue={model.road_factor} /></Field>
          <Field label="Near limit (km)"><input name="near_km" type="number" defaultValue={model.near_km} /></Field>
          <Field label="Far limit (km)"><input name="far_km" type="number" defaultValue={model.far_km} /></Field>
          <Field label="Capture rate (%)" hint="Share of generated material a site can collect"><input name="capture_pct" type="number" step="0.01" defaultValue={model.capture_pct ?? ""} /></Field>
          <Field label="Price (R per kg)"><input name="price_per_kg" type="number" step="0.01" defaultValue={model.price_per_kg ?? ""} /></Field>
          <Field label="Target income a month (R)"><input name="target_income_monthly" type="number" step="0.01" defaultValue={model.target_income_monthly ?? ""} /></Field>
          <Field label="Running costs a month (R)"><input name="operating_cost_monthly" type="number" step="0.01" defaultValue={model.operating_cost_monthly ?? ""} /></Field>
          <Field label="Where the price comes from"><input name="price_source" defaultValue={model.price_source} /></Field>
          <Field label="Transport cost (R per km)" hint="Round trip = twice the distance to the nearest specialist buyer"><input name="cost_per_km" type="number" step="0.01" min="0" defaultValue={model.cost_per_km ?? ""} /></Field>
          <Field label="Trips a month"><input name="trips_per_month" type="number" step="0.5" min="0" defaultValue={model.trips_per_month ?? ""} /></Field>
          <Field label="Cost of the material (R per kg)" hint="Leave blank if it is free"><input name="purchase_price_per_kg" type="number" step="0.01" min="0" defaultValue={model.purchase_price_per_kg ?? ""} /></Field>
          <Field label="Volume the owner wants (kg a month)" hint="Checked against the income wanted"><input name="target_volume_kg_monthly" type="number" min="0" defaultValue={model.target_volume_kg_monthly ?? ""} /></Field>
          <Field label="Capture rates to show (%)" hint="Comma separated"><input name="capture_scenarios" defaultValue={(model.capture_scenarios ?? []).join(", ")} /></Field>
          <Field label="Prices to test (R per kg)" hint="Comma separated; blank uses the price above"><input name="price_points" defaultValue={(model.price_points ?? []).join(", ")} /></Field>
          <Field label="Load sizes (kg per trip)" hint="Comma separated"><input name="load_sizes" defaultValue={(model.load_sizes ?? []).join(", ")} /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Save assumptions</button></div>
        </form>
      )}

      <h3>Buyers</h3>
      {editable && (
        <form className="form-grid" onSubmit={form("buyers/", "Buyer added")}>
          <Field label="Name"><input name="name" required maxLength={200} /></Field>
          <Field label="Kind"><select name="kind" defaultValue="specialist">{(q.data?.kinds ?? []).map((k: any) => <option key={k.code} value={k.code}>{k.label}</option>)}</select></Field>
          <Field label="District"><input name="district" /></Field>
          <Field label="Location"><input name="location" /></Field>
          <Field label="Latitude"><input name="lat" type="number" step="any" /></Field>
          <Field label="Longitude"><input name="lon" type="number" step="any" /></Field>
          <Field label="Price (R per kg)"><input name="price_per_kg" type="number" step="0.01" /></Field>
          <Field label="Source and date"><input name="source" placeholder="e.g. Search, Dec 2026" /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Add buyer</button></div>
        </form>
      )}
      <Table empty="No buyers recorded yet." head={["Buyer", "Kind", "District", "Position", "Source", ""]}
        rows={buyers.map((b) => [<strong>{b.name}</strong>, b.kind_label, b.district || "—", b.lat != null ? `${b.lat}, ${b.lon}` : <Badge tone="amber">no position</Badge>, b.source || "—",
          editable ? <button className="link" onClick={() => del(`buyers/${b.id}/`, b.name)}>Delete</button> : ""])} />

      <h3>Supply by area</h3>
      {editable && (
        <form className="form-grid" onSubmit={form("supply/", "Area added")}>
          <FormGroup title="The estimate">
          <Field label="Area" hint="Matches a site's municipality"><input name="name" required maxLength={200} /></Field>
          <Field label="District"><input name="district" /></Field>
          <Field label="Tonnes generated a year"><input name="tonnes_per_year" type="number" step="0.01" required /></Field>
          <Field label="Basis of the estimate"><input name="basis" /></Field>
          </FormGroup>
          <FormGroup title="Municipal context" optional hint="Adds people-per-tonne and poverty context to the report.">
          <Field label="Population"><input name="population" type="number" min={0} /></Field>
          <Field label="Households"><input name="households" type="number" min={0} /></Field>
          <Field label="People in poverty (%)"><input name="poverty_pct" type="number" min={0} max={100} step="0.1" /></Field>
          <Field label="Source of these figures" hint="e.g. Census 2022, municipal profile"><input name="context_source" maxLength={300} /></Field>
          </FormGroup>
          <div className="form-actions span2"><button disabled={act.busy}>Add area</button></div>
        </form>
      )}
      <Table empty="No supply estimates yet." head={["Area", "District", "Tonnes a year", "Basis", "People", "Poverty", "kg per person", ""]}
        rows={supply.map((a) => [<strong>{a.name}</strong>, a.district || "—", Number(a.tonnes_per_year).toLocaleString(), a.basis || "—",
          a.population != null ? <span>{a.population.toLocaleString()}{a.households != null ? <small className="muted"> · {a.households.toLocaleString()} homes</small> : null}{a.context_source ? <div><small className="muted">{a.context_source}</small></div> : null}</span> : "—",
          a.poverty_pct != null ? `${a.poverty_pct}%` : "—", a.context?.kg_per_person_year ?? "—",
          editable ? <button className="link" onClick={() => del(`supply/${a.id}/`, a.name)}>Delete</button> : ""])} />
    </section>
  );
}

const VERDICT_TONE: Record<string, string> = { confirms: "green", explains: "blue", qualifies: "amber", contradicts: "red" };

/** Qualitative themes: sources, the themes coded from them, how they test the numbers, and contradictions. Coding is the assessors' own. */
export function QualitativeThemes({ eng }: { eng: any }) {
  const r = useLoad<any>(`engagements/${eng.id}/qualitative/`);
  const act = useAction();
  const editable = editableNow(eng);
  const pack = r.data?.pack;
  const sources: any[] = pack?.sources ?? [];
  const themes: any[] = pack?.themes ?? [];
  const run = (path: string, method: string, body: any, ok: string, f?: HTMLFormElement) =>
    act.run(() => api(`engagements/${eng.id}/qualitative/${path}`, { method, body }).then(() => { f?.reset(); r.reload(); }), ok);
  const add = (path: string, ok: string, conv?: (b: any, fd: FormData) => any) => (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = e.currentTarget, fd = new FormData(f);
    const body = Object.fromEntries([...fd.entries()].filter(([, v]) => v !== ""));
    run(path, "POST", conv ? conv(body, fd) : body, ok, f);
  };
  async function del(path: string, what: string) {
    if (await confirmBox("Delete this?", what, "Delete", true)) run(path, "DELETE", undefined, "Deleted");
  }
  const toggle = (t: any, sid: number) => run(`themes/${t.id}/`, "PATCH", { sources: t.sources.includes(sid) ? t.sources.filter((i: number) => i !== sid) : [...t.sources, sid] }, "Saved");
  return (
    <section className="card">
      <h2>Qualitative themes</h2>
      <p className="muted">Record the narrative sources, then the themes you coded from them and which sources carry each. A theme is robust when enough sources carry it. Attribute quotations by role only: no names or contact details.</p>
      <Alert>{r.error || act.error}</Alert>
      {pack && <p><Badge tone="grey">{themes.length} themes</Badge> <Badge tone="green">{pack.robust} robust (need {pack.robust_needed} of {sources.length} sources)</Badge> {pack.unresolved > 0 && <Badge tone="amber">{pack.unresolved} contradictions to resolve</Badge>}</p>}

      <h3>Sources</h3>
      {editable && (
        <form className="form-grid" onSubmit={add("sources/", "Source added", (b) => (b.entries ? { ...b, entries: Number(b.entries) } : b))}>
          <Field label="Source"><input name="name" required maxLength={200} placeholder="e.g. Monitoring report, March" /></Field>
          <Field label="Kind"><select name="kind" defaultValue="report">{(r.data?.kinds ?? []).map((k: any) => <option key={k.code} value={k.code}>{k.label}</option>)}</select></Field>
          <Field label="Date"><input name="dated" maxLength={40} /></Field>
          <Field label="Entries" hint="Interviews held, site entries, responses"><input name="entries" type="number" min={0} /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Add source</button></div>
        </form>
      )}
      <Table empty="No sources yet." head={["Source", "Kind", "Date", "Entries", ""]}
        rows={sources.map((s) => [<strong>{s.name}</strong>, s.kind_label, s.dated || "—", s.entries ?? "—", editable ? <button className="link" onClick={() => del(`sources/${s.id}/`, s.name)}>Delete</button> : ""])} />

      <h3>Themes</h3>
      {editable && (
        <form className="form-grid" onSubmit={add("themes/", "Theme added")}>
          <Field label="Theme"><input name="title" required maxLength={200} /></Field>
          <Field label="Description"><input name="description" /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Add theme</button></div>
        </form>
      )}
      {themes.length > 0 && sources.length > 0 && (
        <div className="scroll">
          <Table head={["Theme", ...sources.map((s) => s.name), "Sources", "Robust", ""]}
            rows={themes.map((t) => [<span><strong>{t.code}</strong> {t.title}</span>,
              ...sources.map((s) => <input type="checkbox" disabled={!editable} checked={t.sources.includes(s.id)} onChange={() => toggle(t, s.id)} aria-label={`${t.code} in ${s.name}`} />),
              `${t.carried_by}/${sources.length}`, <Badge tone={t.robust ? "green" : "grey"}>{t.robust ? "Robust" : "Not yet"}</Badge>,
              editable ? <button className="link" onClick={() => del(`themes/${t.id}/`, t.title)}>Delete</button> : ""])} />
        </div>
      )}
      {themes.map((t) => (
        <div key={t.id}>
          <p><strong>{t.code}</strong> quotations {t.quotes.map((q: any) => (
            <span key={q.id} className="muted"> “{q.text}”{q.attributed_to ? ` — ${q.attributed_to}` : ""}{editable && <button className="link" onClick={() => del(`themes/${t.id}/quotes/${q.id}/`, q.text)}> remove</button>}</span>
          ))}</p>
          {editable && (
            <form className="form-grid" onSubmit={add(`themes/${t.id}/quotes/`, "Quotation added")}>
              <Field label={`Quotation for ${t.code}`}><input name="text" required maxLength={400} /></Field>
              <Field label="Attributed to (role)"><input name="attributed_to" maxLength={120} /></Field>
              <Field label="Source"><select name="source" defaultValue=""><option value="">—</option>{sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
              <div className="form-actions"><button disabled={act.busy}>Add quotation</button></div>
            </form>
          )}
        </div>
      ))}

      <h3>How the narrative tests the numbers</h3>
      {editable && (
        <form className="form-grid" onSubmit={add("triangulation/", "Finding added", (b, fd) => ({ ...b, themes: fd.getAll("themes").map(Number),
          indicator_codes: String(b.indicator_codes || "").split(",").map((x) => x.trim()).filter(Boolean) }))}>
          <Field label="Finding from the numbers"><input name="finding" required maxLength={400} /></Field>
          <Field label="Verdict"><select name="verdict" defaultValue="explains">{(r.data?.verdict_options ?? []).map((v: any) => <option key={v.code} value={v.code}>{v.label}</option>)}</select></Field>
          <Field label="Indicators" hint="Optional, e.g. P10-G, P05-E"><input name="indicator_codes" /></Field>
          <Field label="What the narrative adds"><input name="adds" /></Field>
          <div className="span2 check-grid">{themes.map((t) => <label key={t.id} className="check-chip"><input type="checkbox" name="themes" value={t.id} /> <span>{t.code} {t.title}</span></label>)}</div>
          <div className="form-actions span2"><button disabled={act.busy}>Add finding</button></div>
        </form>
      )}
      <Table empty="Nothing tested yet." head={["Finding", "Themes", "Verdict", "What the narrative adds", ""]}
        rows={(pack?.triangulation ?? []).map((x: any) => [x.finding, x.theme_codes.join(", ") || "—", <Badge tone={VERDICT_TONE[x.verdict]}>{x.verdict_label}</Badge>, x.adds || "—",
          editable ? <button className="link" onClick={() => del(`triangulation/${x.id}/`, x.finding)}>Delete</button> : ""])} />

      <h3>Contradictions and blind spots</h3>
      {editable && (
        <form className="form-grid" onSubmit={add("contradictions/", "Contradiction logged")}>
          <Field label="Topic"><input name="topic" required maxLength={200} /></Field>
          <Field label="What was said"><input name="said" required /></Field>
          <Field label="Said by (source)"><input name="said_source" maxLength={200} /></Field>
          <Field label="What the record shows"><input name="record" required /></Field>
          <Field label="Record source"><input name="record_source" maxLength={200} /></Field>
          <Field label="Reading"><input name="reading" /></Field>
          <div className="form-actions span2"><button disabled={act.busy}>Log contradiction</button></div>
        </form>
      )}
      <Table empty="Nothing logged yet." head={["Topic", "Said", "Record shows", "Reading", "Resolved", ""]}
        rows={(pack?.contradictions ?? []).map((c: any) => [<strong>{c.topic}</strong>, c.said, c.record, c.reading || "—",
          editable ? <input aria-label={`Resolved: ${c.topic}`} type="checkbox" checked={c.resolved} onChange={(e) => run(`contradictions/${c.id}/`, "PATCH", { resolved: e.target.checked }, "Saved")} /> : (c.resolved ? "Yes" : "No"),
          editable ? <button className="link" onClick={() => del(`contradictions/${c.id}/`, c.topic)}>Delete</button> : ""])} />
    </section>
  );
}

const TRADING_LABEL: Record<string, string> = { "": "Not recorded", not_started: "Not yet trading", trial: "Trial trading", trading: "Trading", paused: "Paused", closed: "Closed" };

/** Is the business trading, how do we know, and what has it actually sold. Revenue is only from months with a recorded figure. */
export function TradingCard({ eng, tile, onSaved }: { eng: any; tile: any; onSaved: () => void }) {
  const act = useAction();
  const editable = editableNow(eng);
  const [status, setStatus] = useState<string>(eng.trading_status ?? "");
  const [basis, setBasis] = useState<string>(eng.trading_basis || "reported");
  const [asAt, setAsAt] = useState<string>(eng.trading_as_at ?? "");
  const save = () => act.run(() => api(`engagements/${eng.id}/`, { method: "PATCH", body: { trading_status: status, trading_basis: status ? basis : "", trading_as_at: asAt || null } }).then(onSaved), "Trading status saved");
  return (
    <section className="card">
      <h2>Trading and revenue</h2>
      {tile && (
        <div className="kpis">
          <div><small>Status</small><strong style={{ fontSize: "1.05rem" }}>{tile.status_label || "Not recorded"}</strong><small>{tile.confirmed ? "Confirmed by inspection" : tile.basis ? "Reported by the owner" : ""}{tile.as_at ? ` · ${tile.as_at}` : ""}</small></div>
          <div><small>Latest month</small><strong style={{ fontSize: "1.05rem" }}>{tile.latest_revenue ? rand(tile.latest_revenue) : "No sales recorded"}</strong><small>{tile.latest_month ?? ""}</small></div>
          <div><small>Monthly average</small><strong style={{ fontSize: "1.05rem" }}>{tile.average_monthly ? rand(tile.average_monthly) : "—"}</strong><small>{tile.months_recorded ? `latest ${tile.average_over} months with figures` : ""}</small></div>
          <div><small>Declared turnover (year)</small><strong style={{ fontSize: "1.05rem" }}>{tile.declared_turnover ? rand(tile.declared_turnover) : "—"}</strong></div>
        </div>
      )}
      {(tile?.notes ?? []).map((n: string) => <Alert key={n} tone="amber">{n}</Alert>)}
      {editable && (
        <div className="form-grid">
          <Field label="Is the business trading?"><select value={status} onChange={(e) => setStatus(e.target.value)}>{Object.entries(TRADING_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          {status && <Field label="How do we know?"><select value={basis} onChange={(e) => setBasis(e.target.value)}><option value="reported">Reported by the owner</option><option value="inspected">Confirmed by inspection</option></select></Field>}
          {status && <Field label={basis === "inspected" ? "Inspection date" : "As at"}><input type="date" value={asAt} onChange={(e) => setAsAt(e.target.value)} /></Field>}
          <div className="form-actions"><button disabled={act.busy} onClick={save}>Save</button><Alert>{act.error}</Alert></div>
        </div>
      )}
      <p className="muted">Revenue comes from the sales figures entered with the monthly material flow. A month without a figure is left out, never counted as nil.</p>
    </section>
  );
}
