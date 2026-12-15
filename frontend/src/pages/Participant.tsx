import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

import { api, errText, participantToken } from "../api";
import { Alert } from "../ui";

export type QuestionnaireIO = {
  load: (lang?: string) => Promise<any>;
  consent: (c: any) => Promise<any>;
  save: (answers: any) => Promise<any>;
  submit: () => Promise<any>;
  check: (answers: any) => Promise<any>;
  help: () => Promise<any>;
};

const ICON: Record<string, string> = { yes: "✓", no: "✕", partly: "◐", sometimes: "◐", dk: "?", na: "–", own: "☺", help: "☺☺", not_yet: "🌱", never: "✕", always: "✓", unsure: "?", none: "∅", pns: "·" };
const TONE: Record<string, string> = { yes: "pos", always: "pos", no: "neg", never: "neg", partly: "mid", sometimes: "mid" };

const PART_TITLE: Record<string, string> = { A: "About you", B: "Your business", C: "This month's figures", D: "Papers and funding", E: "Your site", F: "Challenges and plans" };
const plainSection = (s: string) => s.replace(/^[A-F]\d*\s+(\d{2}\s+)?/, "");

/** Public portal: link + one-time code, no account. */
export default function Participant({ token }: { token: string }) {
  const [ready, setReady] = useState(!!participantToken.get());
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const io: QuestionnaireIO = useMemo(() => ({
    load: (lang) => api(`p/questionnaire/${lang ? `?lang=${lang}` : ""}`, { participant: true }),
    consent: (c) => api("p/consent/", { body: c, participant: true }),
    save: (answers) => api("p/answers/", { method: "PUT", body: { answers }, participant: true }),
    submit: () => api("p/submit/", { method: "POST", participant: true }),
    check: (answers) => api("p/check/", { body: { answers }, participant: true }),
    help: () => api("p/help/", { method: "POST", participant: true }),
  }), []);
  async function start(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const r = await api<{ session: string }>("p/start/", { body: { token, code: code.trim() } });
      participantToken.set(r.session);
      setReady(true);
    } catch (err: any) {
      setError(errText(err.body ?? err.message));
    }
  }
  return (
    <main className="public-main">
      <h1>Let’s talk about your work</h1>
      {!ready ? (
        <section className="card">
          <p>Enter the 6-digit code we sent you.</p>
          <form onSubmit={start}>
            <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} className="bigfield" value={code} onChange={(e) => setCode(e.target.value)} aria-label="One-time code" />
            <Alert>{error}</Alert>
            <button className="bigbtn" disabled={code.length < 6}>Start</button>
          </form>
        </section>
      ) : (
        <QuestionnaireForm io={io} onExpired={() => { sessionStorage.removeItem("ptoken"); setReady(false); setCode(""); setError("Your session timed out. Enter your code again. The answers you gave are saved."); }} />
      )}
    </main>
  );
}

