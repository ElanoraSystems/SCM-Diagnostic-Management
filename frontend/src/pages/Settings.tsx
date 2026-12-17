import { useMemo, useState } from "react";

import DataEditor, { FieldDef } from "../DataEditor";
import { api, invalidateLookups, useLoad, useLookups } from "../api";
import { Icon } from "../icons";
import { Alert, Badge, Field, PageHeader, GroupedTabs, STAGES, Table, statusLabel, ask, can, toast, useAction } from "../ui";
import { Companies, UsersAndAccess } from "./Admin";

const TABS: [string, string][] = [
  ["organisations", "Companies and funders"],
  ["people", "Users and access"],
  ["versions", "Versions"],
  ["indicators", "Indicators"],
  ["structure", "Scoring structure"],
  ["gates", "Funding gates"],
  ["questions", "Questionnaire"],
  ["rules", "Action rules"],
  ["legal", "Legal register"],
  ["reference", "Reference data"],
];
const CHECK = (on: boolean) => (on ? <Badge tone="green">Yes</Badge> : <span className="muted">—</span>);
const ACTIVE = (r: any) => (r.active ? <Badge tone="green">Active</Badge> : <Badge>Off</Badge>);
const trunc = (s: string, n = 90) => (s && s.length > n ? `${s.slice(0, n)}…` : s);

export default function Settings({ tab, onTab }: { tab?: string; onTab: (t: string) => void }) {
  const active = TABS.some(([k]) => k === tab) ? tab! : "organisations";
  const versions = useLoad<any[]>("settings/versions/");
  const [picked, setPicked] = useState<number | null>(null);
  const vlist = versions.data ?? [];
  const current = vlist.find((v) => v.id === picked) ?? vlist.find((v) => v.is_default) ?? vlist[0];
  const methodologyTab = !["organisations", "people", "versions", "reference"].includes(active);
  const admin = can("methodology_admin");

  return (
    <>
      <PageHeader
        title="Settings"
        sub="Everything the diagnostic is built from is data you can change here: who can use it, what is scored, which gates apply and what participants are asked."
      />
      <div className="card tight"><GroupedTabs active={active} onChange={onTab} groups={[
        { label: "People and access", tabs: TABS.filter(([k]) => ["organisations", "people"].includes(k)) },
        { label: "Methodology", tabs: TABS.filter(([k]) => ["versions", "indicators", "structure", "gates", "questions", "rules"].includes(k)) },
        { label: "Reference", tabs: TABS.filter(([k]) => ["legal", "reference"].includes(k)) },
      ]} /></div>

      {methodologyTab && current && (
        <div className="version-bar card tight">
          <label className="inline"><span className="muted">Methodology version</span>
            <select value={current.id} onChange={(e) => setPicked(Number(e.target.value))}>
              {vlist.map((v) => <option key={v.id} value={v.id}>{v.code}{v.is_default ? " (default)" : ""} · {v.status}</option>)}
            </select>
          </label>
          <Badge tone={current.editable ? "amber" : "green"}>{current.editable ? "Editable" : "Approved · read-only"}</Badge>
          {current.engagements > 0 && <span className="muted">{current.engagements} engagement{current.engagements === 1 ? "" : "s"} use this version. Approved and published results never change; engagements in progress follow edits.</span>}
        </div>
      )}

      {active === "organisations" && <Companies />}
      {active === "people" && <UsersAndAccess />}
      {active === "versions" && <Versions versions={vlist} reload={versions.reload} error={versions.error} admin={admin} onPick={(id) => { setPicked(id); onTab("indicators"); }} />}
      {methodologyTab && current && <MethodologyTabs tab={active} version={current.id} admin={admin} />}
      {active === "reference" && <Reference admin={admin} />}
    </>
  );
}

