import { Component, ReactNode, useEffect, useRef, useState } from "react";

import { errText } from "./api";
import { Icon, IconName } from "./icons";

export const Me = { role: "", kind: "", username: "" };
export const isStaff = () => ["assessor", "reviewer", "engagement_lead", "methodology_admin"].includes(Me.role);
export const can = (...roles: string[]) => roles.includes(Me.role);

/* ------------------------------------------------------------------ toasts and dialogs */
type ToastMsg = { id: number; msg: string; tone: string };
type DialogReq = { id: number; kind: "ask" | "confirm"; title: string; message?: string; placeholder?: string; confirm: string; danger?: boolean; multiline?: boolean; required?: boolean; resolve: (v: any) => void };
const toastListeners = new Set<(t: ToastMsg) => void>();
let dialogListener: ((d: DialogReq) => void) | null = null;
let seq = 0;

export function toast(msg: string, tone: "success" | "error" | "info" = "success") {
  toastListeners.forEach((f) => f({ id: ++seq, msg, tone }));
}
/** Replaces window.prompt: resolves with the text, or null when cancelled. */
export function ask(title: string, o: { message?: string; placeholder?: string; confirm?: string; multiline?: boolean; required?: boolean } = {}): Promise<string | null> {
  return new Promise((resolve) => { if (dialogListener) dialogListener({ id: ++seq, kind: "ask", title, confirm: "Continue", required: true, ...o, resolve }); else resolve(null); });
}
export function confirmBox(title: string, message: string, confirm = "Confirm", danger = false): Promise<boolean> {
  return new Promise((resolve) => { if (dialogListener) dialogListener({ id: ++seq, kind: "confirm", title, message, confirm, danger, resolve }); else resolve(false); });
}

