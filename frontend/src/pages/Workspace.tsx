import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { api, download, errText, niceDate, useLoad, useLookups } from "../api";
import { Icon } from "../icons";
import { Coverage } from "./Invitations";
import { Alert, ask, Badge, EmptyState, Field, GroupedTabs, Skeleton, Table, TabState, can, goTo, peekFocus, useAction, useFocusTarget, useGuided, Term, statusLabel } from "../ui";
import { ComplianceTracker, EvidenceRequests, Governance, MarketMap, ProgrammeSites, QualitativeThemes, Roadmap, Spend } from "./Additions";

const ANSWER_WORD: Record<string, string> = { yes: "Yes", partly: "Partly / sometimes", no: "No", dk: "Don't know", na: "Doesn't apply" };

const STATE_LABEL: Record<TabState, string> = { empty: "Not started", started: "In progress", done: "Complete" };
const STATE_TONE: Record<TabState, string> = { empty: "grey", started: "amber", done: "green" };

/** What is filled in and what blocks approval, in one place. Counts come from the server so they match the review checks. */
function ReadinessPanel({ eng, data, openTab }: { eng: any; data: any; openTab: (k: string) => void }) {
  if (!data) return null;
  const secs: any[] = data.sections ?? [];
  const required = secs.filter((x) => !x.optional);
  const done = required.filter((x) => x.state === "done").length;
  const blockers: any[] = data.blockers ?? [];
  const ready = done === required.length && blockers.length === 0;
  return (
    <details className="card readiness">
      <summary>
        <span>Before this goes for review</span>
        <Badge tone={(done === required.length ? "green" : "amber") + " plain"}>{done} of {required.length} required sections complete</Badge>
        <Badge tone={(blockers.length ? "red" : "green") + " plain"}>{blockers.length ? `${blockers.length} check${blockers.length === 1 ? "" : "s"} blocking approval` : "no approval blockers"}</Badge>
      </summary>
      <ul>
        {secs.map((x) => (
          <li key={x.tab}>
            <span className="state"><Badge tone={STATE_TONE[x.state as TabState] + " plain"}>{STATE_LABEL[x.state as TabState]}</Badge></span>
            <div><button className="link" onClick={() => openTab(x.tab)}>{x.label}</button> <span className="muted">{x.summary}{x.optional ? " · optional" : ""}</span></div>
          </li>
        ))}
      </ul>
      {blockers.length > 0 && (
        <>
          <h4>Checks that block approval</h4>
          <ul>{blockers.slice(0, 6).map((b, i) => <li key={i}><span className="state"><Badge tone="amber plain">{b.code.replace(/_/g, " ")}</Badge></span><div>{b.message}</div></li>)}</ul>
          {blockers.length > 6 && <p className="muted">and {blockers.length - 6} more.</p>}
          <p><button className="link" onClick={() => goTo(`/e/${eng.id}/review`)}>Open the review page for links to each item</button></p>
        </>
      )}
    </details>
  );
}

export default function Workspace({ eng, reloadEng }: { eng: any; reloadEng: () => void }) {
  const [tab, setTab] = useState(() => {
    if (peekFocus("gate:") !== null) return "gates";
    try { const t = sessionStorage.getItem("scm.workspaceTab"); sessionStorage.removeItem("scm.workspaceTab"); if (t) return t; } catch { /* ignore */ }
    return "scoring";
  });
  const [guided] = useGuided();
  const [more, setMore] = useState(false);
  const ready = useLoad<any>(`engagements/${eng.id}/section-readiness/`, [tab, eng.status, eng.revision]);
  const states = Object.fromEntries((ready.data?.sections ?? []).map((x: any) => [x.tab, x.state])) as Record<string, TabState>;
  const prog = eng.edition === "programme";
  const groups = [
    { label: "Score and evidence", tabs: [["scoring", "Scoring"], ["evidence", "Evidence"], ...(eng.purpose === "risk" ? [] : [["gates", "Gates and funding"]])] as [string, string][] },
    { label: "Plan and govern", tabs: [["governance", "Governance pack"], ["roadmap", "Roadmap"], ["spend", "Spend and unit costs"], ["qualitative", "Qualitative themes"]] as [string, string][] },
    { label: prog ? "Sites and market" : "Market", tabs: (prog ? [["sites", "Sites"], ["compliance", "Compliance tracker"], ["market", "Market mapping"]] : [["market", "Market and economics"]]) as [string, string][] },
  ];
  const hideAdvanced = guided && !more && groups[0].tabs.some(([k]) => k === tab);
  return (
    <>
      <ReadinessPanel eng={eng} data={ready.data} openTab={setTab} />
      <div className="card tight sticky-tabs"><GroupedTabs groups={hideAdvanced ? groups.slice(0, 1) : groups} active={tab} onChange={setTab} states={ready.data ? states : undefined} />
        {hideAdvanced && <p className="muted more-sections">Optional sections (governance, roadmap, spend, qualitative themes, sites and market) are hidden in guided view. <button className="link" onClick={() => setMore(true)}>Show optional sections</button></p>}
      </div>
      {tab === "scoring" && <Scoring eng={eng} reloadEng={reloadEng} />}
      {tab === "evidence" && <><Evidence eng={eng} /><EvidenceRequests eng={eng} /></>}
      {tab === "gates" && eng.purpose !== "risk" && <Gates eng={eng} />}
      {tab === "spend" && <Spend eng={eng} />}
      {tab === "roadmap" && <Roadmap eng={eng} />}
      {tab === "qualitative" && <QualitativeThemes eng={eng} />}
      {tab === "governance" && <Governance eng={eng} />}
      {tab === "market" && <MarketMap eng={eng} />}
      {tab === "compliance" && <ComplianceTracker eng={eng} />}
      {tab === "sites" && <ProgrammeSites eng={eng} />}
    </>
  );
}