/* ------------------------------------------------------------------ versions */
function Versions({ versions, reload, error, admin, onPick }: { versions: any[]; reload: () => void; error: string; admin: boolean; onPick: (id: number) => void }) {
  const act = useAction();
  const newVersion = async (from: any) => {
    const code = await ask(`New version from ${from.code}`, { message: "Copies every indicator, gate, question and rule so you can change them without touching existing assessments.", placeholder: "e.g. 2.1.0", confirm: "Create version" });
    if (code) act.run(() => api("settings/versions/", { body: { from: from.id, code } }).then(reload), `Version ${code} created`);
  };
  const doAction = (v: any, action: string, ok: string) => act.run(() => api(`settings/versions/${v.id}/`, { method: "POST", body: { action } }).then(reload), ok);
  return (
    <section className="card">
      <h2>Methodology versions</h2>
      <p className="muted">A version is a complete, frozen definition of what is assessed. New engagements use the default version. Edit a draft or provisional version freely; once approved it is read-only, and you make changes by creating a new version.</p>
      <Alert>{error || act.error}</Alert>
      <Table
        head={["Version", "Status", "Used by", "Indicators", "Questions", "Gates", ""]}
        rows={versions.map((v) => [
          <strong>{v.code}</strong>,
          <span className="badges"><Badge tone={v.status === "approved" ? "green" : "amber"}>{statusLabel(v.status)}</Badge>{v.is_default && <Badge tone="blue">default for new work</Badge>}</span>,
          `${v.engagements} engagement${v.engagements === 1 ? "" : "s"}`, v.counts.indicators, v.counts.questions, v.counts.gates,
          <span className="cell-actions">
            <button className="link" onClick={() => onPick(v.id)}>Open</button>
            {admin && !v.is_default && <button className="link" onClick={() => doAction(v, "set_default", `${v.code} is now the default`)}>Make default</button>}
            {admin && v.editable && <button className="link" onClick={() => doAction(v, "approve", `${v.code} approved and locked`)}>Approve</button>}
            {admin && !v.editable && v.engagements === 0 && <button className="link" onClick={() => doAction(v, "reopen", `${v.code} reopened`)}>Reopen</button>}
            {admin && <button className="link" onClick={() => newVersion(v)}>New version</button>}
          </span>,
        ])}
      />
      {versions.filter((v) => v.programme).map((v) => <SiteSettings key={v.id} v={v} admin={admin} reload={reload} />)}
    </section>
  );
}

const DEFAULT_BARRIERS = [["permits", "Authorisation or permit outstanding"], ["host_agreement", "No signed host-site agreement"], ["equipment", "Equipment missing or broken"], ["power_water", "No reliable power or water"], ["security", "Site security"], ["offtake", "No buyer or offtake route"], ["transport", "Transport or distance to buyer"], ["skills", "Operator skills or supervision gap"]].map(([code, label]) => ({ code, label }));
const toLines = (items: any[]) => (items ?? []).map((x) => `${x.code} | ${x.label}`).join("\n");
const fromLines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
  const [code, ...rest] = l.split("|");
  return { code: code.trim(), label: rest.join("|").trim() };
});

