import { FormEvent, useRef, useState } from "react";

import { api, errText, niceDate, round1, useLoad, useLookups } from "../api";
import { SupportEnvelope } from "./Additions";
import { Alert, Badge, Field, STAGES, Table, Tabs, Term, ask, statusLabel, can, isStaff, peekFocus, useAction, useFocusTarget } from "../ui";

export default function Delivery({ eng }: { eng: any }) {
  const staff = isStaff();
  const track = !!eng.tracking_enabled;  // advisory engagements stop at the recommendations; tracking is switched on per engagement
  const tabs: [string, string][] = staff
    ? [["findings", "Findings and causes"], ["interventions", "Interventions"],
       ...(track ? [["data", "Material flow and KPIs"], ["plans", "VCAM plans"], ["people", "Beneficiaries"], ["integrations", "Imports and hand-off"]] as [string, string][] : [])]
    : [["findings", "Findings"], ...(track ? [["plans", "Plans"]] as [string, string][] : [])];
  const [tab, setTab] = useState(() => (peekFocus("iv:") !== null || peekFocus("ivs:") !== null ? "interventions" : "findings"));
  const editable = ["draft", "returned"].includes(eng.status);
  return (
    <>
      {staff && !track && <Alert tone="info">Delivery tracking is off for this engagement: this is an advisory engagement, so development plans, KPIs, baselines, re-assessments, beneficiaries and imports are hidden.{can("engagement_lead") && " Switch it on in the engagement header if SCM will also follow delivery."}</Alert>}
      <Tabs tabs={tabs} active={tab} onChange={setTab} />
      {tab === "findings" && <Findings eng={eng} editable={editable} />}
      {tab === "interventions" && <Interventions eng={eng} editable={editable} />}
      {tab === "data" && <Data eng={eng} editable={editable} />}
      {tab === "plans" && <Plans eng={eng} />}
      {tab === "people" && <People eng={eng} />}
      {tab === "integrations" && <Integrations eng={eng} />}
    </>
  );
}

