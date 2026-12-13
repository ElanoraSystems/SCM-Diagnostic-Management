import { useEffect, useState } from "react";

import { api, useLoad } from "./api";
import { Icon, IconName } from "./icons";
import Dashboard from "./pages/Dashboard";
import Actions from "./pages/Actions";
import Risk from "./pages/Risk";
import Delivery from "./pages/Delivery";
import Engagements from "./pages/Engagements";
import Invitations from "./pages/Invitations";
import Login from "./pages/Login";
import Participant from "./pages/Participant";
import Portfolio from "./pages/Portfolio";
import Reports from "./pages/Reports";
import Review from "./pages/Review";
import SetPassword from "./pages/SetPassword";
import Settings from "./pages/Settings";
import Workspace from "./pages/Workspace";
import { Alert, Avatar, Badge, EmptyState, Me, Skeleton, Stepper, Tabs, can, isStaff, statusTone, toast, useDirtyGuard } from "./ui";

type User = { id: number; username: string; role: string; organisation: { id: number; name: string; kind: string } | null };

function useHash() {
  const [h, setH] = useState(window.location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => { setH(window.location.hash.slice(1) || "/"); window.scrollTo({ top: 0 }); };
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return h;
}

const titleCase = (s: string) => s.replace(/_/g, " ");

export default function App() {
  useDirtyGuard();
  const route = useHash();
  const [me, setMe] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [backend, setBackend] = useState<"checking" | "ok" | "down">("checking");
  const [menu, setMenu] = useState(false);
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
  useEffect(() => setMenu(false), [route]);
  useEffect(() => {
    // The server says the session is gone: return to sign-in with an explanation instead of a broken page.
    const expired = () => { adopt(null); toast("Your session expired. Please sign in again.", "info"); };
    window.addEventListener("session-expired", expired);
    return () => window.removeEventListener("session-expired", expired);
  }, []);

  async function login(username: string, password: string): Promise<string | null> {
    try {
      adopt(await api<User>("auth/login/", { body: { username, password } }));
      toast(`Welcome back, ${username}`);
      return null;
    } catch (err: any) {
      return err.status === 429 ? "Too many attempts. Please wait a while and try again." : err.status ? "That username and password do not match." : "Cannot reach the server. Check your connection.";
    }
  }
  const logout = async () => {
    await api("auth/logout/", { method: "POST" });
    adopt(null);
    window.location.hash = "/";
  };

  /* public pages: no account needed */
  if (publicRoute || setPw) {
    return (
      <div className="public">
        <header className="public-bar"><img src="/scm-logo.png" alt="SCM Management Consulting" /></header>
        {publicRoute ? <Participant token={publicRoute[1]} /> : <SetPassword uid={setPw![1]} token={setPw![2]} />}
      </div>
    );
  }
  if (!checked) return <div className="fatal"><Skeleton lines={3} /></div>;
  if (!me) return <Login onLogin={login} backend={backend} />;

  const leadish = ["engagement_lead", "methodology_admin"].includes(me.role);
  const m = route.match(/^\/e\/(\d+)(?:\/(\w+))?/);
  const nav: [string, string, IconName, boolean][] = [
    ["/", "Engagements", "clipboard", true],
    ["/portfolio", "Portfolio", "chart", isStaff()],
    ["/settings", "Settings", "sliders", leadish],
  ];
  const st = route.match(/^\/settings(?:\/(\w+))?/);
  const known = !!m || !!st || ["/", "/portfolio"].includes(route);
  return (
    <div className="shell">
      <a href="#content" className="skip">Skip to content</a>
      <aside className={`sidebar ${menu ? "open" : ""}`} aria-label="Main navigation">
        <div className="brand"><img src="/scm-logo.png" alt="SCM" /><span><small>Diagnostic System</small></span></div>
        <span className="nav-label">Workspace</span>
        {nav.filter(([, , , show]) => show).map(([href, label, icon]) => {
          const on = href === "/" ? route === "/" || !!m : route.startsWith(href);
          return <a key={href} href={`#${href}`} className={`nav-item ${on ? "on" : ""}`} aria-current={on ? "page" : undefined}><Icon name={icon} size={19} />{label}</a>;
        })}
        <div className="sidebar-foot">
          <Avatar name={me.username} />
          <span className="who"><strong>{me.username}</strong><small>{titleCase(me.role) || "no role"}</small></span>
          <button className="icon-btn" onClick={logout} aria-label="Sign out" title="Sign out"><Icon name="logout" size={18} /></button>
        </div>
      </aside>
      <div className={`scrim ${menu ? "open" : ""}`} onClick={() => setMenu(false)} />
      <div className="main">
        <header className="topbar">
          <button className="icon-btn" onClick={() => setMenu(true)} aria-label="Open menu"><Icon name="menu" size={22} /></button>
          <img src="/scm-logo.png" alt="SCM" />
        </header>
        <main id="content" className="content">
          <div className="page-enter" key={route.split("/").slice(0, 4).join("/")}>
            {m ? <EngagementPage id={m[1]} tab={m[2]} /> : route.startsWith("/portfolio") ? (isStaff() ? <Portfolio /> : <section className="card"><EmptyState icon="lock" title="Portfolio is for the consulting team" text="Open one of your engagements from the list instead." action={<a href="#/"><button>Back to engagements</button></a>} /></section>) : st ? (leadish ? <Settings tab={st[1]} onTab={(t) => (window.location.hash = `/settings/${t}`)} /> : <section className="card"><EmptyState icon="lock" title="Settings are for administrators" text="Ask an engagement lead or methodology administrator." /></section>) : known ? <Engagements /> : (
              <section className="card"><EmptyState icon="search" title="Page not found" text="That address does not exist." action={<a href="#/"><button>Back to engagements</button></a>} /></section>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

function EngagementPage({ id, tab }: { id: string; tab?: string }) {
  const eng = useLoad<any>(`engagements/${id}/`);
  useEffect(() => { document.title = eng.data ? `${eng.data.reference} · SCM Diagnostic System` : "SCM Diagnostic System"; }, [eng.data]);
  if (eng.error) return <section className="card"><Alert>{eng.error}</Alert><a href="#/">Back to engagements</a></section>;
  if (!eng.data) return <section className="card"><Skeleton lines={4} /></section>;
  const e = eng.data;
  // Pages (routes) keep their old addresses so existing links work; stages group them in the order the work happens.
  const pages: Record<string, string> = { questionnaire: "Participants", workspace: "Scoring", dashboard: "Dashboard", risk: "Risk heat map", actions: "Action plan", delivery: isStaff() ? "Findings and working detail" : "Shared findings", review: "Review and approval", reports: "Reports" };
  const stages: [string, string, string[]][] = isStaff()
    ? [["gather", "1. Gather", ["questionnaire"]], ["assess", "2. Assess", ["workspace"]], ["findings", "3. Findings", ["dashboard", "risk"]],
       ["advise", "4. Recommendations", ["actions", "delivery"]], ["report", "5. Report", ["review", "reports"]]]
    : Me.kind === "funder"
      ? [["findings", "Funding view", ["dashboard"]], ["report", "Reports", ["reports"]]]
      : [["findings", "Findings", ["dashboard", "risk"]], ["advise", "Recommendations", ["actions", "delivery"]], ["report", "Reports", ["reports"]]];
  const tabs: [string, string][] = stages.flatMap(([, , ps]) => ps.map((k) => [k, pages[k]] as [string, string]));
  const active = tabs.some(([k]) => k === tab) ? tab! : tabs[0][0];
  const stage = stages.find(([, , ps]) => ps.includes(active))!;
  return (
    <>
      <section className="card">
        <nav className="crumbs" aria-label="Breadcrumb"><a href="#/">Engagements</a><Icon name="chevronRight" size={14} /><span aria-current="page">{e.reference}</span></nav>
        <div className="eng-head">
          <div>
            <h1>{e.name}</h1>
            <div className="meta">
              <Badge tone={statusTone(e.status)}>{titleCase(e.status)}</Badge>
              <Badge><Icon name="building" size={12} /> {e.client.name}</Badge>
              <Badge>Tier {e.tier}</Badge>
              <Badge>{e.size_class ? `${e.size_class}${e.size_provisional ? " (provisional)" : ""}` : "size not set"}</Badge>
              <Badge>revision {e.revision}</Badge>
              {isStaff() && (can("engagement_lead")
                ? <button className="chip" aria-pressed={!!e.tracking_enabled} title="Turns development plans, KPIs, baselines, re-assessments and imports on or off for this engagement"
                    onClick={() => api(`engagements/${id}/tracking/`, { body: { enabled: !e.tracking_enabled } }).then(() => { eng.reload(); toast(e.tracking_enabled ? "Delivery tracking off" : "Delivery tracking on"); })}>
                    Delivery tracking: {e.tracking_enabled ? "on" : "off"}</button>
                : <Badge>{e.tracking_enabled ? "tracking on" : "advisory only"}</Badge>)}
            </div>
          </div>
          <Stepper status={e.status} />
        </div>
        <Tabs tabs={stages.map(([k, l]) => [k, l] as [string, string])} active={stage[0]} onChange={(k) => (window.location.hash = `/e/${id}/${stages.find((x) => x[0] === k)![2][0]}`)} />
        {stage[2].length > 1 && (
          <nav className="subtabs" aria-label={`${stage[1]} sections`}>
            {stage[2].map((k) => <a key={k} href={`#/e/${id}/${k}`} className={k === active ? "on" : ""} aria-current={k === active ? "page" : undefined}>{pages[k]}</a>)}
          </nav>
        )}
      </section>
      <div className="page-enter" key={active}>
        {active === "workspace" && <Workspace eng={e} reloadEng={eng.reload} />}
        {active === "dashboard" && <Dashboard eng={e} />}
        {active === "risk" && <Risk eng={e} goReports={() => (window.location.hash = `/e/${id}/reports`)} />}
        {active === "actions" && <Actions eng={e} />}
        {active === "delivery" && <Delivery eng={e} />}
        {active === "questionnaire" && <Invitations eng={e} />}
        {active === "review" && <Review eng={e} reloadEng={eng.reload} />}
        {active === "reports" && <Reports eng={e} />}
      </div>
    </>
  );
}
