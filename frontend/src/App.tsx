import { FormEvent, useEffect, useState } from "react";

import { api, useLoad } from "./api";
import Admin from "./pages/Admin";
import Dashboard from "./pages/Dashboard";
import Delivery from "./pages/Delivery";
import Engagements from "./pages/Engagements";
import Invitations from "./pages/Invitations";
import Participant from "./pages/Participant";
import Portfolio from "./pages/Portfolio";
import Reports from "./pages/Reports";
import Review from "./pages/Review";
import SetPassword from "./pages/SetPassword";
import Workspace from "./pages/Workspace";
import { Alert, Badge, Me, Tabs, isStaff, statusTone } from "./ui";

type User = { id: number; username: string; role: string; organisation: { id: number; name: string; kind: string } | null };

function useHash() {
  const [h, setH] = useState(window.location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => setH(window.location.hash.slice(1) || "/");
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return h;
}

export default function App() {
  const route = useHash();
  const [me, setMe] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [backend, setBackend] = useState<"checking" | "ok" | "down">("checking");
  const [error, setError] = useState("");
  const publicRoute = route.match(/^\/p\/([\w-]+)/);
  const setPw = route.match(/^\/set-password\/([\w-]+)\/([\w-]+)/);

  const adopt = (u: User | null) => {
    Object.assign(Me, { role: u?.role ?? "", kind: u?.organisation?.kind ?? "", username: u?.username ?? "" });
    setMe(u);
  };
  useEffect(() => {
    api("health/").then(() => setBackend("ok")).catch(() => setBackend("down"));
    api("auth/csrf/").then(() => api<User | null>("auth/me/")).then(adopt).catch(() => adopt(null)).finally(() => setChecked(true));
  }, []);

  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      adopt(await api<User>("auth/login/", { body: { username: f.get("username"), password: f.get("password") } }));
      setError("");
    } catch (err: any) {
      setError(err.status === 429 ? "Too many attempts. Try again later." : "Invalid username or password");
    }
  }
  const logout = async () => {
    await api("auth/logout/", { method: "POST" });
    adopt(null);
    window.location.hash = "/";
  };

  const header = (
    <header className="app-header">
      <img src="/scm-logo.png" alt="SCM Management Consulting" className="logo" />
      <span className="app-title">Enterprise Diagnostic System</span>
      {me && !publicRoute && (
        <nav className="nav">
          <a href="#/">Engagements</a>
          {isStaff() && <a href="#/portfolio">Portfolio</a>}
          {["engagement_lead", "methodology_admin"].includes(me.role) && <a href="#/admin">Admin</a>}
        </nav>
      )}
      {me && !publicRoute && (
        <span className="user">
          {me.username} · {me.role.replace("_", " ") || "no role"}{" "}
          <button className="link" onClick={logout}>Sign out</button>
        </span>
      )}
    </header>
  );

  if (publicRoute) return <>{header}<Participant token={publicRoute[1]} /></>;
  if (setPw) return <>{header}<SetPassword uid={setPw[1]} token={setPw[2]} /></>;
  if (!checked) return <>{header}<main className="page"><p className="muted">Loading…</p></main></>;
  if (!me) {
    return (
      <>
        {header}
        <main className="page">
          <section className="card narrow">
            <h1>Sign in</h1>
            <form onSubmit={login}>
              <label>Username<input name="username" autoComplete="username" required /></label>
              <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
              <Alert>{error}</Alert>
              <button type="submit">Sign in</button>
            </form>
          </section>
          <p className="status">Backend: {backend}</p>
        </main>
      </>
    );
  }
  const m = route.match(/^\/e\/(\d+)(?:\/(\w+))?/);
  return (
    <>
      {header}
      <main className="page">
        {m ? <EngagementPage id={m[1]} tab={m[2]} /> : route.startsWith("/portfolio") ? <Portfolio /> : route.startsWith("/admin") ? <Admin /> : <Engagements />}
      </main>
    </>
  );
}

function EngagementPage({ id, tab }: { id: string; tab?: string }) {
  const eng = useLoad<any>(`engagements/${id}/`);
  if (eng.error) return <Alert>{eng.error}</Alert>;
  if (!eng.data) return <p className="muted">Loading…</p>;
  const e = eng.data;
  const tabs: [string, string][] = isStaff()
    ? [["workspace", "Assessment"], ["dashboard", "Dashboard"], ["delivery", "Findings and plans"], ["questionnaire", "Participants"], ["review", "Review"], ["reports", "Reports"]]
    : Me.kind === "funder"
      ? [["dashboard", "Funding view"], ["reports", "Reports"]]
      : [["dashboard", "Dashboard"], ["delivery", "Findings and plans"], ["reports", "Reports"]];
  const active = tabs.some(([k]) => k === tab) ? tab! : tabs[0][0];
  return (
    <>
      <section className="card">
        <div className="row">
          <div>
            <h1>{e.name}</h1>
            <span className="muted">
              {e.reference} · {e.client.name} · Tier {e.tier} · {e.size_class || "size not set"}
              {e.size_provisional && e.size_class ? " (provisional)" : ""} · revision {e.revision}
            </span>
          </div>
          <Badge tone={statusTone(e.status)}>{e.status.replace("_", " ")}</Badge>
        </div>
        <Tabs tabs={tabs} active={active} onChange={(k) => (window.location.hash = `/e/${id}/${k}`)} />
      </section>
      {active === "workspace" && <Workspace eng={e} reloadEng={eng.reload} />}
      {active === "dashboard" && <Dashboard eng={e} />}
      {active === "delivery" && <Delivery eng={e} />}
      {active === "questionnaire" && <Invitations eng={e} />}
      {active === "review" && <Review eng={e} reloadEng={eng.reload} />}
      {active === "reports" && <Reports eng={e} />}
    </>
  );
}