/* ------------------------------------------------------------------ findings */
function Findings({ eng, editable }: { eng: any; editable: boolean }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/findings/`);
  const act = useAction();
  async function add(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = e.currentTarget;
    const d = Object.fromEntries(new FormData(f).entries());
    await act.run(() => api(`engagements/${eng.id}/findings/`, { body: { ...d, shared: (f.elements.namedItem("shared") as HTMLInputElement).checked, indicator_codes: String(d.codes || "").split(",").map((s) => s.trim()).filter(Boolean) } }).then(() => { f.reset(); list.reload(); }));
  }
  return (
    <>
      {isStaff() && editable && can("assessor", "engagement_lead") && (
        <section className="card">
          <h2>New finding</h2>
          <form className="grid2" onSubmit={add}>
            <Field label="Title (state the so-what)"><input name="title" required /></Field>
            <Field label="Indicators" hint="e.g. D03-G, D07-G"><input name="codes" /></Field>
            <Field label="Symptom (what was observed)"><textarea name="symptom" required rows={2} /></Field>
            <Field label="Implication"><textarea name="implication" rows={2} /></Field>
            <label className="inline"><input type="checkbox" name="shared" /> Share with the client for a management response</label>
            <div><button disabled={act.busy}>Add finding</button></div>
            <Alert>{act.error}</Alert>
          </form>
        </section>
      )}
      <Alert>{list.error}</Alert>
      {(list.data ?? []).map((f) => <FindingCard key={f.id} eng={eng} f={f} editable={editable} reload={list.reload} />)}
      {list.data?.length === 0 && <section className="card muted">No findings yet.</section>}
    </>
  );
}

function FindingCard({ eng, f, editable, reload }: any) {
  const act = useAction();
  const base = `engagements/${eng.id}/findings/${f.id}`;
  const addCause = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fm = e.currentTarget;
    await act.run(() => api(`${base}/causes/`, { body: Object.fromEntries(new FormData(fm).entries()) }).then(() => { fm.reset(); reload(); }));
  };
  const respond = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fm = e.currentTarget;
    await act.run(() => api(`${base}/responses/`, { body: Object.fromEntries(new FormData(fm).entries()) }).then(() => { fm.reset(); reload(); }), "Response recorded");
  };
  return (
    <section className="card">
      <div className="row"><h3>{f.title}</h3>{f.shared && <Badge tone="blue">shared with client</Badge>}<Badge>{f.severity}</Badge></div>
      <p><strong>Symptom:</strong> {f.symptom}</p>
      {f.implication && <p><strong>Implication:</strong> {f.implication}</p>}
      {isStaff() && (
        <>
          <h4>Root causes</h4>
          <p className="muted">A low score is a symptom, not a cause. A cause is established only with a hypothesis, supporting evidence, a validation test and result, and reviewer approval.</p>
          {f.causes.map((c: any) => <CauseRow key={c.id + c.status} eng={eng} f={f} c={c} reload={reload} editable={editable} />)}
          {editable && (
            <form className="grid2" onSubmit={addCause}>
              <Field label="Hypothesis"><input name="hypothesis" required /></Field>
              <Field label="Supporting evidence"><input name="supporting" /></Field>
              <Field label="Contradicting evidence"><input name="contradicting" /></Field>
              <Field label="Validation test"><input name="validation_test" /></Field>
              <div><button className="secondary" disabled={act.busy}>Add cause hypothesis</button></div>
            </form>
          )}
        </>
      )}
      <h4>Management's response</h4>
      {f.responses.length === 0 && <p className="muted">No response yet.</p>}
      {f.responses.map((m: any) => (
        <div key={m.id} className="resp">
          <Badge tone={m.stance === "agree" ? "green" : m.stance === "disagree" ? "red" : "amber"}>{m.stance}</Badge> v{m.version} · <Badge>{m.review}</Badge>
          <p>{m.text}</p>
          {m.committed_action && <p><strong>Committed action:</strong> {m.committed_action} · owner {m.owner || "—"} · due {m.due_date || "—"}</p>}
          {m.review_reason && <p className="muted">Auditor: {m.review_reason}</p>}
          {isStaff() && can("reviewer", "engagement_lead", "assessor") && (
            <span>
              {["accepted", "queried", "rejected"].map((r) => (
                <button key={r} className="link" onClick={async () => {
                  const reason = r === "accepted" ? "" : await ask(`Why is this response ${r}?`, { message: "The client will see this reason.", multiline: true });
                  if (reason === null) return;
                  act.run(() => api(`${base}/responses/${m.id}/review/`, { body: { review: r, reason } }).then(reload), `Response ${r}`);
                }}>{r} </button>
              ))}
            </span>
          )}
        </div>
      ))}
      {can("client_contributor") && f.shared && (
        <form className="grid2" onSubmit={respond}>
          <Field label="Your view">
            <select name="stance"><option value="agree">Agree</option><option value="partial">Partially agree</option><option value="disagree">Disagree</option></select>
          </Field>
          <Field label="Response"><textarea name="text" required rows={2} /></Field>
          <Field label="Committed action"><input name="committed_action" /></Field>
          <Field label="Owner"><input name="owner" /></Field>
          <Field label="Due date"><input name="due_date" type="date" /></Field>
          <div><button disabled={act.busy}>Submit response</button><p className="muted">Your response is shown in the report as management's view. It does not change any score.</p></div>
        </form>
      )}
      <span className="muted">{act.note}</span>
      <Alert>{act.error}</Alert>
    </section>
  );
}

function CauseRow({ eng, f, c, reload, editable }: any) {
  const [result, setResult] = useState(c.validation_result);
  const act = useAction();
  const url = `engagements/${eng.id}/findings/${f.id}/causes/${c.id}/`;
  return (
    <div className="resp">
      <Badge tone={c.status === "validated" ? "green" : c.status === "rejected" ? "red" : "grey"}>{statusLabel(c.status)}</Badge> {c.hypothesis}
      <p className="muted">For: {c.supporting || "—"} · Against: {c.contradicting || "—"} · Test: {c.validation_test || "—"} · Result: {c.validation_result || "—"}</p>
      {editable && c.status === "hypothesis" && (
        <div className="row">
          <input placeholder="Validation result" value={result} onChange={(e) => setResult(e.target.value)} />
          <button className="secondary" onClick={() => act.run(() => api(url, { method: "PATCH", body: { validation_result: result } }).then(reload))}>Save result</button>
          {can("reviewer", "engagement_lead") && <button onClick={() => act.run(() => api(url, { method: "PATCH", body: { validation_result: result, status: "validated" } }).then(reload))}>Validate (reviewer)</button>}
          <button className="link" onClick={() => act.run(() => api(url, { method: "PATCH", body: { status: "rejected" } }).then(reload))}>Reject</button>
        </div>
      )}
      <Alert>{act.error}</Alert>
    </div>
  );
}

/* ------------------------------------------------------------------ interventions */
const IPS = [["strategic", "Strategic importance 15%"], ["stakeholder", "Stakeholder impact 10%"], ["urgency", "Urgency 20%"], ["feasibility", "Feasibility 10%"], ["dependency", "Dependency / enabling 10%"], ["risk", "Risk exposure 20%"], ["value", "Value potential 15%"]];

function Interventions({ eng, editable }: { eng: any; editable: boolean }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/interventions/`);
  const act = useAction();
  const proposed = (list.data ?? []).filter((i) => i.status === "proposed");
  const [bulkPrio, setBulkPrio] = useState("");
  const approveAll = async () => {
    if (!window.confirm(`Approve all ${proposed.length} proposed recommendations? You can still change each one afterwards.`)) return;
    let ok = 0; const failed: string[] = []; let why = "";
    await act.run(async () => {
      for (const i of proposed) {
        try { await api(`engagements/${eng.id}/interventions/${i.id}/decide/`, { body: { status: "approved", ...(i.priority || i.override_p1 ? {} : { priority: bulkPrio }) } }); ok++; } catch (e: any) { failed.push(i.indicator_code || `#${i.id}`); why = why || errText(e.body ?? e.message); }
      }
      list.reload();
      if (failed.length) throw new Error(`${ok} approved. ${failed.length} could not be approved (for example ${[...new Set(failed)].slice(0, 5).join(", ")}). Reason given for the first: ${why}`);
    }, `${proposed.length} recommendations approved`);
  };
  return (
    <section className="card">
      <div className="row">
        <h2>Interventions</h2>
        {editable && can("assessor", "engagement_lead") && <button disabled={act.busy} onClick={() => act.run(() => api(`engagements/${eng.id}/recommend/`, { method: "POST" }).then(list.reload), "Recommendations generated")}>Generate recommendations</button>}
        <span className="muted">{act.note}</span>
      </div>
      <p className="muted">Precedence: critical-risk containment, then evidence insufficiency, then validated cause, then maturity-based. Every intervention carries a VCAM stage. The system proposes; the consultant decides and records why.</p>
      <Alert>{act.error || list.error}</Alert>
      {editable && can("engagement_lead", "reviewer") && proposed.length > 1 && (
        <div className="bulk-bar row">
          <span><strong>{proposed.length}</strong> recommendations are waiting for a decision.</span>
          <select aria-label="Priority for recommendations that have none" value={bulkPrio} onChange={(e) => setBulkPrio(e.target.value)}>
            <option value="">Priority for unrated ones…</option>{["P1", "P2", "P3", "P4"].map((p) => <option key={p}>{p}</option>)}
          </select>
          <button className="secondary" disabled={act.busy || !bulkPrio} onClick={approveAll}>Approve all {proposed.length}</button>
          <small className="muted">{bulkPrio ? "Ones that already have a priority keep it. Any the system cannot approve are left for you to open." : "Choose a priority first: approving needs one, and some of these have none yet."}</small>
        </div>
      )}
      {isStaff() && <SupportEnvelope eng={eng} stamp={JSON.stringify((list.data ?? []).map((i) => [i.id, i.status, i.cost_zar, i.funding_line, i.release_condition]))} />}
      {(list.data ?? []).map((i) => <InterventionRow key={i.id + i.status + (i.ips_score ?? "")} eng={eng} i={i} editable={editable} reload={list.reload} />)}
    </section>
  );
}