export function Overlays() {
  const [toasts, setToasts] = useState<ToastMsg[]>([]);
  const [dlg, setDlg] = useState<DialogReq | null>(null);
  const [text, setText] = useState("");
  useEffect(() => {
    const on = (t: ToastMsg) => {
      setToasts((x) => [...x, t]);
      setTimeout(() => setToasts((x) => x.filter((y) => y.id !== t.id)), 4200);
    };
    toastListeners.add(on);
    dialogListener = (d) => { setText(""); setDlg(d); };
    return () => { toastListeners.delete(on); dialogListener = null; };
  }, []);
  const close = (v: any) => { dlg?.resolve(v); setDlg(null); };
  return (
    <>
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.tone}`}>
            <Icon name={t.tone === "error" ? "alert" : t.tone === "info" ? "info" : "check"} size={18} />
            <span>{t.msg}</span>
          </div>
        ))}
      </div>
      {dlg && (
        <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && close(dlg.kind === "ask" ? null : false)} onKeyDown={(e) => e.key === "Escape" && close(dlg.kind === "ask" ? null : false)}>
          <form className="modal" role="dialog" aria-modal="true" aria-labelledby="dlg-title" onSubmit={(e) => { e.preventDefault(); if (dlg.kind === "confirm") close(true); else if (!dlg.required || text.trim()) close(text.trim()); }}>
            <h3 id="dlg-title">{dlg.title}</h3>
            {dlg.message && <p className="muted">{dlg.message}</p>}
            {dlg.kind === "ask" && (dlg.multiline
              ? <textarea autoFocus rows={3} value={text} placeholder={dlg.placeholder} onChange={(e) => setText(e.target.value)} />
              : <input autoFocus value={text} placeholder={dlg.placeholder} onChange={(e) => setText(e.target.value)} />)}
            <div className="modal-actions">
              <button type="button" className="secondary" onClick={() => close(dlg.kind === "ask" ? null : false)}>Cancel</button>
              <button type="submit" className={dlg.danger ? "danger" : ""} autoFocus={dlg.kind === "confirm"} disabled={dlg.kind === "ask" && !!dlg.required && !text.trim()}>{dlg.confirm}</button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ building blocks */
/** Arrow keys, Home and End move between tabs, as screen-reader users expect of a tab list. */
function tabKeys(e: React.KeyboardEvent<HTMLElement>) {
  const keys = ["ArrowRight", "ArrowLeft", "Home", "End"];
  if (!keys.includes(e.key)) return;
  const tabs = Array.from(e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]'));
  const i = tabs.indexOf(document.activeElement as HTMLElement);
  if (i < 0) return;
  e.preventDefault();
  const n = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
  tabs[n].focus(); tabs[n].click();
}

export function Tabs({ tabs, active, onChange, states }: { tabs: [string, string][]; active: string; onChange: (k: string) => void; states?: Record<string, TabState> }) {
  return (
    <div className="tabs" role="tablist" onKeyDown={tabKeys}>
      {tabs.map(([k, label]) => (
        <button key={k} role="tab" tabIndex={k === active ? 0 : -1} aria-selected={k === active} className={k === active ? "tab on" : "tab"} onClick={() => onChange(k)}>
          {label}{states?.[k] && <><span className={`tab-dot st-${states[k]}`} aria-hidden="true" /><span className="sr-only"> ({STATE_WORD[states[k]]})</span></>}
        </button>
      ))}
    </div>
  );
}

export type TabState = "empty" | "started" | "done";
const STATE_WORD: Record<TabState, string> = { empty: "nothing entered yet", started: "started", done: "complete" };

/** Tabs gathered under short headings, each with a small marker saying whether anything has been entered (never colour alone). */
export function GroupedTabs({ groups, active, onChange, states }: { groups: { label: string; tabs: [string, string][] }[]; active: string; onChange: (k: string) => void; states?: Record<string, TabState> }) {
  return (
    <div className="tab-groups" role="tablist" onKeyDown={tabKeys}>
      {groups.filter((g) => g.tabs.length).map((g) => (
        <div key={g.label} className="tab-group">
          <span className="tab-group-label">{g.label}</span>
          <div className="tab-group-row">
            {g.tabs.map(([k, label]) => {
              const st = states?.[k];
              return (
                <button key={k} role="tab" tabIndex={k === active ? 0 : -1} aria-selected={k === active} className={k === active ? "tab on" : "tab"} onClick={() => onChange(k)}>
                  {label}
                  {st && <><span className={`tab-dot st-${st}`} aria-hidden="true" /><span className="sr-only"> ({STATE_WORD[st]})</span></>}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

export const Badge = ({ children, tone = "grey" }: { children: ReactNode; tone?: string }) => (
  <span className={`badge ${tone}`}>{children}</span>
);

export const Alert = ({ children, tone = "error" }: { children?: ReactNode; tone?: string }) =>
  children ? (
    <p className={`alert ${tone}`} role="alert">
      <Icon name={tone === "info" ? "info" : "alert"} size={16} /> <span>{children}</span>
    </p>
  ) : null;

export function Field({ label, children, hint }: { label: ReactNode; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

/** A titled group inside a form-grid; `optional` groups say so and start collapsed-looking but stay open for keyboard users. */
export function FormGroup({ title, hint, optional, children }: { title: string; hint?: string; optional?: boolean; children: ReactNode }) {
  return (
    <fieldset className="fgroup span2">
      <legend>{title}{optional && <em> · optional</em>}</legend>
      {hint && <p className="muted fgroup-hint">{hint}</p>}
      <div className="form-grid">{children}</div>
    </fieldset>
  );
}

export function Table({ head, rows, onRow, empty, hint }: { head: string[]; rows: ReactNode[][]; onRow?: (i: number) => void; empty?: string; hint?: string }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>{head.map((h, i) => <th key={h + i}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={head.length} className="empty-cell"><strong>{empty ?? "Nothing here yet."}</strong>{hint && <small>{hint}</small>}</td>
            </tr>
          )}
          {rows.map((r, i) => (
            <tr key={i} className={onRow ? "clickable" : ""} onClick={onRow ? () => onRow(i) : undefined} tabIndex={onRow ? 0 : undefined} onKeyDown={onRow ? (e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); onRow(i); } } : undefined}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Slide-in panel for editing one item without losing your place in the list. */
export function Drawer({ title, onClose, children, wide = false }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onClose]);
  return (
    <div className="drawer-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className={`drawer ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="drawer-head"><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Close"><Icon name="close" size={20} /></button></header>
        <div className="drawer-body">{children}</div>
      </aside>
    </div>
  );
}