export function QuestionnaireForm({ io, assisted = false, onDone, onExpired }: { io: QuestionnaireIO; assisted?: boolean; onDone?: () => void; onExpired?: () => void }) {
  const [view, setView] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<string, any>>({});
  const [idx, setIdx] = useState(0);
  const [review, setReview] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [lang, setLang] = useState("");
  const [checks, setChecks] = useState<any>(null);
  const [overview, setOverview] = useState(true); // landing screen after consent, and a way back from any question

  const savedRef = useRef<Record<string, string>>({}); // what the server already has, per question
  const load = (l?: string) =>
    io.load(l).then((v) => { setView(v); setAnswers(v.answers ?? {}); savedRef.current = Object.fromEntries(Object.entries(v.answers ?? {}).map(([k, a]) => [k, JSON.stringify(a)])); }).catch((e) => { if (e.status === 401 || e.status === 403) onExpired?.(); setError(errText(e.body ?? e.message)); });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [io]);

  const questions: any[] = useMemo(() => (view?.questions ?? []).filter((q: any) => !(q.special && !view?.consent?.special_info)), [view]);
  // Save a typed answer a moment after the last keystroke, so nothing is lost if the page is closed before "Next".
  useEffect(() => {
    const q = questions[idx];
    if (!q || overview || review || !(q.id in answers)) return;
    const now = JSON.stringify(answers[q.id]);
    if (savedRef.current[q.id] === now) return;
    const t = window.setTimeout(() => { io.save({ [q.id]: answers[q.id] }).then(() => { savedRef.current[q.id] = now; }).catch(() => undefined); }, 1000);
    return () => window.clearTimeout(t);
  }, [answers, idx, overview, review]);
  if (!view) return error ? <Alert>{error}</Alert> : <p className="muted">Loading…</p>;

  const guard = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true); setError("");
    try { return await fn(); } catch (e: any) {
      if (e.status === 401 && onExpired) { onExpired(); return undefined; } // session timed out: back to the code screen, answers are kept
      setError(errText(e.body ?? e.message));
    } finally { setBusy(false); }
  };

  if (view.status === "submitted") {
    return (
      <section className="card thanks">
        <h2>Thank you!</h2>
        <p>Your answers help us plan training and support that fits your work. Your officer will explain what happens next.</p>
      </section>
    );
  }

  if (view.closed) {
    return <section className="card"><h2>This questionnaire is closed</h2><p>{view.notice}</p></section>;
  }

  if (!view.consent?.given) {
    return <Consent assisted={assisted} view={view} busy={busy} error={error} lang={lang || view.language} onLang={(l: string) => { setLang(l); load(l); }} onAgree={(c) => guard(() => io.consent(c).then(() => load(lang || undefined)))} />;
  }

  const missing = questions.filter((x) => !x.optional && !(x.id in answers));
  const save = async (qid?: string) => {
    const id = qid ?? q?.id;
    if (!id || !(id in answers)) return true;
    const ok = await guard(() => io.save({ [id]: answers[id] }));
    if (ok) savedRef.current[id] = JSON.stringify(answers[id]);
    return !!ok;
  };
  const set = (id: string, patch: any) => setAnswers((a) => ({ ...a, [id]: { ...(a[id] ?? {}), ...patch } }));
  const go = async (d: number) => {
    if (!(await save())) return;
    if (d > 0 && idx === questions.length - 1) { setReview(true); return; }
    setIdx(Math.max(0, Math.min(questions.length - 1, idx + d)));
  };
  const runChecks = () => guard(() => io.check(answers)).then((c) => c && setChecks(c));

  if (review) {
    return (
      <section className="card">
        <h2>Check and send</h2>
        <p>{missing.length === 0 ? "You have answered everything. Press send when you are ready." : `${missing.length} questions still need an answer.`}</p>
        <ul>{missing.slice(0, 12).map((m) => <li key={m.id}><button className="link" onClick={() => { setReview(false); setIdx(questions.indexOf(m)); }}>{m.text}</button></li>)}</ul>
        <Alert>{error}</Alert>
        <div className="row">
          <button className="secondary bigbtn" onClick={() => setReview(false)}>Back</button>
          <button className="bigbtn" disabled={busy || missing.length > 0} onClick={() => guard(() => io.submit().then(() => { onDone?.(); return load(); }))}>Send my answers</button>
        </div>
      </section>
    );
  }

  if (overview) {
    const parts: { part: string; sections: { name: string; first: number; firstOpen: number; total: number; done: number }[] }[] = [];
    questions.forEach((x, i) => {
      let pt = parts.find((y) => y.part === x.part);
      if (!pt) parts.push((pt = { part: x.part, sections: [] }));
      let sec = pt.sections.find((y) => y.name === x.section);
      if (!sec) pt.sections.push((sec = { name: x.section, first: i, firstOpen: -1, total: 0, done: 0 }));
      sec.total++;
      if (x.id in answers) sec.done++;
      else if (sec.firstOpen < 0) sec.firstOpen = i;
    });
    const done = questions.filter((x) => x.id in answers).length;
    const next = questions.findIndex((x) => !(x.id in answers));
    return (
      <section className="card">
        <h2>{done === 0 ? "What we will ask" : "Where you are"}</h2>
        {view.notice && <Alert tone="info">{view.notice}</Alert>}
        <p className="muted">{questions.length} questions in {parts.reduce((n, x) => n + x.sections.length, 0)} short sections. Your answers are saved as you go, so you can stop and come back with the same link. You can start with any section.</p>
        <div className="track"><div className="fill blue" style={{ width: `${(done / Math.max(1, questions.length)) * 100}%` }} /></div>
        <p className="muted">{done} of {questions.length} answered</p>
        {parts.map((pt) => (
          <div key={pt.part} className="ov-part">
            <h3>{PART_TITLE[pt.part] ?? `Part ${pt.part}`}</h3>
            <ul className="ov-list">
              {pt.sections.map((sec) => {
                const full = sec.done === sec.total;
                return (
                  <li key={sec.name}>
                    <button className={`ov-row ${full ? "done" : ""}`} onClick={() => { setIdx(sec.firstOpen >= 0 ? sec.firstOpen : sec.first); setOverview(false); }}>
                      <span className="ov-tick" aria-hidden>{full ? "✓" : sec.done ? "…" : "○"}</span>
                      <span className="ov-name">{plainSection(sec.name)}</span>
                      <span className="muted">{full ? "Done" : `${sec.done} of ${sec.total}`}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
        <div className="row between qnav">
          <span />
          <button className="bigbtn" onClick={() => { setIdx(next >= 0 ? next : 0); setOverview(false); }}>{done === 0 ? "Start" : next >= 0 ? "Continue" : "Review my answers"}</button>
        </div>
      </section>
    );
  }

  const q = questions[idx];
  const sectionQs = questions.filter((x) => x.section === q.section);
  const cur = answers[q.id]?.value;
  return (
    <section className="card">
      <div className="row between">
        <span className="muted">{plainSection(q.section)}</span>
        <span className="muted q-count">{idx + 1} of {questions.length}</span>
      </div>
      <div className="track"><div className="fill blue" style={{ width: `${((idx + 1) / questions.length) * 100}%` }} /></div>
      <button className="link all-sections" onClick={async () => { if (await save()) setOverview(true); }}>← All sections</button>
      <h2 className="qtext">{q.text}{q.optional && <small className="muted"> (optional)</small>}</h2>
      {q.type === "multi" && <p className="muted">Tick all that apply.</p>}

      {(q.type === "choice" || q.type === "scale") && (
        <div className="options">
          {q.options.map(([v, label]: [string, string]) => (
            <button key={v} className={`option ${TONE[v] ?? ""} ${cur === v ? "on" : ""}`} aria-pressed={cur === v} onClick={() => set(q.id, { value: v })}>
              <span className="sym">{ICON[v] ?? ""}</span>{label}
            </button>
          ))}
        </div>
      )}
      {q.type === "multi" && (
        <div className="options">
          {q.options.map(([v, label]: [string, string]) => {
            const on = Array.isArray(cur) && cur.includes(v);
            return (
              <button key={v} className={`option ${on ? "on" : ""}`} aria-pressed={on} onClick={() => set(q.id, { value: on ? cur.filter((x: string) => x !== v) : [...(cur ?? []), v] })}>
                <span className="sym">{on ? "☑" : "☐"}</span>{label}
              </button>
            );
          })}
        </div>
      )}
      {["number", "money", "kg"].includes(q.type) && (
        <div>
          <div className="unit-field">
            {q.unit && q.unit === "R" && <strong>R</strong>}
            <input className="bigfield" inputMode="decimal" type="number" min="0" step="any" value={cur ?? ""} onChange={(e) => set(q.id, { value: e.target.value, unknown: false })} aria-label={q.text} />
            {q.unit && q.unit !== "R" && <strong>{q.unit}</strong>}
          </div>
          {q.estimate && (
            <label className="inline"><input type="checkbox" checked={!!answers[q.id]?.estimate} onChange={(e) => set(q.id, { estimate: e.target.checked })} /> This is an estimate (E)</label>
          )}
          <label className="inline">
            <input type="checkbox" checked={!!answers[q.id]?.unknown} onChange={(e) => set(q.id, e.target.checked ? { value: "", unknown: true } : { unknown: false })} /> I don’t know (?)
          </label>
        </div>
      )}
      {q.type === "text" && (q.long ? <textarea className="bigfield" rows={4} value={cur ?? ""} onChange={(e) => set(q.id, { value: e.target.value })} /> : <input className="bigfield" value={cur ?? ""} onChange={(e) => set(q.id, { value: e.target.value })} />)}
      {q.type === "date" && <input className="bigfield" type="date" value={cur ?? ""} onChange={(e) => set(q.id, { value: e.target.value })} />}

      {q.part === "C" && idx === questions.indexOf(sectionQs[sectionQs.length - 1]) && (
        <div>
          <button className="secondary" onClick={runChecks}>Check my numbers</button>
          {checks && (
            <div className="checks">
              <p>Totals worked out for you: received {checks.C1_total_received ?? "—"} kg · money in R{checks.money_in ?? "—"} · money out R{checks.money_out ?? "—"}</p>
              {(checks.warnings ?? []).map((w: string) => <Alert key={w} tone="amber">{w}</Alert>)}
            </div>
          )}
        </div>
      )}
      <Alert>{error}</Alert>
      {!q.optional && !(q.id in answers) && <p className="muted need-answer" role="status">Choose or type an answer to go on{["number", "money", "kg"].includes(q.type) ? ", or tick “I don’t know”" : ""}.</p>}
      <div className="row between qnav">
        <button className="secondary bigbtn" disabled={idx === 0 || busy} onClick={() => go(-1)}>Back</button>
        <button className="bigbtn" disabled={busy || (!q.optional && !(q.id in answers))} onClick={() => go(1)}>{idx === questions.length - 1 ? "Finish" : q.optional && !(q.id in answers) ? "Skip" : "Next"}</button>
      </div>
      <div className="row between">
        <select aria-label="Language" value={lang || view.language} onChange={(e) => { setLang(e.target.value); load(e.target.value); }}>
          {view.languages.map((l: { code: string; label: string }) => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
        {!assisted && <button className="link" disabled={view.help_requested} onClick={() => guard(() => io.help().then(() => { setError(""); setView((v: any) => ({ ...v, help_requested: true })); }))}>{view.help_requested ? "Help requested" : "I need help"}</button>}
      </div>
      {view.help_requested && <p className="muted">Your officer knows you asked for help.</p>}
    </section>
  );
}

function Consent({ view, assisted, busy, error, lang, onLang, onAgree }: { view: any; assisted: boolean; busy: boolean; error: string; lang: string; onLang: (l: string) => void; onAgree: (c: any) => void }) {
  const [agreed, setAgreed] = useState(false);
  const [special, setSpecial] = useState(false);
  const hasSpecial = view.questions.some((q: any) => q.special);
  return (
    <section className="card">
      <h2>Before we start</h2>
      {(view.languages ?? []).length > 1 && (
        <label className="lang-pick">Language
          <select aria-label="Language" value={lang} onChange={(e) => onLang(e.target.value)}>
            {view.languages.map((l: { code: string; label: string }) => <option key={l.code} value={l.code}>{l.label}</option>)}
          </select>
        </label>
      )}
      <div className="cards4">
        <div><strong>We talk together</strong><p>{assisted ? "Read each question in the participant’s language." : "Take your time. You can ask for help at any point."}</p></div>
        <div><strong>No wrong answers</strong><p>This is not a test.</p></div>
        <div><strong>Your answers are safe</strong><p>Your personal information is kept private and used only for this programme.</p></div>
        <div><strong>Help, not a promise</strong><p>Answering does not guarantee money, jobs or equipment.</p></div>
      </div>
      <label className="inline consent-line"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} /> I agree to take part, after the purpose and privacy were explained.</label>
      {hasSpecial && (
        <label className="inline"><input type="checkbox" checked={special} onChange={(e) => setSpecial(e.target.checked)} /> I also agree to answer the optional question about a long-term condition. It is kept private and shown to funders only as group totals.</label>
      )}
      <Alert>{error}</Alert>
      <button className="bigbtn" disabled={!agreed || busy} onClick={() => onAgree({ agreed, special_info: special, language: view.language })}>Continue</button>
    </section>
  );
}