function InterventionRow({ eng, i, editable, reload }: any) {
  const [v, setV] = useState<any>(i);
  const [stage, setStage] = useState<number>(i.vcam_stage);
  const [reason, setReason] = useState(i.vcam_reason ?? "");
  const act = useAction();
  const url = `engagements/${eng.id}/interventions/${i.id}/`;
  const set = (k: string, val: any) => setV({ ...v, [k]: val });
  const save = () =>
    act.run(() => api(url, { method: "PATCH", body: {
      action: v.action, owner: v.owner, start_date: v.start_date || null, due_date: v.due_date || null, kpi: v.kpi, validation_method: v.validation_method,
      containment_action: v.containment_action, benefit: v.benefit, cost_range: v.cost_range, cost_zar: v.cost_zar === "" ? null : v.cost_zar, funding_line: v.funding_line, release_condition: v.release_condition, alternatives: v.alternatives,
      ...(stage !== i.vcam_stage ? { vcam_stage: stage, vcam_reason: reason } : {}),
      ...Object.fromEntries(IPS.map(([k]) => [`ips_${k}`, v[`ips_${k}`] === "" ? null : v[`ips_${k}`]])),
    } }).then(reload), "Saved");
  const [prio, setPrio] = useState<string>(i.priority || "");
  const decide = async (status: string) => {
    const r = status === "rejected" ? await ask("Why reject this recommendation?", { message: "Your reason is kept with the audit record.", multiline: true, confirm: "Reject" }) : "";
    if (r === null) return;
    return act.run(() => api(`${url}decide/`, { body: { status, reason: r, ...(status === "approved" && prio ? { priority: prio } : {}) } }).then(reload), status === "approved" ? "Recommendation approved" : "Recommendation rejected");
  };
  const ro = !editable || i.status !== "proposed";
  const ref = useRef<HTMLDivElement>(null);
  const target = useFocusTarget("iv:", i.id, ref);
  return (
    <div ref={ref} id={`iv-${i.id}`} className={`ind ${i.override_p1 ? "critical" : ""}`}>
      <div className="row">
        <Badge tone={i.priority === "P1" ? "red" : i.priority === "P2" ? "amber" : "grey"}>{i.priority || "unrated"}</Badge>
        <Badge tone="blue">{i.kind}</Badge> <strong>{i.indicator_code}</strong>
        <Badge tone={i.status === "approved" ? "green" : i.status === "rejected" ? "red" : "grey"}>{statusLabel(i.status)}</Badge>
        {i.ips_score && <span className="muted"><Term k="IPS">Priority score</Term> {round1(i.ips_score)}</span>}
        {i.override_p1 && <Badge tone="red">critical override</Badge>}
      </div>
      <Field label="Action"><textarea disabled={ro} rows={2} value={v.action} onChange={(e) => set("action", e.target.value)} /></Field>
      {(i.override_p1 || v.containment_action) && <Field label="Containment action (stop the harm now)"><textarea disabled={ro} rows={2} value={v.containment_action} onChange={(e) => set("containment_action", e.target.value)} /></Field>}
      <p className="muted">Why: {i.rationale}</p>
      <div className="grid4">
        <Field label={<Term k="VCAM">VCAM stage</Term>}><select disabled={ro} value={stage} onChange={(e) => setStage(Number(e.target.value))}>{Object.entries(STAGES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        {stage !== i.vcam_stage && <Field label="Reason for changing the stage"><input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
        <Field label="Owner"><input disabled={ro} value={v.owner ?? ""} onChange={(e) => set("owner", e.target.value)} /></Field>
        <Field label="Start"><input disabled={ro} type="date" value={v.start_date ?? ""} onChange={(e) => set("start_date", e.target.value)} /></Field>
        <Field label="Due"><input disabled={ro} type="date" value={v.due_date ?? ""} onChange={(e) => set("due_date", e.target.value)} /></Field>
        <Field label="Success KPI"><input disabled={ro} value={v.kpi ?? ""} onChange={(e) => set("kpi", e.target.value)} /></Field>
        <Field label="Validation method"><input disabled={ro} value={v.validation_method ?? ""} onChange={(e) => set("validation_method", e.target.value)} /></Field>
        <Field label="Cost range (only if evidenced)"><input disabled={ro} value={v.cost_range ?? ""} onChange={(e) => set("cost_range", e.target.value)} /></Field>
        <Field label="Budget (R)" hint="Leave blank if not yet costed; blank is never counted as zero"><input disabled={ro} type="number" min="0" step="0.01" value={v.cost_zar ?? ""} onChange={(e) => set("cost_zar", e.target.value)} /></Field>
        <Field label="Funding line" hint="The line of the support envelope this belongs under"><input disabled={ro} maxLength={80} value={v.funding_line ?? ""} onChange={(e) => set("funding_line", e.target.value)} /></Field>
        <Field label="Released only when" hint="Evidence needed before the money is released"><input disabled={ro} maxLength={300} value={v.release_condition ?? ""} onChange={(e) => set("release_condition", e.target.value)} /></Field>
        <Field label="Benefit assumption"><input disabled={ro} value={v.benefit ?? ""} onChange={(e) => set("benefit", e.target.value)} /></Field>
      </div>
      <details open={target || undefined}>
        <summary>Priority score inputs (1–5; any missing rating blocks the IPS)</summary>
        <div className="grid4">
          {IPS.map(([k, l]) => (
            <Field key={k} label={l}>
              <select disabled={ro} value={v[`ips_${k}`] ?? ""} onChange={(e) => set(`ips_${k}`, e.target.value === "" ? "" : Number(e.target.value))}>
                <option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}
              </select>
            </Field>
          ))}
        </div>
      </details>
      {i.sequencing_blockers.map((b: string) => <Alert key={b} tone="amber">Sequencing: {b}</Alert>)}
      {i.decision_reason && <p className="muted">Decision: {i.decision_reason}</p>}
      {!ro && (
        <div className="row">
          <button onClick={save} disabled={act.busy}>Save</button>
          {can("engagement_lead", "reviewer") && <><select aria-label="Priority on approval" value={prio} onChange={(e) => setPrio(e.target.value)}><option value="">{i.override_p1 ? "Priority: P1 (containment)" : "Priority…"}</option>{["P1", "P2", "P3", "P4"].map((p) => <option key={p}>{p}</option>)}</select><button className="secondary" onClick={() => decide("approved")}>Approve</button><button className="secondary" onClick={() => decide("rejected")}>Reject</button></>}
        </div>
      )}
      <span className="muted">{act.note}</span>
      <Alert>{act.error}</Alert>
    </div>
  );
}

/* ------------------------------------------------------------------ material flow and KPIs */
function Data({ eng, editable }: { eng: any; editable: boolean }) {
  const lk = useLookups();
  const flow = useLoad<any>(`engagements/${eng.id}/flow/`);
  const kpis = useLoad<any>(`engagements/${eng.id}/kpis/`);
  const act = useAction();
  const post = (path: string, reload: () => void) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fm = e.currentTarget;
    const body = Object.fromEntries([...new FormData(fm).entries()].filter(([, v]) => v !== ""));
    await act.run(() => api(path, { body }).then(() => { fm.reset(); reload(); }), "Saved");
  };
  return (
    <>
      <section className="card">
        <h2>Material flow (tonnes)</h2>
        {editable && can("assessor", "engagement_lead") && (
          <form className="grid4" onSubmit={post(`engagements/${eng.id}/flow/`, flow.reload)}>
            <Field label="Month (first day)"><input name="period" type="date" required /></Field>
            <Field label="Material">
              <input name="material" list="materials" required placeholder="Choose or type" />
              <datalist id="materials">{lk.list("material").map((m) => <option key={m.code} value={m.code}>{m.label}</option>)}</datalist>
            </Field>
            {["stock_open", "tonnes_in", "tonnes_out", "residue", "other_out", "rejected", "stock_close"].map((k) => <Field key={k} label={k.replace("_", " ")}><input name={k} type="number" step="0.001" min="0" required={k === "tonnes_in"} /></Field>)}
            <div><button disabled={act.busy}>Add</button></div>
          </form>
        )}
        <Alert>{act.error || flow.error}</Alert>
        <Table head={["Period", "In", "Sold", "Residue", "Recovery %", "Residue %", "Mass-balance variance %", "Rejection %"]}
          rows={(flow.data?.summary ?? []).map((r: any) => [r.period, round1(r.tonnes_in), round1(r.tonnes_out), round1(r.residue), round1(r.recovery_rate), round1(r.residue_rate), round1(r.mass_balance_variance), round1(r.rejection_rate)])} />
      </section>
      <section className="card">
        <h2>KPIs</h2>
        {editable && can("assessor", "engagement_lead") && kpis.data && (
          <form className="grid4" onSubmit={post(`engagements/${eng.id}/kpis/`, kpis.reload)}>
            <Field label="KPI"><select name="kpi">{Object.entries(kpis.data.dictionary).map(([k, d]: any) => <option key={k} value={k}>{d.name} ({d.unit})</option>)}</select></Field>
            <Field label="Month"><input name="period" type="date" required /></Field>
            <Field label="Actual"><input name="actual" type="number" step="any" required /></Field>
            <Field label="Baseline"><input name="baseline" type="number" step="any" /></Field>
            <Field label="Target"><input name="target" type="number" step="any" /></Field>
            <Field label="Source"><input name="source" /></Field>
            <div><button disabled={act.busy}>Save</button></div>
          </form>
        )}
        {Object.entries(kpis.data?.series ?? {}).map(([k, s]: any) => (
          <div key={k}>
            <h4>{kpis.data.dictionary[k].name}</h4>
            <Table head={["Period", "Actual", "Target"]} rows={s.map((p: any) => [p.period, p.missing ? <span className="muted">missing (not estimated)</span> : round1(p.actual), p.target ? round1(p.target) : "—"])} />
          </div>
        ))}
      </section>
    </>
  );
}

/* ------------------------------------------------------------------ VCAM plans */
function Plans({ eng }: { eng: any }) {
  const plans = useLoad<any[]>(`engagements/${eng.id}/plans/`);
  const info = useLoad<any>(`engagements/${eng.id}/readiness/`);
  const base = useLoad<any>(`engagements/${eng.id}/baseline/`);
  const act = useAction();
  const lead = can("engagement_lead");
  return (
    <>
      <section className="card">
        <div className="row">
          <h2>Development plans</h2>
          {lead && ["approved", "published"].includes(eng.status) && <button disabled={act.busy} onClick={() => act.run(() => api(`engagements/${eng.id}/plans/`, { method: "POST" }).then(plans.reload), "Plan generated")}>Generate EDP from approved snapshot</button>}
        </div>
        <Alert>{act.error || plans.error}</Alert>
        {(plans.data ?? []).map((p: any) => (
          <div key={p.id} className="ind">
            <div className="row"><strong>{p.kind}{p.owner ? ` · ${p.owner}` : ""}</strong> v{p.version} <Badge tone={p.status === "approved" ? "green" : "grey"}>{statusLabel(p.status)}</Badge>
              {lead && p.status === "draft" && <button className="secondary" onClick={() => act.run(() => api(`engagements/${eng.id}/plans/${p.id}/approve/`, { method: "POST" }).then(() => { plans.reload(); base.reload(); info.reload(); }), "Approved: baseline locked, re-assessments scheduled")}>Approve</button>}
            </div>
            {[2, 3, 4, 5].map((st) => {
              const rows = p.actions.filter((a: any) => a.vcam_stage === st);
              return rows.length ? (
                <div key={st}><h4>{STAGES[st]}</h4>
                  <Table head={["Action", "Horizon", "Owner", "Due", "Status"]} rows={rows.map((a: any) => [a.title, a.horizon, a.owner || "—", a.target_date || "—",
                    isStaff() && can("assessor", "engagement_lead") ? (
                      <select aria-label={`Status of ${a.title}`} value={a.status} onChange={(e) => api(`engagements/${eng.id}/plans/${p.id}/actions/${a.id}/`, { method: "PATCH", body: { status: e.target.value } }).then(plans.reload)}>
                        {["planned", "in_progress", "done", "blocked"].map((s) => <option key={s}>{s}</option>)}
                      </select>) : a.status])} />
                </div>
              ) : null;
            })}
          </div>
        ))}
      </section>
      <section className="card">
        <h2>Readiness, baseline and impact</h2>
        <p>Operational Readiness Status: <Badge tone={info.data?.readiness === "Ready" ? "green" : "amber"}>{info.data?.readiness ?? "…"}</Badge></p>
        {base.data ? <p>Stage 1 baseline locked {niceDate(base.data.locked_at)}: EHI {round1(base.data.data.ehi)} · FRI {round1(base.data.data.fri)}</p> : <p className="muted">The baseline locks when the EDP is approved.</p>}
        <h4>Re-assessments</h4>
        <Table head={["Due", "When", "Done"]} rows={(info.data?.reassessments ?? []).map((r: any) => [r.due_on, r.label, r.done ? "yes" : "no"])} />
        <h4>Impact scorecard</h4>
        <Table head={["Area", "Measure", "Value"]} rows={Object.entries(info.data?.impact ?? {}).flatMap(([a, vals]: any) => Object.entries(vals).map(([k, v]: any) => [a, k.replace(/_/g, " "), v === null || v === undefined ? "Not available" : Array.isArray(v) ? v.join(", ") || "—" : typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v) ? round1(v) : String(v)]))} />
      </section>
    </>
  );
}