export function PageHeader({ title, sub, actions, crumbs }: { title: string; sub?: ReactNode; actions?: ReactNode; crumbs?: [string, string?][] }) {
  return (
    <div className="page-header">
      <div>
        {crumbs && (
          <nav className="crumbs" aria-label="Breadcrumb">
            {crumbs.map(([label, href], i) => (
              <span key={label}>{href ? <a href={href}>{label}</a> : <span aria-current="page">{label}</span>}{i < crumbs.length - 1 && <Icon name="chevronRight" size={14} />}</span>
            ))}
          </nav>
        )}
        <h1>{title}</h1>
        {sub && <p className="muted">{sub}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon = "inbox", title, text, action }: { icon?: IconName; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <span className="empty-icon"><Icon name={icon} size={26} /></span>
      <h3>{title}</h3>
      {text && <p className="muted">{text}</p>}
      {action}
    </div>
  );
}

export const Skeleton = ({ lines = 3 }: { lines?: number }) => (
  <div className="skeleton" aria-busy="true" aria-label="Loading">
    {Array.from({ length: lines }, (_, i) => <div key={i} className="skel" style={{ width: `${92 - i * 14}%` }} />)}
  </div>
);

export const Avatar = ({ name }: { name: string }) => (
  <span className="avatar" aria-hidden="true">{name.slice(0, 2).toUpperCase()}</span>
);

const STEPS: [string, string][] = [["draft", "Draft"], ["submitted", "Submitted"], ["technical_review", "Review"], ["approved", "Approved"], ["published", "Published"]];
const STEP_AT: Record<string, number> = { draft: 0, submitted: 1, technical_review: 2, returned: 2, approved: 3, published: 4, superseded: 4 };

/** Where an engagement is in the review workflow. */
export function Stepper({ status }: { status: string }) {
  const at = STEP_AT[status] ?? 0;
  return (
    <ol className="stepper" aria-label="Workflow progress">
      {STEPS.map(([k, label], i) => (
        <li key={k} className={i < at ? "done" : i === at ? (status === "returned" ? "current warn" : "current") : ""} aria-current={i === at ? "step" : undefined}>
          <span className="dot">{i < at ? <Icon name="check" size={12} /> : i + 1}</span>
          <span className="lbl">{i === at && status === "returned" ? "Returned" : label}</span>
        </li>
      ))}
    </ol>
  );
}

/** Animates a number from 0 to its value. Honours prefers-reduced-motion. */
export function useCountUp(target: number | null, decimals = 0, ms = 900): string {
  const [v, setV] = useState(0);
  const raf = useRef(0);
  useEffect(() => {
    if (target === null || Number.isNaN(target)) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setV(target); return; }
    const t0 = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - t0) / ms);
      setV(target * (1 - Math.pow(1 - p, 3)));
      if (p < 1) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [target, ms]);
  return target === null ? "—" : v.toFixed(decimals);
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(e: unknown) { console.error(e); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="fatal">
        <EmptyState icon="alert" title="Something went wrong" text="The page hit an unexpected problem. Your saved work is safe." action={<button onClick={() => window.location.reload()}>Reload the page</button>} />
      </div>
    );
  }
}