/** Which authorisations a host site can hold and which barriers it can face, for one Programme Edition version. */
function SiteSettings({ v, admin, reload }: { v: any; admin: boolean; reload: () => void }) {
  const act = useAction();
  const cfg = v.programme_config ?? {};
  const [auth, setAuth] = useState(toLines(cfg.authorisations?.length ? cfg.authorisations : [{ code: "saps", label: "SAPS second-hand goods" }, { code: "municipal", label: "Municipal" }, { code: "waste", label: "Waste" }]));
  const [bar, setBar] = useState(toLines(cfg.barriers?.length ? cfg.barriers : DEFAULT_BARRIERS));
  const save = () => act.run(() => api(`settings/versions/${v.id}/`, { method: "PATCH", body: { programme_config: { authorisations: fromLines(auth), barriers: fromLines(bar) } } }).then(reload), "Site settings saved");
  return (
    <div className="card tight">
      <h3>Site settings for {v.code}</h3>
      <p className="muted">One per line as <code>code | label</code>. Codes are lower-case letters, digits or underscores. A code that sites already use cannot be removed.</p>
      <div className="form-grid">
        <Field label="Authorisations a site can hold"><textarea rows={5} value={auth} onChange={(e) => setAuth(e.target.value)} disabled={!admin || !v.editable} /></Field>
        <Field label="Barriers a site can face"><textarea rows={5} value={bar} onChange={(e) => setBar(e.target.value)} disabled={!admin || !v.editable} /></Field>
        <div className="form-actions span2">{admin && v.editable && <button onClick={save} disabled={act.busy}>Save site settings</button>}<Alert>{act.error}</Alert></div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ methodology editors */
function MethodologyTabs({ tab, version, admin }: { tab: string; version: number; admin: boolean }) {
  const doms = useLoad<any>(`settings/domains/?version=${version}`, [version]);
  const dims = useLoad<any>(`settings/dimensions/?version=${version}`, [version]);
  const domOpts: [string, string][] = (doms.data?.items ?? []).map((d: any) => [d.code, `${d.code} ${d.name}`]);
  const dimOpts: [string, string][] = (dims.data?.items ?? []).map((d: any) => [d.code, `${d.code} ${d.name}`]);
  const reloadStructure = () => { doms.reload(); dims.reload(); };
  const common = { version, canEdit: admin };

  if (tab === "indicators") return <Indicators {...common} domOpts={domOpts} dimOpts={dimOpts} />;
  if (tab === "gates") {
    return (
      <DataEditor {...common} area="gates" title="Funding eligibility gates" itemName="gate" allowDelete
        intro="Gates answer whether a funder can lawfully and prudently contract with the enterprise. They sit outside the health index. Add, rename or switch off gates; running engagements pick the change up, and a gate that has been used can only be switched off."
        fields={[
          { key: "code", label: "Code", createOnly: true, placeholder: "e.g. G9", hint: "Short and permanent" },
          { key: "name", label: "Name" },
          { key: "test", label: "The test: what must be true to pass", type: "textarea" },
          { key: "typical_evidence", label: "Typical evidence", type: "textarea" },
          { key: "active", label: "Active", type: "bool", hint: "Applied to new and in-progress engagements" },
        ]}
        newDefaults={{ active: true }}
        columns={[["Gate", (r) => <strong>{r.code}</strong>], ["Name", (r) => r.name], ["Test", (r) => trunc(r.test)], ["Typical evidence", (r) => trunc(r.typical_evidence, 60)], ["Status", ACTIVE]]} />
    );
  }
  if (tab === "structure") {
    return (
      <>
        <DataEditor {...common} area="domains" title="Domains" itemName="domain" allowDelete onChanged={reloadStructure}
          intro="The areas of the business that are assessed. The plain-language name is what participants and owners see."
          fields={[
            { key: "code", label: "Code", createOnly: true, placeholder: "e.g. D13" },
            { key: "name", label: "Name" },
            { key: "participant_name", label: "Plain-language name", hint: "Shown to participants and in the owner brief" },
            { key: "official_name", label: "Official name (optional)" },
          ]}
          columns={[["Code", (r) => <strong>{r.code}</strong>], ["Name", (r) => r.name], ["Plain-language name", (r) => r.participant_name || <span className="muted">not set</span>]]} />
        <DataEditor {...common} area="dimensions" title="Dimensions and weights" itemName="dimension" allowDelete onChanged={reloadStructure}
          intro="The lenses each domain is scored through. A dimension's weight is the default weight of its indicators; tick the box to apply a changed weight to all of them."
          fields={[
            { key: "code", label: "Code", createOnly: true, placeholder: "e.g. ESG" },
            { key: "name", label: "Name" },
            { key: "weight", label: "Weight", type: "number" },
            { key: "propagate_weight", label: "Apply to indicators", type: "bool", hint: "Update indicators that still use the old weight" },
          ]}
          columns={[["Code", (r) => <strong>{r.code}</strong>], ["Name", (r) => r.name], ["Weight", (r) => r.weight]]} />
        <DataEditor {...common} area="bands" title="Classification bands" itemName="band" allowDelete
          intro="The health index lands in one band; the lower bound is inclusive. There must always be a band that starts at 0."
          fields={[
            { key: "name", label: "Name" },
            { key: "lower", label: "Starts at (0–99.9)", type: "number" },
            { key: "horizon", label: "Action horizon", placeholder: "e.g. 30 – 90 days" },
            { key: "meaning", label: "What it means", type: "textarea" },
          ]}
          columns={[["Starts at", (r) => <strong>{r.lower}</strong>], ["Band", (r) => r.name], ["Horizon", (r) => r.horizon], ["Meaning", (r) => trunc(r.meaning, 80)]]} />
        <DataEditor {...common} area="segments" title="Segments" itemName="segment" allowDelete
          intro="The kinds of waste-sector enterprise. These are the choices offered when creating an engagement."
          fields={[
            { key: "code", label: "Code", createOnly: true, placeholder: "e.g. S10" },
            { key: "name", label: "Name" },
            { key: "profile", label: "Profile", type: "textarea" },
            { key: "emphasis", label: "Assessment emphasis", type: "textarea" },
          ]}
          columns={[["Code", (r) => <strong>{r.code}</strong>], ["Name", (r) => r.name], ["Profile", (r) => trunc(r.profile, 80)]]} />
        <DataEditor {...common} area="size-classes" title="Sectors and size classes" itemName="size limit" allowDelete
          intro="The sectors offered on a new engagement and the limits that decide whether an enterprise is micro, small or medium."
          fields={[
            { key: "sector", label: "Sector" },
            { key: "size_class", label: "Size class", type: "select", options: [["micro", "Micro"], ["small", "Small"], ["medium", "Medium"]] },
            { key: "max_fte", label: "Up to (employees)", type: "number" },
            { key: "max_turnover_zar", label: "Up to (annual turnover, R)", type: "number" },
          ]}
          columns={[["Sector", (r) => r.sector], ["Class", (r) => r.size_class], ["Employees up to", (r) => r.max_fte], ["Turnover up to (R)", (r) => Number(r.max_turnover_zar).toLocaleString("en-ZA")]]} />
      </>
    );
  }
  if (tab === "questions") return <Questions {...common} />;
  if (tab === "rules") return <Rules {...common} />;
  if (tab === "legal") return <Legal {...common} />;
  return null;
}

function Indicators({ version, canEdit, domOpts, dimOpts }: { version: number; canEdit: boolean; domOpts: [string, string][]; dimOpts: [string, string][] }) {
  const [dom, setDom] = useState("");
  const nameOf = (opts: [string, string][], code: string) => (opts.find(([c]) => c === code)?.[1] ?? code).replace(`${code} `, "");
  return (
    <>
    <details className="legend" open>
      <summary>How to read an indicator code</summary>
      <p className="muted">A code such as <strong>D01-C</strong> has two parts: <strong>D01</strong> is the business area ({nameOf(domOpts, "D01")}) and <strong>C</strong> is the dimension it is judged on ({nameOf(dimOpts, "C")}). There are {domOpts.length} areas and {dimOpts.length} dimensions, so {domOpts.length * dimOpts.length} indicators. The dimensions always appear in this order:</p>
      <ol className="lens-key">{dimOpts.map(([c, label]) => <li key={c}><strong>{c}</strong> {label.replace(`${c} `, "")}</li>)}</ol>
    </details>
    <DataEditor version={version} canEdit={canEdit} area="indicators" title="Indicators: what is scored" itemName="indicator" allowDelete
      intro="Each indicator is scored 0–5 against the anchors below, with evidence graded A–D. Critical indicators cap the classification when they score 0 or 1. Switch an indicator off to take it out of assessments; it cannot be deleted once scored."
      filter={(r) => !dom || r.domain === dom}
      filters={
        <div className="chips">
          <button className={dom === "" ? "chip on" : "chip"} onClick={() => setDom("")}>All domains</button>
          {domOpts.map(([c]) => <button key={c} className={dom === c ? "chip on" : "chip"} onClick={() => setDom(c)}>{c}</button>)}
        </div>
      }
      fields={[
        { key: "domain", label: "Domain", type: "select", options: domOpts, createOnly: true },
        { key: "dimension", label: "Dimension", type: "select", options: dimOpts, createOnly: true },
        { key: "title", label: "Title", full: true },
        { key: "question", label: "Assessor guidance", type: "textarea", hint: "The question or test the assessor applies" },
        { key: "weight", label: "Weight", type: "number" },
        { key: "critical", label: "Critical", type: "bool", hint: "Critical indicator: a score of 0 or 1 at Grade A/B caps the classification" },
        { key: "rapid_screen", label: "Rapid Screen", type: "bool", hint: "Included in the Tier 1 Rapid Screen" },
        { key: "fri_member", label: "FRI", type: "bool", hint: "Counts towards the Funding Readiness Index" },
        { key: "active", label: "Active", type: "bool", hint: "Included in assessments" },
        { key: "anchors", label: "Score anchors: what each maturity level looks like", type: "anchors" },
        { key: "evidence_checklist", label: "Evidence to look for", type: "lines", hint: "One item per line" },
        { key: "overlaps_excluded", label: "Overlap note (optional)", type: "textarea" },
      ]}
      newDefaults={{ active: true, weight: "", critical: false }}
      columns={[["Indicator", (r) => <><strong>{r.title}</strong> <small className="code">{r.code}</small></>],
        ["Area", (r) => <>{nameOf(domOpts, r.domain)} <small className="code">{r.domain}</small></>],
        ["Dimension", (r) => <>{nameOf(dimOpts, r.dimension)} <small className="code">{r.dimension}</small></>], ["Weight", (r) => r.weight],
        ["Flags", (r) => <span className="badges">{r.critical && <Badge tone="red">▲ critical</Badge>}{r.rapid_screen && <Badge tone="blue">Rapid</Badge>}{r.fri_member && <Badge>FRI</Badge>}</span>],
        ["Status", ACTIVE]]} />
    </>
  );
}

const PARTS: [string, string][] = [["A", "A About you"], ["B", "B Your business"], ["C", "C Your numbers"], ["D", "D Papers and funding"], ["E", "E Your site"], ["F", "F Challenges and dreams"]];

function Questions({ version, canEdit }: { version: number; canEdit: boolean }) {
  const [part, setPart] = useState("");
  const lk = useLookups();
  const langs: [string, string][] = lk.list("language").filter((l) => l.code !== "en").map((l) => [l.code, l.label]);
  const sections = useLoad<any>(`settings/questions/?version=${version}`, [version]);
  const sectionList = useMemo(() => [...new Set<string>((sections.data?.items ?? []).map((q: any) => q.section))], [sections.data]);
  return (
    <DataEditor version={version} canEdit={canEdit} area="questions" title="Participant questionnaire" itemName="question" allowDelete onChanged={sections.reload}
      intro="The questions participants answer themselves. Part B2 holds the plain-language version of every indicator. Part G (officer-only) is never shown. Changes appear to participants straight away; answers already given are kept."
      filter={(r) => !part || r.part === part}
      filters={
        <div className="chips">
          <button className={part === "" ? "chip on" : "chip"} onClick={() => setPart("")}>All parts</button>
          {PARTS.map(([c, l]) => <button key={c} className={part === c ? "chip on" : "chip"} onClick={() => setPart(c)}>{l}</button>)}
        </div>
      }
      fields={[
        { key: "code", label: "Code", createOnly: true, placeholder: "e.g. A1.nickname", hint: "Permanent: answers are stored against it" },
        { key: "part", label: "Part", type: "select", options: PARTS },
        { key: "section", label: "Section", placeholder: sectionList[0] ?? "A1 Personal information" },
        { key: "type", label: "Answer type", type: "select", options: [["text", "Text"], ["number", "Number"], ["money", "Money (R)"], ["kg", "Weight (kg)"], ["date", "Date"], ["choice", "Choose one"], ["scale", "Choose one (scale)"], ["multi", "Choose several"]] },
        { key: "text", label: "Question", type: "textarea", full: true },
        { key: "options", label: "Answer options", type: "options", hint: "For choice, scale and multi: one per line as  value | label" },
        { key: "unit", label: "Unit (optional)", placeholder: "R, kg, days" },
        { key: "indicator_code", label: "Indicator it evidences (optional)", placeholder: "e.g. D05-I", hint: "Links the answer to that indicator in the assessor's workspace" },
        { key: "order", label: "Order", type: "number" },
        { key: "optional", label: "Optional", type: "bool", hint: "The participant may skip it" },
        { key: "special", label: "Special", type: "bool", hint: "Special personal information: asked only with its own consent" },
        { key: "personal", label: "Personal", type: "bool", hint: "Personal data, kept private" },
        { key: "estimate", label: "Estimate", type: "bool", hint: "Allow marking a figure as an estimate" },
        { key: "rapid", label: "Rapid", type: "bool", hint: "Shown in a Rapid Screen" },
        { key: "active", label: "Active", type: "bool", hint: "Shown to participants" },
        { key: "translations", label: "Other languages", type: "translations", options: langs, hint: "A language appears in the participant's language picker only once at least one question has a translation." },
      ]}
      newDefaults={{ part: "A", type: "text", active: true, order: 9999, translations: {} }}
      columns={[["Code", (r) => <code>{r.code}</code>], ["Part", (r) => r.part], ["Question", (r) => trunc(r.text, 80)], ["Type", (r) => r.type],
        ["Flags", (r) => <span className="badges">{r.optional && <Badge>optional</Badge>}{r.special && <Badge tone="amber">special</Badge>}{r.indicator_code && <Badge tone="blue">{r.indicator_code}</Badge>}{Object.keys(r.translations ?? {}).length > 0 && <Badge>{Object.keys(r.translations).join(" ")}</Badge>}</span>], ["Status", ACTIVE]]} />
  );
}

function Rules({ version, canEdit }: { version: number; canEdit: boolean }) {
  return (
    <DataEditor version={version} canEdit={canEdit} area="action-rules" title="Action rules: what gets recommended" itemName="rule" allowDelete
      intro="When an indicator scores within a rule's levels, the recommendation engine proposes that action, tagged to its VCAM stage. Containment rules fire first for critical gaps. Rules for resources need a validated cause, so low scores alone never trigger a purchase."
      fields={[
        { key: "code", label: "Code", createOnly: true, placeholder: "e.g. GEN-D03-G-1" },
        { key: "indicator_code", label: "Indicator", placeholder: "e.g. D03-G" },
        { key: "level_min", label: "From score", type: "number" },
        { key: "level_max", label: "To score", type: "number" },
        { key: "vcam_stage", label: "VCAM stage", type: "select", options: Object.entries(STAGES) as [string, string][] },
        { key: "trigger", label: "Trigger (when it applies)", type: "textarea" },
        { key: "investigate", label: "What to investigate first", type: "textarea" },
        { key: "action", label: "Recommended action", type: "textarea" },
        { key: "success_kpi", label: "Success measure" },
        { key: "containment", label: "Containment", type: "bool", hint: "A containment rule: stop the harm immediately" },
        { key: "containment_action", label: "Containment action", type: "textarea" },
        { key: "requires_validated_cause", label: "Needs a validated cause", type: "bool", hint: "Never recommend spend on a low score alone" },
        { key: "equipment_risk", label: "Injury-risk equipment", type: "bool", hint: "Needs evidenced operator competency first" },
        { key: "market_linkage", label: "Market linkage", type: "bool", hint: "Needs evidence of offtaker quality first" },
        { key: "status", label: "Status", type: "select", options: [["provisional", "Provisional"], ["approved", "Approved"]] },
      ]}
      newDefaults={{ level_min: 0, level_max: 2, vcam_stage: "3", status: "provisional" }}
      columns={[["Code", (r) => <code>{r.code}</code>], ["Indicator", (r) => r.indicator_code], ["Scores", (r) => `${r.level_min}–${r.level_max}`], ["Stage", (r) => r.vcam_stage],
        ["Action", (r) => trunc(r.action, 70)], ["Flags", (r) => <span className="badges">{r.containment && <Badge tone="red">containment</Badge>}{r.requires_validated_cause && <Badge tone="amber">needs cause</Badge>}</span>], ["Status", (r) => <Badge tone={r.status === "approved" ? "green" : "amber"}>{r.status}</Badge>]]} />
  );
}

function Legal({ version, canEdit }: { version: number; canEdit: boolean }) {
  return (
    <DataEditor version={version} canEdit={canEdit} area="legal-register" title="Legal register" itemName="entry" allowDelete
      intro="The laws and standards the diagnostic tests. Final publication of a report is blocked until every entry that drives a gate or a cap has been reviewed by a qualified person. Editing an entry resets its review."
      fields={[
        { key: "instrument", label: "Instrument", type: "textarea", full: true },
        { key: "relevance", label: "Relevance to waste enterprises", type: "textarea" },
        { key: "linked", label: "Linked indicators and gates", placeholder: "e.g. D10-G, G5", hint: "Leave empty if it does not drive a gate or cap" },
        { key: "status", label: "Legal status", placeholder: "e.g. In force" },
      ]}
      columns={[["Instrument", (r) => trunc(r.instrument, 80)], ["Linked to", (r) => r.linked || <span className="muted">—</span>],
        ["Review", (r) => <Badge tone={r.review_status === "reviewed" ? "green" : "amber"}>{r.review_status}</Badge>]]}
      rowActions={(r, reload) => canEdit && r.review_status !== "reviewed" ? (
        <button className="link" onClick={() => api(`settings/legal-register/${r.id}/review/`, { method: "POST" }).then(() => { toast("Marked as reviewed"); reload(); }).catch((e) => toast(e.message, "error"))}>Mark reviewed</button>) : null} />
  );
}

/* ------------------------------------------------------------------ reference data */
const LISTS: [string, string][] = [["evidence_kind", "Evidence types"], ["evidence_access", "Evidence access levels"], ["material", "Waste materials"], ["beneficiary_role", "Beneficiary roles"], ["language", "Questionnaire languages"]];

function Reference({ admin }: { admin: boolean }) {
  const [list, setList] = useState("evidence_kind");
  return (
    <>
      <DataEditor area="lookups" canEdit={admin} title="Dropdown lists" itemName="entry" allowDelete onChanged={invalidateLookups}
        intro="These lists feed the dropdowns across the app: evidence types, materials in the material-flow records, roles, and questionnaire languages. Switch an entry off to hide it without losing past records."
        filter={(r) => r.list_key === list}
        filters={<div className="chips">{LISTS.map(([k, l]) => <button key={k} className={list === k ? "chip on" : "chip"} onClick={() => setList(k)}>{l}</button>)}</div>}
        fields={[
          { key: "list_key", label: "List", type: "select", options: LISTS, createOnly: true },
          { key: "code", label: "Code", createOnly: true, hint: "Permanent, no spaces" },
          { key: "label", label: "Label shown to people" },
          { key: "order", label: "Order", type: "number" },
          { key: "active", label: "Active", type: "bool", hint: "Offered in dropdowns" },
        ]}
        newDefaults={{ list_key: list, active: true, order: 99 }}
        columns={[["Label", (r) => <strong>{r.label}</strong>], ["Code", (r) => <code>{r.code}</code>], ["Order", (r) => r.order], ["Status", ACTIVE]]} />
      <DataEditor area="kpis" canEdit={admin} title="KPI dictionary" itemName="KPI" allowDelete onChanged={invalidateLookups}
        intro="The performance measures that can be recorded, with their unit and which direction is better. Add the KPIs your programme tracks."
        fields={[
          { key: "code", label: "Code", createOnly: true, placeholder: "e.g. water_use" },
          { key: "name", label: "Name" },
          { key: "unit", label: "Unit", placeholder: "%, R/t, days" },
          { key: "direction", label: "Better when", type: "select", options: [["higher", "Higher"], ["lower", "Lower"], ["zero", "Closer to zero"]] },
          { key: "indicators", label: "Indicators it evidences", type: "strlist", hint: "Comma separated, e.g. D05-E, D10-V" },
          { key: "active", label: "Active", type: "bool", hint: "Available when recording KPIs" },
        ]}
        newDefaults={{ direction: "higher", active: true }}
        columns={[["KPI", (r) => <strong>{r.name}</strong>], ["Unit", (r) => r.unit], ["Better when", (r) => r.direction], ["Evidences", (r) => (r.indicators ?? []).join(", ")], ["Status", ACTIVE]]} />
    </>
  );
}