/* ------------------------------------------------------------------ beneficiaries */
function People({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/beneficiaries/`);
  const lk = useLookups();
  const act = useAction();
  const add = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fm = e.currentTarget;
    const d: any = Object.fromEntries(new FormData(fm).entries());
    await act.run(() => api(`engagements/${eng.id}/beneficiaries/`, { body: { role: d.role, full_name: d.full_name, phone: d.phone, email: d.email, profile: { gender: d.gender || undefined, age_band: d.age_band || undefined } } }).then(() => { fm.reset(); list.reload(); }));
  };
  const competency = async (b: any) => {
    const raw = await ask("Competency scores", { message: "Element scores from 0 to 5, separated by commas.", placeholder: "sorting=3, safety=2, scales=1", confirm: "Record" });
    if (raw === null) return;
    const scores = Object.fromEntries(raw.split(",").map((p) => p.split("=").map((x) => x.trim())).filter((p) => p[0] && p[1] !== undefined).map(([k, v]) => [k, Number(v)]));
    return act.run(() => api(`engagements/${eng.id}/beneficiaries/${b.id}/competency/`, { body: { scores, framework: "general", method: "observation" } }), "Competency recorded");
  };
  return (
    <section className="card">
      <h2>Beneficiaries</h2>
      <p className="muted">Personal profiles are visible to the programme team only. Cohort figures appear in reports only above the minimum cohort size.</p>
      <form className="grid4" onSubmit={add}>
        <Field label="Name"><input name="full_name" /></Field>
        <Field label="Role"><select name="role" defaultValue="worker">{lk.list("beneficiary_role").map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}</select></Field>
        <Field label="Phone"><input name="phone" /></Field>
        <Field label="Email"><input name="email" type="email" /></Field>
        <Field label="Gender (optional)"><select name="gender"><option value="">—</option><option value="female">Female</option><option value="male">Male</option><option value="other">Another description</option><option value="pns">Prefer not to say</option></select></Field>
        <Field label="Age band"><select name="age_band"><option value="">—</option><option>18-24</option><option>25-35</option><option>36-45</option><option>46-59</option><option>60+</option></select></Field>
        <div><button disabled={act.busy}>Enrol</button></div>
      </form>
      <Alert>{act.error || list.error}</Alert>
      <span className="muted">{act.note}</span>
      <Table head={["Reference", "Name", "Role", "Consent", ""]} rows={(list.data ?? []).map((b) => [b.reference, b.full_name || "—", b.role, b.consent?.given ? "given" : "—",
        <span><button className="link" onClick={() => competency(b)}>Competency</button> <button className="link" onClick={() => act.run(() => api(`engagements/${eng.id}/beneficiaries/${b.id}/idp/`, { method: "POST" }), "IDP generated")}>Create IDP</button></span>])} />
    </section>
  );
}

/* ------------------------------------------------------------------ imports and hand-off */
function Integrations({ eng }: { eng: any }) {
  const act = useAction();
  const [out, setOut] = useState<any>(null);
  const sample = JSON.stringify({ schema_version: "1", rows: [{ period: "2026-03-01", material: "pet", tonnes_in: "10", tonnes_out: "7", residue: "1" }] }, null, 2);
  const run = (path: string, key: boolean) => async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const d: any = Object.fromEntries(new FormData(e.currentTarget).entries());
    let payload: any = {};
    try { payload = d.payload ? JSON.parse(d.payload) : {}; } catch { act.setError("The data is not valid JSON"); return; }
    const r = await act.run(() => api(path, { body: { kind: d.kind, source: d.source, payload, resolution: d.resolution }, headers: key ? { "Idempotency-Key": d.key } : undefined }));
    if (r) setOut(r);
  };
  return (
    <>
      <section className="card">
        <h2>Import (staged, validated, then committed)</h2>
        <p className="muted">Used for Elanora module feeds and as the manual fallback. Unknown schema versions and invalid values are rejected; existing periods need an explicit overwrite or skip; the same idempotency key is applied once.</p>
        <form onSubmit={run(`imports/validate/${eng.id}/`, false)}>
          <div className="grid4">
            <Field label="Kind"><select name="kind"><option value="material_flow">Material flow</option><option value="kpi">KPI observations</option><option value="evidence">Evidence records</option></select></Field>
            <Field label="Source"><input name="source" defaultValue="manual" /></Field>
            <Field label="Idempotency key"><input name="key" defaultValue={`import-${Date.now()}`} /></Field>
            <Field label="If a period exists"><select name="resolution"><option value="">Refuse</option><option value="overwrite">Overwrite</option><option value="skip">Skip</option></select></Field>
          </div>
          <Field label="Data (JSON, schema_version 1)"><textarea name="payload" rows={7} defaultValue={sample} /></Field>
          <div className="row">
            <button disabled={act.busy}>Validate only</button>
            <button type="button" className="secondary" disabled={act.busy} onClick={(e) => { const f = (e.target as HTMLElement).closest("form")!; const fd = new FormData(f); const d: any = Object.fromEntries(fd.entries());
              let payload: any; try { payload = JSON.parse(d.payload); } catch { act.setError("The data is not valid JSON"); return; }
              act.run(() => api(`imports/commit/${eng.id}/`, { body: { kind: d.kind, source: d.source, payload, resolution: d.resolution }, headers: { "Idempotency-Key": d.key } })).then((r) => r && setOut(r)); }}>Commit</button>
          </div>
        </form>
        <Alert>{act.error}</Alert>
        {out && <pre>{JSON.stringify(out, null, 2)}</pre>}
      </section>
      <FundingHandoff eng={eng} />
    </>
  );
}

function FundingHandoff({ eng }: { eng: any }) {
  const act = useAction();
  const [out, setOut] = useState<any>(null);
  return (
    <section className="card">
      <h2>Funding hand-off</h2>
      <p className="muted">Passes the gate checklist, FRI and conditions of an approved engagement to the grant pipeline. Idempotent per key.</p>
      <button disabled={act.busy || !can("engagement_lead")} onClick={() => act.run(() => api(`funding/handoff/${eng.id}/`, { body: {}, headers: { "Idempotency-Key": `handoff-${eng.id}-${eng.revision}` } }).then(setOut))}>Create hand-off</button>
      <Alert>{act.error}</Alert>
      {out && <pre>{JSON.stringify(out, null, 2)}</pre>}
    </section>
  );
}