/** Runs an async action; success shows a toast, errors stay next to the button. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note] = useState("");
  async function run<T>(fn: () => Promise<T>, ok = ""): Promise<T | undefined> {
    setBusy(true);
    setError("");
    try {
      const r = await fn();
      if (ok) toast(ok);
      return r;
    } catch (e: any) {
      setError(errText(e.body ?? e.message));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, note, run, setError };
}

export const STAGES: Record<number, string> = {
  2: "Stage 2 Capability development",
  3: "Stage 3 Strategy and tactical plan",
  4: "Stage 4 Operational resource enablement",
  5: "Stage 5 Performance enhancement",
};
export const statusTone = (s: string) =>
  ({ published: "green", approved: "green", draft: "grey", returned: "amber", submitted: "blue", technical_review: "blue" } as Record<string, string>)[s] ?? "grey";


/* "Take me there": a link sets a focus target, the destination page scrolls to it and flashes it once. */
const FOCUS_KEY = "scm.focus";
export function goTo(href: string, focus?: string) {
  if (focus) sessionStorage.setItem(FOCUS_KEY, focus);
  window.location.hash = href;
}
export function peekFocus(prefix: string): string | null {
  const f = sessionStorage.getItem(FOCUS_KEY);
  return f && f.startsWith(prefix) ? f.slice(prefix.length) : null;
}
/** Scroll to and highlight the element when this is the one the user was sent to. Returns true while it is the target. */
export function useFocusTarget(prefix: string, id: string | number, ref: { current: HTMLElement | null }): boolean {
  const mine = peekFocus(prefix) === String(id);
  useEffect(() => {
    if (!mine || !ref.current) return;
    const el = ref.current;
    el.scrollIntoView({ block: "center", behavior: "smooth" });
    el.classList.add("flash");
    const t = window.setTimeout(() => { el.classList.remove("flash"); sessionStorage.removeItem(FOCUS_KEY); }, 3200);
    return () => window.clearTimeout(t);
  }, [mine]);  // eslint-disable-line react-hooks/exhaustive-deps
  return mine;
}

/** Warns before leaving the page or the screen while a form has edits that were not saved. */
export function useDirtyGuard() {
  useEffect(() => {
    let dirty = false;
    let last = window.location.hash;
    let where = "";
    const mark = (e: Event) => {
      const f = (e.target as HTMLElement)?.closest?.("form");
      if (!f) return;
      dirty = true;
      const h = f.closest("section, .card, .drawer")?.querySelector("h2, h3");
      where = (h?.textContent ?? "").trim().slice(0, 60);
    };
    const clear = () => { dirty = false; };
    const before = (e: BeforeUnloadEvent) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };
    let reverting = false;
    const hash = () => {
      if (reverting) { reverting = false; return; }
      if (dirty && !window.confirm(where ? `You have unsaved changes in "${where}". Leave without saving?` : "You have changes that are not saved. Leave without saving?")) { reverting = true; window.location.hash = last; return; }
      dirty = false; last = window.location.hash;
    };
    document.addEventListener("input", mark);
    document.addEventListener("submit", clear, true);
    document.addEventListener("reset", clear, true);
    window.addEventListener("beforeunload", before);
    window.addEventListener("hashchange", hash);
    return () => {
      document.removeEventListener("input", mark); document.removeEventListener("submit", clear, true);
      document.removeEventListener("reset", clear, true); window.removeEventListener("beforeunload", before); window.removeEventListener("hashchange", hash);
    };
  }, []);
}

const STATUS_WORD: Record<string, string> = { draft: "Draft", submitted: "Submitted", technical_review: "In technical review", returned: "Returned to assessor", approved: "Approved", published: "Published", superseded: "Superseded" };
/** The one place a workflow status becomes words for people. */
export const statusLabel = (s: string | null | undefined): string => (s ? STATUS_WORD[s] ?? s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " ") : "—");

/** Turns indicator codes in a sentence (P02-G) into hover/focus hints carrying the indicator's name. */
export function withCodeTips(text: string, names: Record<string, string>): ReactNode {
  return text.split(/(\b[A-Z]\d{2}-[A-Z]{1,2}\b)/).map((part, i) =>
    names[part] ? <abbr key={i} className="code-tip" title={names[part]} tabIndex={0}>{part}</abbr> : part);
}

