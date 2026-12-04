import { ReactNode, useState } from "react";

import { errText } from "./api";

export const Me = { role: "", kind: "", username: "" };
export const isStaff = () => ["assessor", "reviewer", "engagement_lead", "methodology_admin"].includes(Me.role);
export const can = (...roles: string[]) => roles.includes(Me.role);

export function Tabs({ tabs, active, onChange }: { tabs: [string, string][]; active: string; onChange: (k: string) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map(([k, label]) => (
        <button key={k} role="tab" aria-selected={k === active} className={k === active ? "tab on" : "tab"} onClick={() => onChange(k)}>
          {label}
        </button>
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
      {children}
    </p>
  ) : null;

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>{head.map((h) => <th key={h}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={head.length} className="muted">
                Nothing here yet.
              </td>
            </tr>
          )}
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Runs an async action and shows its error or a success note next to the button. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  async function run<T>(fn: () => Promise<T>, ok = ""): Promise<T | undefined> {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const r = await fn();
      setNote(ok);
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
