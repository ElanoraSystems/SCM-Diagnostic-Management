import { FormEvent, useEffect, useState } from "react";

import { api } from "../api";
import { Icon } from "../icons";

/** Deterministic mini "heatmap" that echoes the product: scores 0-5 appearing cell by cell. */
const CELLS = Array.from({ length: 36 }, (_, i) => ((i * 7 + (i % 5) * 3 + Math.floor(i / 6)) % 6));

const FEATURES: [Parameters<typeof Icon>[0]["name"], string, string][] = [
  ["shield", "Audit-grade evidence", "Every score is graded, linked to proof and signed off by a reviewer."],
  ["target", "Funding readiness in one view", "Gates, FRI and critical gaps, reconciled across every report."],
  ["file", "Five reports, one source of truth", "Owner, funder, full, hand-over and technical, from one approved snapshot."],
];

export default function Login({ onLogin, backend, notice }: { onLogin: (u: string, p: string) => Promise<string | null>; backend: "checking" | "ok" | "down"; notice?: string }) {
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [shaking, setShaking] = useState(false);
  const [forgot, setForgot] = useState(false);
  const [sent, setSent] = useState(false);

  async function sendReset(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const id = String(new FormData(e.currentTarget).get("identifier") ?? "").trim();
    setBusy(true); setError("");
    try { await api("auth/forgot-password/", { body: { identifier: id } }); setSent(true); }
    catch (err: any) { setError(err.status === 429 ? "Too many requests. Please wait a while and try again." : "Cannot reach the server. Check your connection."); }
    setBusy(false);
  }
  useEffect(() => { document.title = "Sign in · SCM Diagnostic System"; }, []);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    const err = await onLogin(String(f.get("username")), String(f.get("password")));
    setBusy(false);
    if (err) {
      setError(err);
      setShaking(true); // replay the shake without remounting, so what the user typed is kept
      setTimeout(() => setShaking(false), 500);
    }
  }

  return (
    <div className="login">
      <aside className="login-brand" aria-hidden="false">
        <div className="orb orb-a" /><div className="orb orb-b" /><div className="orb orb-c" />
        <div className="login-grid" />
        <div className="login-brand-inner">
          <span className="eyebrow rise" style={{ ["--d" as any]: "0ms" }}><Icon name="sparkle" size={14} /> Enterprise Diagnostic System</span>
          <h1 className="rise" style={{ ["--d" as any]: "80ms" }}>Know the true health of every enterprise you fund.</h1>
          <p className="lead rise" style={{ ["--d" as any]: "160ms" }}>
            A structured, evidence-based diagnostic for waste-sector enterprises: assess, verify, prioritise and report, with every number traceable.
          </p>
          <div className="mini-heat" role="img" aria-label="Illustration of a maturity heatmap">
            {CELLS.map((v, i) => <span key={i} className={`mh mh-${v}`} style={{ ["--i" as any]: i }} />)}
          </div>
          <ul className="feature-list">
            {FEATURES.map(([icon, title, text], i) => (
              <li key={title} className="rise" style={{ ["--d" as any]: `${300 + i * 110}ms` }}>
                <span className="feature-icon"><Icon name={icon} size={18} /></span>
                <span><strong>{title}</strong><small>{text}</small></span>
              </li>
            ))}
          </ul>
        </div>
        <p className="login-foot">© SCM Management Consulting (Pty) Ltd</p>
      </aside>

      <main className="login-panel">
        <div className="login-card rise" style={{ ["--d" as any]: "100ms" }}>
          <img src="/scm-logo.png" alt="SCM Management Consulting" className="login-logo" />
          {forgot ? (
            <>
              <h2>Reset your password</h2>
              {sent ? (
                <>
                  <p className="alert info">If that account exists and has an email address, a reset link is on its way. It works once and expires in a few days.</p>
                  <button type="button" className="btn-primary wide" onClick={() => { setForgot(false); setSent(false); }}>Back to sign in</button>
                </>
              ) : (
                <>
                  <p className="muted">Enter your username or email and we will send you a link to choose a new password.</p>
                  <form onSubmit={sendReset}>
                    <label className="input-wrap">
                      <span>Username or email</span>
                      <div className="input-icon"><Icon name="user" size={18} /><input name="identifier" autoFocus required autoComplete="username" /></div>
                    </label>
                    {error && <p className="alert" role="alert"><Icon name="alert" size={16} /> {error}</p>}
                    <button type="submit" className={`btn-primary wide ${busy ? "loading" : ""}`} disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>
                  </form>
                  <p className="login-help"><a href="#/" onClick={(e) => { e.preventDefault(); setForgot(false); setError(""); }}>Back to sign in</a></p>
                </>
              )}
            </>
          ) : (
            <>
          <h2>Welcome back</h2>
          <p className="muted">Sign in to continue to your workspace.</p>
          {notice && <p className="alert info">{notice}</p>}
          <form onSubmit={submit} className={shaking ? "shake" : ""}>
            <label className="input-wrap">
              <span>Username</span>
              <div className="input-icon"><Icon name="user" size={18} /><input name="username" autoComplete="username" autoFocus required placeholder="your.username" /></div>
            </label>
            <label className="input-wrap">
              <span>Password</span>
              <div className="input-icon">
                <Icon name="lock" size={18} />
                <input name="password" type={show ? "text" : "password"} autoComplete="current-password" required placeholder="••••••••" />
                <button type="button" className="icon-btn" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>
                  <Icon name={show ? "eyeOff" : "eye"} size={18} />
                </button>
              </div>
            </label>
            {error && <p className="alert" role="alert"><Icon name="alert" size={16} /> {error}</p>}
            <p className="forgot-row"><a href="#/" onClick={(e) => { e.preventDefault(); setForgot(true); setError(""); }}>Forgot your password?</a></p>
            <button type="submit" className={`btn-primary wide ${busy ? "loading" : ""}`} disabled={busy}>
              {busy ? "Signing in…" : <>Sign in <Icon name="arrowRight" size={18} /></>}
            </button>
          </form>
            </>
          )}
          <p className="login-help">Need access? Ask your engagement lead to invite you.</p>
          <p className={`status-dot ${backend}`}><span /> {backend === "ok" ? "All systems operational" : backend === "down" ? "Cannot reach the server" : "Checking connection…"}</p>
        </div>
      </main>
    </div>
  );
}