/** Guided view (default) shows one next step and hides the advanced sections; the choice is remembered on this device. */
const GUIDED_KEY = "scm.guided";
export function useGuided(): [boolean, (v: boolean) => void] {
  const read = () => { try { return localStorage.getItem(GUIDED_KEY) !== "off"; } catch { return true; } };
  const [on, setOn] = useState(read);
  useEffect(() => { const f = () => setOn(read()); window.addEventListener("scm-guided", f); return () => window.removeEventListener("scm-guided", f); }, []);
  return [on, (v: boolean) => { try { localStorage.setItem(GUIDED_KEY, v ? "on" : "off"); } catch { /* private mode */ } window.dispatchEvent(new Event("scm-guided")); }];
}

/** Plain-language meanings for the abbreviations and specialist words used across the app. One list feeds both the hover hints and the Help page. */
export const GLOSSARY: Record<string, { name: string; text: string }> = {
  EHI: { name: "Enterprise Health Index", text: "One overall score out of 100 for how mature the business is, built from every indicator that has been scored. Higher is healthier." },
  FRI: { name: "Funding Readiness Index", text: "A score for how ready the business is to receive funding. It looks at a smaller set of indicators that funders care about." },
  IPS: { name: "Intervention Priority Score", text: "A score that ranks recommended actions, so the most important ones come first. It is worked out from ratings such as importance, urgency and feasibility." },
  VCAM: { name: "VCAM (Value Acceleration Model) stages", text: "The Value Acceleration Model: the staged plan that recommended actions are grouped into, from building capability (stage 2) through to improving performance (stage 5)." },
  Gate: { name: "Funding gate", text: "A pass or fail test a business must meet before a funder can lawfully and prudently work with it, such as being registered or tax compliant. Gates sit outside the health score." },
  Indicator: { name: "Indicator", text: "One thing that is checked and scored from 0 to 5, for example 'Capability in financial management'. Each business area has six." },
  Domain: { name: "Domain (business area)", text: "One of the areas of the business that is assessed, such as finance or operations." },
  Dimension: { name: "Dimension", text: "The angle an area is judged from, such as capability or compliance. Every area is judged on the same six dimensions." },
  Anchor: { name: "Score anchor", text: "A short description of what each score from 0 to 5 looks like, so different assessors score the same way." },
  Rationale: { name: "Rationale", text: "A sentence or two explaining why you gave that score. It is kept as the audit trail and reviewers read it." },
  Grade: { name: "Evidence grade", text: "How strong the proof behind a score is. A = two or more sources including a document, B = one reliable document or observation, C = interview only, D = not enough to score." },
  "Red flag": { name: "Critical red flag", text: "Marks a serious problem that must be dealt with first. Critical indicators that score very low cap the overall classification." },
  "Not applicable": { name: "Not applicable", text: "The indicator does not apply to this business. It is left out of the score once an engagement lead approves the reason." },
  Coverage: { name: "Coverage", text: "How much of the assessment has been scored. If it is too low, no classification is shown because it would not be reliable." },
  Sensitivity: { name: "Sensitivity", text: "Whether the indicators not yet scored could change the result. It tells you if more scoring is worth doing." },
  Engagement: { name: "Engagement", text: "One assessment of one client, from the first questionnaire to the approved report." },
  Provisional: { name: "Provisional score", text: "A score filled in from the client's own answers. It is a starting point to check and replace, not a verified result." },
};

/** An abbreviation with its plain-language meaning on hover, keyboard focus and the Help page. */
export function Term({ k, children }: { k: string; children?: ReactNode }) {
  const g = GLOSSARY[k];
  if (!g) return <>{children ?? k}</>;
  return <abbr className="code-tip term" title={`${g.name}: ${g.text}`} tabIndex={0}>{children ?? k}</abbr>;
}
