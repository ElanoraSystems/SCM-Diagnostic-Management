import { FormEvent, useMemo, useState } from "react";

import { api, download, useLoad } from "../api";
import { Alert, Badge, Field, Table, Tabs, can, useAction } from "../ui";

const DIM: Record<string, string> = { SA: "Strategic alignment", G: "Governance", C: "Capability", E: "Execution", I: "Intelligence", V: "Value" };

export default function Workspace({ eng, reloadEng }: { eng: any; reloadEng: () => void }) {
  const [tab, setTab] = useState("scoring");
  return (
    <>
      <Tabs tabs={[["scoring", "Scoring"], ["evidence", "Evidence"], ["gates", "Gates and funding"]]} active={tab} onChange={setTab} />
      {tab === "scoring" && <Scoring eng={eng} reloadEng={reloadEng} />}
      {tab === "evidence" && <Evidence eng={eng} />}
      {tab === "gates" && <Gates eng={eng} />}
    </>
  );
}

function Scoring({ eng, reloadEng }: { eng: any; reloadEng: () => void }) {
  const cat = useLoad<any>("methodology/current/");
  const resp = useLoad<any[]>(`engagements/${eng.id}/responses/`);
  const [domain, setDomain] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const editable = ["draft", "returned"].includes(eng.status) && can("assessor", "engagement_lead");
  const byCode = useMemo(() => Object.fromEntries((resp.data ?? []).map((r) => [r.code, r])), [resp.data]);
  const order = Object.keys(DIM);
  const inds: any[] = (cat.data?.indicators ?? [])
    .filter((i: any) => eng.tier !== 1 || i.rapid_screen)
    .sort((a: any, b: any) => a.domain.localeCompare(b.domain) || order.indexOf(a.dimension) - order.indexOf(b.dimension));
  const domains = [...new Set(inds.map((i) => i.domain))];
  const cur = domain || domains[0];
  const stats = (d: string) => {
    const rows = inds.filter((i) => i.domain === d);
    const done = rows.filter((i) => byCode[i.code]?.score !== null && byCode[i.code]?.score !== undefined).length;
    return `${done}/${rows.length}`;
  };
  return (
    <section className="card">
      <Alert>{cat.error || resp.error}</Alert>
      {!editable && <Alert tone="info">This engagement is {eng.status.replace("_", " ")}; scores are read-only.</Alert>}
      <div className="chips">
        {domains.map((d) => (
          <button key={d} className={d === cur ? "chip on" : "chip"} onClick={() => setDomain(d)}>
            {d} <small>{stats(d)}</small>
          </button>
        ))}
      </div>
      <label className="inline"><input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} /> Show only indicators without evidence</label>
      {inds.filter((i) => i.domain === cur).map((i) => {
        const r = byCode[i.code];
        if (!r || (onlyMissing && r.evidence.length)) return null;
        return <IndicatorRow key={i.code + r.revision} eng={eng} ind={i} resp={r} editable={editable} onSaved={() => { resp.reload(); reloadEng(); }} />;
      })}
    </section>
  );
}