function Scoring({ eng, reloadEng }: { eng: any; reloadEng: () => void }) {
  const cat = useLoad<any>(`methodology/current/?engagement=${eng.id}`);
  const resp = useLoad<any[]>(`engagements/${eng.id}/responses/`);
  const [domain, setDomain] = useState(() => (peekFocus("ind:") ?? "").split("-")[0]);
  const [open, setOpen] = useState<Set<string> | null>(null); // null: only the area being worked on is open
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [focus, setFocus] = useState(false);
  const [fi, setFi] = useState(0);
  const bulkAct = useAction();
  const editable = ["draft", "returned"].includes(eng.status) && can("assessor", "engagement_lead");
  const byCode = useMemo(() => Object.fromEntries((resp.data ?? []).map((r) => [r.code, r])), [resp.data]);
  const dimOrder: string[] = (cat.data?.dimensions ?? []).map((d: any) => d.code);
  const dimName = Object.fromEntries((cat.data?.dimensions ?? []).map((d: any) => [d.code, d.name]));
  const domName = Object.fromEntries((cat.data?.domains ?? []).map((d: any) => [d.code, d.participant_name || d.name]));
  const [showCodes, setShowCodes] = useState(() => localStorage.getItem("scm.showCodes") === "1");
  const toggleCodes = (v: boolean) => { setShowCodes(v); localStorage.setItem("scm.showCodes", v ? "1" : "0"); };
  const dot = (code: string) => {
    const r = byCode[code];
    if (!r || r.score === null || r.score === undefined) return "none";
    return r.score <= 1 ? "low" : r.score <= 3 ? "mid" : "high";
  };
  const inds: any[] = (cat.data?.indicators ?? [])
    .filter((i: any) => eng.tier !== 1 || i.rapid_screen)
    .sort((a: any, b: any) => a.domain.localeCompare(b.domain) || dimOrder.indexOf(a.dimension) - dimOrder.indexOf(b.dimension));
  const domains = [...new Set(inds.map((i) => i.domain))];
  const cur = domain && domains.includes(domain) ? domain : domains[0];
  const DOMAIN_NA = "Domain not applicable: ";
  const naInfo = (d: string) => {
    const rows = inds.filter((i) => i.domain === d).map((i) => byCode[i.code]).filter(Boolean);
    const all = rows.length > 0 && rows.every((r: any) => r.not_applicable && String(r.na_rationale ?? "").startsWith(DOMAIN_NA));
    return all ? { reason: String(rows[0].na_rationale).slice(DOMAIN_NA.length), approved: rows.every((r: any) => r.na_approved) } : null;
  };
  const domAct = useAction();
  const markDomainNA = async (d: string) => {
    const reason = await ask("This domain does not apply", { message: `${domName[d]}: every indicator in it will be set aside and left out of the score. ${can("engagement_lead") ? "It takes effect at once." : "An engagement lead must approve it before it takes effect."} Say why.`, placeholder: "e.g. No vehicles are operated in this programme", confirm: "Mark not applicable", required: true });
    if (!reason) return;
    domAct.run(() => api(`engagements/${eng.id}/domains/${d}/not-applicable/`, { body: { reason } }).then(() => { resp.reload(); reloadEng(); }), "Domain marked not applicable");
  };
  const approveDomainNA = (d: string) => domAct.run(() => api(`engagements/${eng.id}/domains/${d}/not-applicable/approve/`, { method: "POST" }).then(() => { resp.reload(); reloadEng(); }), "Approved");
  const restoreDomain = (d: string) => domAct.run(() => api(`engagements/${eng.id}/domains/${d}/not-applicable/`, { method: "DELETE" }).then(() => { resp.reload(); reloadEng(); }), "Domain put back");
  const stats = (d: string) => {
    if (naInfo(d)) return "not applicable";
    const rows = inds.filter((i) => i.domain === d);
    const done = rows.filter((i) => byCode[i.code]?.score !== null && byCode[i.code]?.score !== undefined).length;
    return `${done}/${rows.length}`;
  };
  const nextOpen = () => {
    const isOpen = (i: any) => { const r = byCode[i.code]; return r && r.score == null && !r.not_applicable && !(naInfo(i.domain)); };
    const list = inds.filter(isOpen);
    if (!list.length) return null;
    const here = inds.findIndex((i) => i.domain === cur && isOpen(i));
    return list.find((i) => i.domain === cur) ?? list[0] ?? inds[here];
  };
  const jumpNext = () => {
    const n = nextOpen(); if (!n) return;
    setOnlyMissing(false); openArea(n.domain);
    if (focus) { const list = inds.filter((i) => i.domain === n.domain && byCode[i.code]); setFi(Math.max(0, list.findIndex((i) => i.code === n.code))); return; }
    window.setTimeout(() => { const el = document.getElementById(`ind-${n.code}`); el?.scrollIntoView({ behavior: "smooth", block: "center" }); el?.focus({ preventScroll: true }); }, 60);
  };
  const rowsOf = (d: string) => inds.filter((i) => i.domain === d && !(naInfo(d) && naInfo(d)!.approved) && byCode[i.code] && !(onlyMissing && byCode[i.code].evidence.length));
  const rowsHere = rowsOf(cur);
  const openNow = (d: string) => (open ? open.has(d) : d === cur);
  const openArea = (d: string) => { setDomain(d); setOpen((p) => new Set([...(p ?? [cur]), d])); };
  const toggleArea = (d: string) => {
    if (focus) { setDomain(d); setFi(0); return; }
    if (openNow(d)) setOpen((p) => { const n = new Set(p ?? [cur]); n.delete(d); return n; });
    else openArea(d);
  };
  const toggleSel = (code: string, on: boolean) => setSel((p) => { const n = new Set(p); if (on) n.add(code); else n.delete(code); return n; });
  const bulk = (label: string, patchFor: (r: any) => any | null) =>
    bulkAct.run(async () => {
      let ok = 0; const skipped: string[] = [];
      for (const code of sel) {
        const r = byCode[code]; const patch = r && patchFor(r);
        if (!patch) { skipped.push(code); continue; }
        try { await api(`engagements/${eng.id}/responses/${code}/`, { method: "PUT", body: { ...patch, revision: r.revision } }); ok++; } catch { skipped.push(code); }
      }
      resp.reload(); reloadEng(); setSel(new Set());
      if (skipped.length) throw new Error(`${label}: ${ok} changed. ${skipped.length} left alone (${skipped.slice(0, 6).join(", ")}${skipped.length > 6 ? "…" : ""}): they did not qualify or were changed by someone else.`);
    }, `${label}: ${sel.size} indicators updated`);
  const bulkNA = async () => {
    const reason = await ask("Not applicable", { message: `${sel.size} indicators will be set aside and left out of the score once an engagement lead approves. Say why.`, placeholder: "e.g. No vehicles are operated here", confirm: "Mark not applicable", required: true });
    if (reason) bulk("Marked not applicable", () => ({ score: null, grade: "", not_applicable: true, na_rationale: reason }));
  };
  const prefill = useAction();
  const prefillable = (resp.data ?? []).filter((r) => r.participant_answer && r.score == null && !r.not_applicable && r.grade !== "D"
    && ["yes", "partly", "no"].includes(String(r.participant_answer.answer))).length;
  const runPrefill = () => {
    if (!window.confirm(`Fill ${prefillable} unscored indicators from the participants' own answers (Yes = 3, Partly = 2, No = 1, Grade C)? Scores you have already entered are not changed.`)) return;
    prefill.run(() => api(`engagements/${eng.id}/prefill-scores/`, { method: "POST" }).then(() => { resp.reload(); reloadEng(); }), "Provisional scores filled in");
  };
  if (cat.error || resp.error) return <section className="card"><Alert>{cat.error || resp.error}</Alert></section>;
  if (!cat.data || !resp.data) return <section className="card"><Skeleton lines={5} /></section>;
  return (
    <section className="card">
      <div className="basis">
        <Icon name="info" size={18} />
        <div>
          <strong>Scored against methodology {cat.data.version}</strong>
          <span className="muted"> · {inds.length} indicators in {domains.length} domains{eng.tier === 1 ? " (Rapid Screen subset)" : ""} · scored 0–5 against the anchors shown under each indicator, with evidence graded A–D.</span>
          {can("engagement_lead", "methodology_admin") && <> <a href="#/settings/indicators">Change what is scored in Settings</a></>}
        </div>
      </div>
      {!editable && <Alert tone="info">This engagement is {statusLabel(eng.status).toLowerCase()}; scores are read-only.</Alert>}
      {editable && prefillable > 0 && (
        <div className="basis">
          <Icon name="info" size={18} />
          <div>
            <strong>{prefillable} indicators have a participant answer but no score yet.</strong>
            <span className="muted"> Fill them in as provisional scores (Yes = 3, Partly = 2, No = 1, Grade C, self-reported). "Don't know" and "Doesn't apply" stay unscored. Review and change each one before you submit; nothing here has been verified.</span>
            <div className="form-actions"><button onClick={runPrefill} disabled={prefill.busy}>Pre-fill provisional scores</button><Alert>{prefill.error}</Alert></div>
          </div>
        </div>
      )}
      <details className="legend">
        <summary>How to read the areas and dimensions</summary>
        <p className="muted">There are {domains.length} <strong>business areas</strong> (for example "{domName[domains[0]]}"). Each is checked on 6 <strong>dimensions</strong>, which gives one indicator per pair. A code such as <strong>D01-C</strong> means area D01 judged on Capability; the six dimensions always appear in this order:</p>
        <ul>{(cat.data.dimensions ?? []).map((d: any) => <li key={d.code}><strong>{d.name}</strong>{showCodes && <small className="code"> {d.code}</small>}</li>)}</ul>
      </details>
      {editable && <div className="bulk-bar row">
        {nextOpen() ? <button onClick={jumpNext}>Go to next unscored indicator</button> : <strong className="ok-text">✓ Every indicator is scored or set aside</strong>}
        <small className="muted">{inds.filter((i) => { const r = byCode[i.code]; return r && r.score == null && !r.not_applicable && !naInfo(i.domain); }).length} left</small>
        <label className="inline push-right"><input type="checkbox" checked={focus} onChange={(e) => { setFocus(e.target.checked); setFi(0); }} /> Focus mode (one indicator at a time)</label>
      </div>}
      <Coverage eng={eng} />
      <label className="inline"><input type="checkbox" checked={showCodes} onChange={(e) => toggleCodes(e.target.checked)} /> Show reference codes (D01, D02…)</label>
      <div className="area-toolbar no-print">
        <label className="inline"><input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} /> Show only indicators without evidence</label>
        {!focus && domains.length > 1 && (
          <span className="area-toggles">
            <button type="button" className="secondary" onClick={() => setOpen(new Set(domains))}>Expand all</button>
            <button type="button" className="secondary" onClick={() => setOpen(new Set())}>Collapse all</button>
          </span>
        )}
      </div>
      <Alert>{domAct.error}</Alert>
      {domains.length === 0 && <EmptyState icon="clipboard" title="No indicators to score" text="Switch indicators on under Settings > Indicators." />}
      {editable && sel.size > 0 && (
        <div className="bulk-bar row" role="region" aria-label="Actions for selected indicators">
          <strong>{sel.size} selected</strong>
          <button className="secondary" disabled={bulkAct.busy} onClick={bulkNA}>Mark not applicable…</button>
          <select aria-label="Set target level for selected" disabled={bulkAct.busy} value="" onChange={(e) => { const t = e.target.value; if (t !== "") bulk(`Target set to ${t}`, () => ({ target: Number(t) })); }}>
            <option value="">Set target level…</option>{[0, 1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
          <select aria-label="Set evidence grade for selected" disabled={bulkAct.busy} value="" onChange={(e) => { const g = e.target.value; if (g) bulk(`Grade set to ${g}`, (r) => (r.score == null || r.not_applicable ? null : { grade: g })); }}>
            <option value="">Set evidence grade (scored ones)…</option>{["A", "B", "C"].map((n) => <option key={n}>{n}</option>)}
          </select>
          <button className="link" onClick={() => setSel(new Set())}>Clear selection</button>
        </div>
      )}
      <div className="areas">
        {domains.map((d) => {
          const na = naInfo(d);
          const all = inds.filter((i) => i.domain === d);
          const done = all.filter((i) => byCode[i.code]?.score != null).length;
          const rows = rowsOf(d);
          const isO = focus ? d === cur : openNow(d);
          return (
            <div key={d} className={`area ${isO ? "open" : ""} ${na ? "na" : ""}`} id={`area-${d}`}>
              <button type="button" className="area-head" aria-expanded={isO} aria-controls={`area-body-${d}`} onClick={() => toggleArea(d)}>
                <Icon name="chevronRight" size={16} className="chev" />
                <span className="area-name">{domName[d]}{showCodes && <small className="code"> {d}</small>}</span>
                <span className="strip" aria-hidden="true">{all.map((i) => <i key={i.code} className={`dot-${dot(i.code)}`} title={`${dimName[i.dimension]}`} />)}</span>
                <span className="area-meta">{na ? "Not applicable" : `${done}/${all.length} scored`}</span>
                <span className="area-prog" aria-hidden="true"><i style={{ width: `${all.length ? Math.round((done / all.length) * 100) : 0}%` }} /></span>
              </button>
              {isO && (
                <div className="area-body" id={`area-body-${d}`}>
                  {na && (
                    <div className="alert info domain-na" role="status">
                      <strong>This domain does not apply{na.approved ? "" : " (waiting for approval)"}.</strong> {na.reason}
                      <div className="row">
                        {!na.approved && can("engagement_lead") && editable && <button onClick={() => approveDomainNA(d)} disabled={domAct.busy}>Approve</button>}
                        {editable && <button className="secondary" onClick={() => restoreDomain(d)} disabled={domAct.busy}>Put the domain back</button>}
                        {!na.approved && <small className="muted">Until it is approved the indicators still count in the score.</small>}
                      </div>
                    </div>
                  )}
                  {!na && editable && can("assessor", "engagement_lead") && <p className="muted"><button className="link" onClick={() => markDomainNA(d)} disabled={domAct.busy}>This whole domain does not apply</button></p>}
                  {editable && !focus && rows.length > 1 && <p className="muted select-all"><button className="link" onClick={() => setSel(new Set(rows.map((i) => i.code)))}>Select all {rows.length} in this area</button></p>}
                  {focus ? (() => {
                    const i = rowsHere[Math.min(fi, rowsHere.length - 1)];
                    if (!i) return null;
                    const k = Math.min(fi, rowsHere.length - 1);
                    return (
                      <>
                        <p className="muted focus-count" role="status">Indicator {k + 1} of {rowsHere.length} in {domName[cur]}</p>
                        <IndicatorRow key={`focus-${i.code}`} eng={eng} ind={i} resp={byCode[i.code]} dimName={dimName[i.dimension]} showCodes={showCodes} editable={editable} openLadder onSaved={() => { resp.reload(); reloadEng(); }} />
                        <div className="domain-nav no-print">
                          <button className="secondary" disabled={k === 0} onClick={() => setFi(k - 1)}>← Previous</button>
                          <button disabled={k >= rowsHere.length - 1} onClick={() => setFi(k + 1)}>Next indicator →</button>
                        </div>
                      </>
                    );
                  })() : rows.map((i) => <IndicatorRow key={i.code} eng={eng} ind={i} resp={byCode[i.code]} dimName={dimName[i.dimension]} showCodes={showCodes} editable={editable} selected={sel.has(i.code)} onSelect={(on: boolean) => toggleSel(i.code, on)} onSaved={() => { resp.reload(); reloadEng(); }} />)}
                </div>
              )}
            </div>
          );
        })}
      </div>
      <Alert>{bulkAct.error}</Alert>
    </section>
  );
}

function IndicatorRow({ eng, ind, resp, dimName, showCodes, editable, onSaved, selected, onSelect, openLadder }: any) {
  const [score, setScore] = useState<number | null>(resp.score);
  const [grade, setGrade] = useState<string>(resp.grade);
  const [rationale, setRationale] = useState<string>(resp.rationale);
  const [target, setTarget] = useState<number | null>(resp.target);
  const [na, setNa] = useState<boolean>(resp.not_applicable);
  const [naWhy, setNaWhy] = useState<string>(resp.na_rationale);
  const [flag, setFlag] = useState<boolean>(resp.red_flag);
  const [ladder, setLadder] = useState(!!openLadder);
  const act = useAction();
  const rowRef = useRef<HTMLDivElement>(null);
  useFocusTarget("ind:", ind.code, rowRef);
  const anchors: any[] = ind.anchors ?? [];
  const at = (s: number | null) => anchors.find((a) => a.score === s);

  // Autosave: edits are saved a moment after you stop changing them. The server revision is tracked in a ref so
  // our own saves never reset what you are typing; a change from elsewhere (pre-fill, another person) does.
  const payload = JSON.stringify({ score: na ? null : score, grade: na ? "" : grade, rationale, target, not_applicable: na, na_rationale: naWhy, red_flag: flag });
  const revRef = useRef<number>(resp.revision);
  const savedRef = useRef<string>(JSON.stringify({ score: resp.not_applicable ? null : resp.score, grade: resp.not_applicable ? "" : resp.grade, rationale: resp.rationale, target: resp.target, not_applicable: resp.not_applicable, na_rationale: resp.na_rationale, red_flag: resp.red_flag }));
  const [state, setState] = useState<"saved" | "dirty" | "saving" | "error" | "needs-reason" | "needs-grade">("saved");
  const [err, setErr] = useState("");
  const savingRef = useRef(false);
  const errAt = useRef("");
  const latest = useRef({ payload, editable, na, naWhy });
  latest.current = { payload, editable, na, naWhy };
  useEffect(() => {
    if (resp.revision === revRef.current) return;
    revRef.current = resp.revision;
    setScore(resp.score); setGrade(resp.grade); setRationale(resp.rationale); setTarget(resp.target); setNa(resp.not_applicable); setNaWhy(resp.na_rationale); setFlag(resp.red_flag);
    savedRef.current = JSON.stringify({ score: resp.not_applicable ? null : resp.score, grade: resp.not_applicable ? "" : resp.grade, rationale: resp.rationale, target: resp.target, not_applicable: resp.not_applicable, na_rationale: resp.na_rationale, red_flag: resp.red_flag });
    setState("saved");
  }, [resp.revision]);
  const persist = async () => {
    const { payload: body, na: isNa, naWhy: why } = latest.current;
    if (savingRef.current || body === savedRef.current) return;
    if (isNa && !why.trim()) { setState("needs-reason"); return; }
    const parsed = JSON.parse(body);
    if (parsed.score !== null && !parsed.grade) { setState("needs-grade"); return; }
    savingRef.current = true; setState("saving"); setErr("");
    try {
      const r: any = await api(`engagements/${eng.id}/responses/${ind.code}/`, { method: "PUT", body: { ...JSON.parse(body), revision: revRef.current } });
      revRef.current = r.revision; savedRef.current = body;
      setState(latest.current.payload === body ? "saved" : "dirty");
      onSaved();
    } catch (e: any) {
      setErr(errText(e.body ?? e.message)); errAt.current = body; setState("error");
    } finally { savingRef.current = false; }
  };
  useEffect(() => {
    if (!editable) return;
    if (payload === savedRef.current) { if (state === "dirty" || state === "needs-reason" || state === "needs-grade") setState("saved"); return; }
    if (state === "error" && payload !== errAt.current) { setState("dirty"); return; }
    if (state === "saving" || state === "error") return;
    if (state === "needs-reason" || state === "needs-grade") {
      const q = JSON.parse(payload); const still = (q.not_applicable && !String(q.na_rationale).trim()) || (q.score !== null && !q.grade);
      if (still) return;
    }
    if (state !== "dirty") setState("dirty");
    const t = window.setTimeout(persist, 1200);
    return () => window.clearTimeout(t);
  }, [payload, state, editable]);
  useEffect(() => { // never lose a pending edit by navigating away
    const f = (e: BeforeUnloadEvent) => { if (latest.current.editable && latest.current.payload !== savedRef.current) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", f);
    return () => { window.removeEventListener("beforeunload", f); if (latest.current.editable && latest.current.payload !== savedRef.current) void persist(); };
  }, []);
  return (
    <div ref={rowRef} id={`ind-${ind.code}`} className={`ind ${ind.critical ? "critical" : ""}`} tabIndex={-1}
      onKeyDown={(e) => {
        const t = e.target as HTMLElement;
        if (!editable || na || e.ctrlKey || e.metaKey || e.altKey || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName)) return;
        if (/^[0-5]$/.test(e.key)) { setScore(Number(e.key)); e.preventDefault(); }
      }}>
      <div className="row">
        {editable && onSelect && <input type="checkbox" className="ind-select" checked={!!selected} onChange={(e) => onSelect(e.target.checked)} aria-label={`Select ${ind.code} for bulk actions`} />}
        <span className="ind-title"><strong>{ind.title}</strong></span> <small className="code">{ind.code}</small>
        {ind.critical && <Badge tone="red">▲ critical</Badge>}
        <Badge tone="grey">{dimName}</Badge>
        {ind.fri_member && <Badge><Term k="FRI">FRI</Term></Badge>}
        {resp.evidence.length > 0 && <Badge tone="blue">{resp.evidence.length} evidence</Badge>}
      </div>
      {ind.question && <p className="guidance"><strong>Assess:</strong> {ind.question}</p>}
      {ind.evidence_checklist?.length > 0 && <p className="muted"><strong>Look for:</strong> {ind.evidence_checklist.join(" · ")}</p>}
      {resp.participant_answer && (
        <div className="said">
          <div className="row"><strong>What participants said</strong> <Badge tone="amber">Grade C: interview only</Badge></div>
          <blockquote>“{ANSWER_WORD[String(resp.participant_answer.answer)] ?? String(resp.participant_answer.answer)}”{ind.participant_question && <> <span className="muted">in answer to: {ind.participant_question}</span></>}</blockquote>
          <small className="muted">
            {resp.participant_answer.who ? `${resp.participant_answer.who}${resp.participant_answer.role ? `, ${String(resp.participant_answer.role).replace("_", " ")}` : ""} · ` : ""}
            {resp.participant_answer.at ? `${niceDate(resp.participant_answer.at)} · ` : ""}
            {resp.participant_answer.mode === "assisted" ? "completed with an officer" : "self-completed"} · self-reported, not a score
          </small>
          {!["A", "B"].includes(resp.grade) && <small className="nudge">To reach Grade B, add one reliable document or observation under Evidence and link it to this indicator.</small>}
        </div>
      )}
      <div className="scores" role="radiogroup" aria-label={`Score for ${ind.code}`}>
        {[0, 1, 2, 3, 4, 5].map((s) => (
          <button key={s} role="radio" aria-checked={score === s} disabled={!editable || na} className={score === s ? "score on" : "score"} onClick={() => setScore(s)} title={at(s)?.description}>
            {s}
          </button>
        ))}
        <button disabled={!editable} className="score" onClick={() => setScore(null)} title="Clear: missing is never zero">—</button>
        <button className="link" onClick={() => setLadder(!ladder)}>{ladder ? "Hide" : "What each score means"}</button>{editable && <small className="muted kbd-tip">Tip: click a row, then press 0 to 5</small>}
      </div>
      {score !== null && at(score) && <p className="anchor-now"><strong>{score}{at(score).label ? ` · ${at(score).label}` : ""}:</strong> {at(score).description}</p>}
      {ladder && (
        <ol className="ladder">
          {anchors.map((a) => <li key={a.score} className={a.score === score ? "now" : ""}><strong>{a.score}{a.label ? ` · ${a.label}` : ""}</strong><span>{a.description}</span></li>)}
        </ol>
      )}
      <div className="grid4 ind-main">
        <Field label={<Term k="Grade">Evidence grade</Term>}>
          <select disabled={!editable || na} value={grade} onChange={(e) => setGrade(e.target.value)}>
            <option value="">—</option>
            <option value="A">A: two or more sources, one documentary</option>
            <option value="B">B: one reliable document or observation</option>
            <option value="C">C: interview only (provisional)</option>
            <option value="D">D: insufficient (no score)</option>
          </select>
        </Field>
      </div>
      <details className="ind-more" open={flag || na || target !== null}>
        <summary>Target, red flag and not applicable{(flag || na || target !== null) ? <span className="badge plain">set</span> : null}</summary>
        <div className="grid4">
        <Field label="Target level" hint="Where the business should aim to be">
          <select disabled={!editable} value={target ?? ""} onChange={(e) => setTarget(e.target.value === "" ? null : Number(e.target.value))}>
            <option value="">—</option>
            {[0, 1, 2, 3, 4, 5].map((s) => <option key={s}>{s}</option>)}
          </select>
        </Field>
        <label className="inline check-tile"><input type="checkbox" disabled={!editable} checked={flag} onChange={(e) => setFlag(e.target.checked)} /> <Term k="Red flag">Critical red flag</Term></label>
        <label className="inline check-tile"><input type="checkbox" disabled={!editable} checked={na} onChange={(e) => setNa(e.target.checked)} /> <Term k="Not applicable">Not applicable</Term></label>
        </div>
      </details>
      {na && (
        <Field label="Why is this not applicable?" hint={resp.na_approved ? "Approved by the engagement lead" : "Needs engagement lead approval before it leaves the domain"}>
          <input disabled={!editable} value={naWhy} onChange={(e) => setNaWhy(e.target.value)} />
        </Field>
      )}
      <Field label={<Term k="Rationale">Rationale</Term>} hint={score !== null && score <= 1 && !na && !rationale.trim() ? "Needed before approval: say why this score is so low." : "Why you gave this score. Reviewers read it."}><textarea disabled={!editable} value={rationale} onChange={(e) => setRationale(e.target.value)} rows={2} /></Field>
      <div className="form-actions">
        {editable && <span className={`save-state ${state}`} role="status" aria-live="polite">
          {state === "saving" ? "Saving…" : state === "dirty" ? "Saving shortly…" : state === "needs-reason" ? "Add the reason it is not applicable to save" : state === "needs-grade" ? "Choose an evidence grade to save this score" : state === "error" ? "Not saved" : (resp.score !== null || resp.not_applicable || resp.rationale) ? "✓ Saved" : ""}
        </span>}
        {editable && (state === "error" || state === "dirty") && <button className="secondary" onClick={persist}>Save now</button>}
        {state === "error" && <Alert>{err}</Alert>}
        {na && !resp.na_approved && can("engagement_lead") && (
          <button className="secondary" onClick={() => act.run(() => api(`engagements/${eng.id}/responses/${ind.code}/approve-na/`, { method: "POST" }).then(onSaved), "N/A approved")}>Approve N/A</button>
        )}
      </div>
    </div>
  );
}

function Evidence({ eng }: { eng: any }) {
  const list = useLoad<any[]>(`engagements/${eng.id}/evidence/`);
  const lk = useLookups();
  const act = useAction();
  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const codes = String(f.get("responses") || "").split(",").map((s) => s.trim()).filter(Boolean);
    f.delete("responses");
    codes.forEach((c) => f.append("responses", c));
    if (!(f.get("file") as File)?.size) f.delete("file");
    if (f.get("plate") !== "on") f.delete("plate");
    await act.run(() => api(`engagements/${eng.id}/evidence/`, { form: f }).then(() => { form.reset(); list.reload(); }), "Evidence added");
  }
  return (
    <section className="card">
      <h2>Evidence register</h2>
      {can("assessor", "engagement_lead", "reviewer") && (
        <form className="form-grid" onSubmit={upload}>
          <Field label="Title"><input name="title" required /></Field>
          <Field label="Type">
            <select name="kind" defaultValue="document">{lk.list("evidence_kind").map((k) => <option key={k.code} value={k.code}>{k.label}</option>)}</select>
          </Field>
          <Field label="Grade"><select name="grade" defaultValue="B"><option>A</option><option>B</option><option>C</option><option>D</option></select></Field>
          <Field label="Access">
            <select name="access" defaultValue="confidential">{lk.list("evidence_access").map((k) => <option key={k.code} value={k.code}>{k.label}</option>)}</select>
          </Field>
          <Field label="Source"><input name="source" /></Field>
          <Field label="Date"><input name="evidence_date" type="date" /></Field>
          <Field label="Linked indicators" hint="Codes separated by commas, e.g. D02-G, D03-G"><input name="responses" /></Field>
          <Field label="File (PDF, image, DOCX, XLSX, CSV; up to 10 MB)"><input name="file" type="file" /></Field>
          <Field label="Caption" hint="For photos: what it shows and where. Printed under the picture."><input name="caption" maxLength={300} /></Field>
          <label className="inline span2"><input type="checkbox" name="plate" /> Print this photo in reports (needs type Photo, access Open, a JPEG or PNG file and a caption; no identifiable people)</label>
          <div className="form-actions span2"><button disabled={act.busy}><Icon name="upload" size={16} /> Add evidence</button><Alert>{act.error}</Alert></div>
        </form>
      )}
      <Alert>{list.error}</Alert>
      <Table
        empty="No evidence on file yet. Add a document, photo or note above, then link it to the indicators it supports."
        head={["#", "Title", "Type", "Grade", "Linked to", "Photo plate", "Verified", ""]}
        rows={(list.data ?? []).map((e) => [
          e.id, e.title, lk.list("evidence_kind").find((k) => k.code === e.kind)?.label ?? e.kind, e.grade, e.responses.join(", ") || "—",
          e.kind !== "photo" ? "—" : (
            <span>
              <label className="inline"><input type="checkbox" aria-label={`Print ${e.title} in reports`} checked={e.plate} disabled={!can("assessor", "engagement_lead", "reviewer") || !["draft", "returned"].includes(eng.status)}
                onChange={async (ev) => {
                  let caption: string | undefined;
                  if (ev.target.checked && !e.caption) { const c = await ask("Caption for this photo", { message: "What it shows and where. Printed under the picture.", multiline: false }); if (!c) return; caption = c; }
                  act.run(() => api(`engagements/${eng.id}/evidence/${e.id}/`, { method: "PATCH", body: { plate: ev.target.checked, ...(caption ? { caption } : {}) } }).then(list.reload), "Saved");
                }} /> In reports</label>
              {!e.plate && e.plate_problem && <div><small className="muted">{e.plate_problem}</small></div>}
            </span>
          ),
          e.verified ? <Badge tone="green">verified</Badge> : can("reviewer", "engagement_lead") ? (
            <button className="link" onClick={() => api(`engagements/${eng.id}/evidence/${e.id}/verify/`, { method: "POST" }).then(list.reload)}>Verify</button>
          ) : "no",
          e.file_name ? <button className="link" onClick={() => download(`engagements/${eng.id}/evidence/${e.id}/download/`, e.file_name)}><Icon name="download" size={14} /> Download</button> : "",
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
      <p className="muted">Gates answer whether a funder can lawfully and prudently contract with the enterprise, separately from the health index. The gates shown come from the methodology; a gate marked pass needs linked evidence before final publication.{can("engagement_lead", "methodology_admin") && <> <a href="#/settings/gates">Manage the gates in Settings</a></>}</p>
      <Alert>{list.error}</Alert>
      {!list.data && !list.error && <Skeleton lines={4} />}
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
  const gateRef = useRef<HTMLDivElement>(null);
  useFocusTarget("gate:", g.code, gateRef);
  const save = () =>
    act.run(
      () => api(`engagements/${eng.id}/gates/${g.code}/`, {
        method: "PUT",
        body: { status, condition_text: cond, due_date: due || null, evidence: ev.split(",").map((x: string) => Number(x.trim())).filter(Boolean) },
      }).then(onSaved),
      `Gate ${g.code} saved`,
    );
  return (
    <div className="ind" ref={gateRef} id={`gate-${g.code}`}>
      <div className="row"><strong>{g.code}</strong> <span className="ind-title">{g.name}</span><Badge tone={status === "pass" ? "green" : status === "fail" ? "red" : status === "conditional" ? "amber" : "grey"}>{status}</Badge></div>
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
      {editable && <div className="form-actions"><button onClick={save} disabled={act.busy}>Save gate</button><Alert>{act.error}</Alert></div>}
    </div>
  );
}