function IndicatorRow({ eng, ind, resp, editable, onSaved }: any) {
  const [score, setScore] = useState<number | null>(resp.score);
  const [grade, setGrade] = useState<string>(resp.grade);
  const [rationale, setRationale] = useState<string>(resp.rationale);
  const [target, setTarget] = useState<number | null>(resp.target);
  const [na, setNa] = useState<boolean>(resp.not_applicable);
  const [naWhy, setNaWhy] = useState<string>(resp.na_rationale);
  const [flag, setFlag] = useState<boolean>(resp.red_flag);
  const act = useAction();
  const anchor = ind.anchors?.find?.((a: any) => a.score === score || a.level === score);
  const save = () =>
    act.run(
      () => api(`engagements/${eng.id}/responses/${ind.code}/`, {
        method: "PUT",
        body: { score: na ? null : score, grade: na ? "" : grade, rationale, target, not_applicable: na, na_rationale: naWhy, red_flag: flag, revision: resp.revision },
      }).then(onSaved),
      "Saved",
    );
  return (
    <div className={`ind ${ind.critical ? "critical" : ""}`}>
      <div className="row">
        <strong>{ind.code}</strong> <span>{ind.title}</span>
        {ind.critical && <Badge tone="red">▲ critical</Badge>}
        <Badge tone="grey">{DIM[ind.dimension]}</Badge>
        {resp.evidence.length > 0 && <Badge tone="blue">{resp.evidence.length} evidence</Badge>}
      </div>
      {ind.question && <p className="muted">{ind.question}</p>}
      {resp.participant_answer && (
        <p className="selfreport">Participant said: <strong>{String(resp.participant_answer.answer)}</strong> ({resp.participant_answer.mode}) — self-reported, not a score.</p>
      )}
      <div className="scores" role="radiogroup" aria-label={`Score for ${ind.code}`}>
        {[0, 1, 2, 3, 4, 5].map((s) => (
          <button key={s} role="radio" aria-checked={score === s} disabled={!editable || na} className={score === s ? "score on" : "score"} onClick={() => setScore(s)} title={ind.anchors?.[s]?.description}>
            {s}
          </button>
        ))}
        <button disabled={!editable} className="score" onClick={() => setScore(null)} title="Clear: missing is never zero">—</button>
      </div>
      {anchor && <p className="muted">{anchor.label ?? ""} {anchor.description ?? ""}</p>}
      <div className="grid4">
        <Field label="Evidence grade">
          <select disabled={!editable || na} value={grade} onChange={(e) => setGrade(e.target.value)}>
            <option value="">—</option>
            <option value="A">A: two or more sources, one documentary</option>
            <option value="B">B: one reliable document or observation</option>
            <option value="C">C: interview only (provisional)</option>
            <option value="D">D: insufficient (no score)</option>
          </select>
        </Field>
        <Field label="Target">
          <select disabled={!editable} value={target ?? ""} onChange={(e) => setTarget(e.target.value === "" ? null : Number(e.target.value))}>
            <option value="">—</option>
            {[0, 1, 2, 3, 4, 5].map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <label className="inline"><input type="checkbox" disabled={!editable} checked={flag} onChange={(e) => setFlag(e.target.checked)} /> Critical red flag</label>
        <label className="inline"><input type="checkbox" disabled={!editable} checked={na} onChange={(e) => setNa(e.target.checked)} /> Not applicable</label>
      </div>
      {na && (
        <Field label="Why is this not applicable?" hint={resp.na_approved ? "Approved by the engagement lead" : "Needs engagement lead approval before it leaves the domain"}>
          <input disabled={!editable} value={naWhy} onChange={(e) => setNaWhy(e.target.value)} />
        </Field>
      )}
      <Field label="Rationale"><textarea disabled={!editable} value={rationale} onChange={(e) => setRationale(e.target.value)} rows={2} /></Field>
      <div className="row">
        {editable && <button onClick={save} disabled={act.busy}>Save</button>}
        {na && !resp.na_approved && can("engagement_lead") && (
          <button className="secondary" onClick={() => act.run(() => api(`engagements/${eng.id}/responses/${ind.code}/approve-na/`, { method: "POST" }).then(onSaved), "N/A approved")}>Approve N/A</button>
        )}
        <span className="muted">{act.note}</span>
        <Alert>{act.error}</Alert>
      </div>
    </div>
  );
}

function Evidence({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/evidence/`);
  const act = useAction();
  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const codes = String(f.get("responses") || "").split(",").map((s) => s.trim()).filter(Boolean);
    f.delete("responses");
    codes.forEach((c) => f.append("responses", c));
    if (!(f.get("file") as File)?.size) f.delete("file");
    await act.run(() => api(`engagements/${eng.id}/evidence/`, { form: f }).then(() => { form.reset(); list.reload(); }), "Uploaded");
  }
  return (
    <section className="card">
      <h2>Evidence register</h2>
      {can("assessor", "engagement_lead", "reviewer") && (
        <form className="grid2" onSubmit={upload}>
          <Field label="Title"><input name="title" required /></Field>
          <Field label="Type">
            <select name="kind"><option value="document">Document</option><option value="observation">Observation</option><option value="interview">Interview</option><option value="photo">Photo</option><option value="record">System record</option></select>
          </Field>
          <Field label="Grade"><select name="grade" defaultValue="B"><option>A</option><option>B</option><option>C</option><option>D</option></select></Field>
          <Field label="Access"><select name="access" defaultValue="confidential"><option value="open">Open</option><option value="confidential">Confidential</option><option value="restricted">Restricted (personal data)</option></select></Field>
          <Field label="Source"><input name="source" /></Field>
          <Field label="Date"><input name="evidence_date" type="date" /></Field>
          <Field label="Linked indicators" hint="Codes separated by commas, e.g. D02-G, D03-G"><input name="responses" /></Field>
          <Field label="File (PDF, image, DOCX, XLSX, CSV; up to 10 MB)"><input name="file" type="file" /></Field>
          <div><button disabled={act.busy}>Add evidence</button> <span className="muted">{act.note}</span></div>
          <Alert>{act.error}</Alert>
        </form>
      )}
      <Alert>{list.error}</Alert>
      <Table
        head={["#", "Title", "Type", "Grade", "Linked to", "Verified", ""]}
        rows={(list.data ?? []).map((e) => [
          e.id, e.title, e.kind, e.grade, e.responses.join(", ") || "—",
          e.verified ? <Badge tone="green">verified</Badge> : can("reviewer", "engagement_lead") ? (
            <button className="link" onClick={() => api(`engagements/${eng.id}/evidence/${e.id}/verify/`, { method: "POST" }).then(list.reload)}>Verify</button>
          ) : "no",
          e.file_name ? <button className="link" onClick={() => download(`engagements/${eng.id}/evidence/${e.id}/download/`, e.file_name)}>Download</button> : "",
        ])}
      />
    </section>
  );
}

function Gates({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/gates/`);
  const editable = ["draft", "returned"].includes(eng.status) && can("assessor", "engagement_lead");
  return (
    <section className="card">
      <h2>Eligibility gates</h2>
      <p className="muted">Gates sit outside the EHI: they answer whether a funder can lawfully and prudently contract with the enterprise. A gate marked pass needs linked evidence before final publication.</p>
      <Alert>{list.error}</Alert>
      {(list.data ?? []).map((g) => <GateRow key={g.code + g.status} eng={eng} g={g} editable={editable} onSaved={list.reload} />)}
    </section>
  );
}

function GateRow({ eng, g, editable, onSaved }: any) {
  const [status, setStatus] = useState(g.status);
  const [cond, setCond] = useState(g.condition_text);
  const [due, setDue] = useState(g.due_date ?? "");
  const [ev, setEv] = useState((g.evidence ?? []).join(", "));
  const act = useAction();
  const save = () =>
    act.run(
      () => api(`engagements/${eng.id}/gates/${g.code}/`, {
        method: "PUT",
        body: { status, condition_text: cond, due_date: due || null, evidence: ev.split(",").map((x: string) => Number(x.trim())).filter(Boolean) },
      }).then(onSaved),
      "Saved",
    );
  return (
    <div className="ind">
      <div className="row"><strong>{g.code}</strong> <span>{g.name}</span></div>
      <p className="muted">{g.test}</p>
      <div className="grid4">
        <Field label="Status">
          <select disabled={!editable} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="pending">Pending</option><option value="pass">Pass</option><option value="conditional">Remediable with condition</option><option value="fail">Fail</option>
          </select>
        </Field>
        <Field label="Condition"><input disabled={!editable} value={cond} onChange={(e) => setCond(e.target.value)} /></Field>
        <Field label="Due"><input disabled={!editable} type="date" value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <Field label="Evidence ids"><input disabled={!editable} value={ev} onChange={(e) => setEv(e.target.value)} /></Field>
      </div>
      {editable && <button onClick={save} disabled={act.busy}>Save gate</button>}
      <span className="muted"> {act.note}</span>
      <Alert>{act.error}</Alert>
    </div>
  );
}
