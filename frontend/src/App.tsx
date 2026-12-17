import { useEffect, useMemo, useRef, useState } from "react";

import { api, niceDate, useLoad } from "./api";
import { Icon, IconName } from "./icons";
import Dashboard from "./pages/Dashboard";
import Actions from "./pages/Actions";
import Risk from "./pages/Risk";
import Delivery from "./pages/Delivery";
import Engagements from "./pages/Engagements";
import Invitations from "./pages/Invitations";
import Account from "./pages/Account";
import Login from "./pages/Login";
import Participant from "./pages/Participant";
import Portfolio from "./pages/Portfolio";
import Reports from "./pages/Reports";
import Review from "./pages/Review";
import SetPassword from "./pages/SetPassword";
import Settings from "./pages/Settings";
import Workspace from "./pages/Workspace";
import Help from "./pages/Help";
import { Alert, Avatar, Badge, EmptyState, Me, Skeleton, Stepper, Tabs, can, isStaff, statusTone, toast, statusLabel, useDirtyGuard, useGuided, GLOSSARY } from "./ui";
import type { TabState } from "./ui";

type User = { id: number; username: string; role: string; email?: string; first_name?: string; last_name?: string; organisation: { id: number; name: string; kind: string } | null };

function useHash() {
  const [h, setH] = useState(window.location.hash.slice(1) || "/");
  useEffect(() => {
    const f = () => { setH(window.location.hash.slice(1) || "/"); window.scrollTo({ top: 0 }); };
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return h;
}

const PAGE_TITLE: Record<string, string> = { questionnaire: "Participants", workspace: "Scoring", dashboard: "Dashboard", risk: "Risk heat map", actions: "Action plan", delivery: "Detailed findings", review: "Review and approval", reports: "Reports" };
const ROUTE_TITLE = (r: string) => r.startsWith("/portfolio") ? "Portfolio" : r.startsWith("/settings") ? "Settings" : r === "/account" ? "My account" : r.startsWith("/e/") ? "" : "Engagements";

const titleCase = (s: string) => s.replace(/_/g, " ");

export default function App() {
  useDirtyGuard();
  const route = useHash();
  const [me, setMe] = useState<User | null>(null);
  useEffect(() => { const t = ROUTE_TITLE(route); if (t && me) document.title = `${t} · SCM Diagnostic System`; }, [route, me]);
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
    ["/help", "Help and glossary", "info", true],
  ];
  const st = route.match(/^\/settings(?:\/(\w+))?/);
  const known = !!m || !!st || ["/", "/portfolio", "/help", "/account"].includes(route);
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
        <button className="nav-item search-btn" onClick={() => window.dispatchEvent(new Event("scm-search"))}><Icon name="search" size={19} />Search <kbd>Ctrl K</kbd></button>
        <div className="sidebar-foot">
          <a href="#/account" className="who-link" title="My account: profile and password" aria-label="My account">
            <Avatar name={me.username} />
            <span className="who"><strong>{me.username}</strong><small>{titleCase(me.role) || "no role"}</small></span>
          </a>
          <button className="icon-btn" onClick={logout} aria-label="Sign out" title="Sign out"><Icon name="logout" size={18} /></button>
        </div>
      </aside>
      <CommandPalette route={route} staff={isStaff()} leadish={leadish} />
      <div className={`scrim ${menu ? "open" : ""}`} onClick={() => setMenu(false)} />
      <div className="main">
        <header className="topbar">
          <button className="icon-btn" onClick={() => setMenu(true)} aria-label="Open menu"><Icon name="menu" size={22} /></button>
          <img src="/scm-logo.png" alt="SCM" />
        </header>
        <main id="content" className="content">
          <div className="page-enter" key={route.split("/").slice(0, 4).join("/")}>
            {m ? <EngagementPage id={m[1]} tab={m[2]} /> : route === "/account" ? <Account me={me} onSaved={(u) => adopt({ ...me, ...u })} /> : route === "/help" ? <Help /> : route.startsWith("/portfolio") ? (isStaff() ? <Portfolio /> : <section className="card"><EmptyState icon="lock" title="Portfolio is for the consulting team" text="Open one of your engagements from the list instead." action={<a href="#/"><button>Back to engagements</button></a>} /></section>) : st ? (leadish ? <Settings tab={st[1]} onTab={(t) => (window.location.hash = `/settings/${t}`)} /> : <section className="card"><EmptyState icon="lock" title="Settings are for administrators" text="Ask an engagement lead or methodology administrator." /></section>) : known ? <Engagements /> : (
              <section className="card"><EmptyState icon="search" title="Page not found" text="That address does not exist." action={<a href="#/"><button>Back to engagements</button></a>} /></section>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}


const GUIDE_STEPS = ["Gather", "Assess", "Review", "Report"];

/** One plain-language "what to do next" card, worked out from the engagement status and section readiness. */
function NextStep({ e, ready, go, onFull }: { e: any; ready: any; go: (page: string, tab?: string) => void; onFull: () => void }) {
  const secs: any[] = ready?.sections ?? [];
  const req = secs.filter((x) => !x.optional);
  const first = req.find((x) => x.state !== "done");
  const scoring = secs.find((x) => x.tab === "scoring");
  const blockers: any[] = ready?.blockers ?? [];
  let step = 0, title = "", text = "", label = "", target: [string, string?] = ["questionnaire"];
  if (["approved", "published"].includes(e.status)) {
    step = 3; title = "Your report is ready"; text = "The assessment is approved. Download the report in the format you need."; label = "Open reports"; target = ["reports"];
  } else if (["submitted", "technical_review"].includes(e.status)) {
    step = 2; title = "Waiting for review"; text = "A reviewer checks the assessment and approves it or sends it back with comments."; label = "Open review"; target = ["review"];
  } else if (!ready) {
    step = 0; title = "Loading your next step…"; label = "Open participants";
  } else if (!scoring || scoring.state === "empty") {
    step = 0; title = e.status === "returned" ? "Returned for changes" : "Get the client's answers";
    text = "Invite the client's people to fill in the questionnaire. Their answers pre-fill the scoring. You can also score directly if you already have the information."; label = "Invite participants"; target = ["questionnaire"];
  } else if (first) {
    step = 1; title = `Finish: ${first.label}`; text = `${first.summary}. Complete the required sections, then you can send it for review.`; label = `Open ${first.label.toLowerCase()}`; target = ["workspace", first.tab];
  } else if (blockers.length) {
    step = 2; title = "Clear the checks before review"; text = `${blockers.length} check${blockers.length === 1 ? "" : "s"} still block approval. The review page links to each one.`; label = "Open review"; target = ["review"];
  } else {
    step = 2; title = "Ready to send for review"; text = "Every required section is complete and nothing blocks approval."; label = "Open review"; target = ["review"];
  }
  return (
    <section className="card next-step" aria-label="Next step">
      <ol className="guide-steps" aria-label="Progress">
        {GUIDE_STEPS.map((x, i) => <li key={x} className={i < step ? "past" : i === step ? "now" : ""} aria-current={i === step ? "step" : undefined}><span>{i < step ? "✓" : i + 1}</span>{x}</li>)}
      </ol>
      <div className="next-body">
        <div><h2>Next: {title}</h2>{text && <p className="muted">{text}</p>}</div>
        <button className="bigbtn" onClick={() => go(target[0], target[1])}>{label}</button>
      </div>
      <p className="muted guide-foot">You are in guided view, which hides the advanced sections. <button className="link" onClick={onFull}>Show everything</button></p>
    </section>
  );
}

/** Ctrl/Cmd+K (or "/") opens a quick jump to any engagement, page or glossary term. */
function CommandPalette({ route, staff, leadish }: { route: string; staff: boolean; leadish: boolean }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const [engs, setEngs] = useState<any[]>([]);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(t?.tagName) || t?.isContentEditable;
      if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey)) { e.preventDefault(); setOpen(true); }
      else if (e.key === "Escape") setOpen(false);
    };
    const o = () => setOpen(true);
    window.addEventListener("keydown", f); window.addEventListener("scm-search", o);
    return () => { window.removeEventListener("keydown", f); window.removeEventListener("scm-search", o); };
  }, []);
  useEffect(() => { if (open) { setQ(""); setSel(0); window.setTimeout(() => input.current?.focus(), 30); api<any[]>("engagements/").then(setEngs).catch(() => setEngs([])); } }, [open]);
  const eng = route.match(/^\/e\/(\d+)/);
  const items = useMemo(() => {
    const out: { label: string; hint: string; to: string }[] = [
      { label: "Engagements", hint: "Page", to: "/" },
      ...(staff ? [{ label: "Portfolio", hint: "Page", to: "/portfolio" }] : []),
      ...(leadish ? [{ label: "Settings", hint: "Page", to: "/settings" }] : []),
      { label: "Help and glossary", hint: "Page", to: "/help" },
    ];
    if (eng) for (const [k, l] of [["questionnaire", "Participants"], ["workspace", "Scoring"], ["dashboard", "Dashboard"], ["risk", "Risk heat map"], ["actions", "Action plan"], ["delivery", "Detailed findings"], ["review", "Review and approval"], ["reports", "Reports"]]) out.push({ label: l, hint: "This engagement", to: `/e/${eng[1]}/${k}` });
    for (const e of engs) out.push({ label: `${e.name || e.reference}`, hint: `${e.reference} · ${e.client?.name ?? ""}`, to: `/e/${e.id}/workspace` });
    for (const [k, g] of Object.entries(GLOSSARY)) out.push({ label: `${g.name}${/^[A-Z]+$/.test(k) ? ` (${k})` : ""}`, hint: "Glossary", to: "/help" });
    return out;
  }, [engs, eng?.[1], staff, leadish]);
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return (t ? items.filter((i) => `${i.label} ${i.hint}`.toLowerCase().includes(t)) : items.slice(0, 8)).slice(0, 12);
  }, [items, q]);
  if (!open) return null;
  const go = (to: string) => { setOpen(false); window.location.hash = to; };
  return (
    <div className="palette-wrap" onMouseDown={(e) => { if (e.target === e.currentTarget) setOpen(false); }}>
      <div className="palette" role="dialog" aria-modal="true" aria-label="Quick search">
        <input ref={input} value={q} placeholder="Jump to an engagement, page or term…" aria-label="Search" role="combobox" aria-expanded="true" aria-controls="palette-list"
          onChange={(e) => { setQ(e.target.value); setSel(0); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, shown.length - 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
            else if (e.key === "Enter" && shown[sel]) go(shown[sel].to);
          }} />
        <ul id="palette-list" role="listbox">
          {shown.map((i, n) => <li key={i.to + i.label} role="option" aria-selected={n === sel} className={n === sel ? "on" : ""} onMouseEnter={() => setSel(n)} onClick={() => go(i.to)}><span>{i.label}</span><small>{i.hint}</small></li>)}
          {shown.length === 0 && <li className="muted" role="option" aria-selected="false">Nothing matches "{q}"</li>}
        </ul>
        <p className="muted palette-foot">↑ ↓ to move · Enter to open · Esc to close</p>
      </div>
    </div>
  );
}

function EngagementPage({ id, tab }: { id: string; tab?: string }) {
  const eng = useLoad<any>(`engagements/${id}/`);
  const ready = useLoad<any>(isStaff() ? `engagements/${id}/section-readiness/` : null, [id, tab, eng.data?.status, eng.data?.revision]);
  useEffect(() => { document.title = eng.data ? `${PAGE_TITLE[tab ?? ""] ?? "Engagement"} · ${eng.data.name || eng.data.reference} · SCM Diagnostic System` : "SCM Diagnostic System"; }, [eng.data, tab]);
  const [guided, setGuided] = useGuided();
  // Printing or saving as PDF: open every collapsed section so nothing is missing from the page, then put them back.
  useEffect(() => {
    let opened: HTMLDetailsElement[] = [];
    const before = () => { opened = [...document.querySelectorAll<HTMLDetailsElement>("details:not([open])")]; opened.forEach((d) => { d.open = true; }); };
    const after = () => { opened.forEach((d) => { d.open = false; }); opened = []; };
    window.addEventListener("beforeprint", before); window.addEventListener("afterprint", after);
    return () => { window.removeEventListener("beforeprint", before); window.removeEventListener("afterprint", after); };
  }, []);
  if (eng.error) {
    const missing = /no engagement matches|not found|404/i.test(String(eng.error));
    return <section className="card"><EmptyState icon="lock" title={missing ? "You can't open this engagement" : "This engagement could not be loaded"}
      text={missing ? "It may not exist, or you may not have been given access to it. Ask an engagement lead to check that your account is linked to it." : String(eng.error)}
      action={<a href="#/"><button>Back to engagements</button></a>} /></section>;
  }
  if (!eng.data) return <section className="card"><Skeleton lines={4} /></section>;
  const e = eng.data;
  // Pages (routes) keep their old addresses so existing links work; stages group them in the order the work happens.
  const pages: Record<string, string> = { questionnaire: "Participants", workspace: "Scoring", dashboard: "Dashboard", risk: "Risk heat map", actions: "Action plan", delivery: "Detailed findings", review: "Review and approval", reports: "Reports" };
  const stages: [string, string, string[]][] = isStaff()
    ? [["gather", "1. Gather", ["questionnaire"]], ["assess", "2. Assess", ["workspace"]], ["findings", "3. Findings", ["dashboard", "risk"]],
       ["advise", "4. Recommendations", ["actions", "delivery"]], ["report", "5. Report", ["review", "reports"]]]
    : Me.kind === "funder"
      ? [["findings", "Funding view", ["dashboard"]], ["report", "Reports", ["reports"]]]
      : [["findings", "Findings", ["dashboard", "risk"]], ["advise", "Recommendations", ["actions", "delivery"]], ["report", "Reports", ["reports"]]];
  const tabs: [string, string][] = stages.flatMap(([, , ps]) => ps.map((k) => [k, pages[k]] as [string, string]));
  const active = tabs.some(([k]) => k === tab) ? tab! : tabs[0][0];
  const stage = stages.find(([, , ps]) => ps.includes(active))!;
  const stageStates: Record<string, TabState> = {};
  if (isStaff()) {
    const req = (ready.data?.sections ?? []).filter((x: any) => !x.optional);
    if (req.length) stageStates.assess = req.every((x: any) => x.state === "done") ? "done" : req.some((x: any) => x.state !== "empty") ? "started" : "empty";
    stageStates.report = ["approved", "published"].includes(e.status) ? "done" : ["submitted", "technical_review", "returned"].includes(e.status) ? "started" : "empty";
  }
  return (
    <>
      <section className="card">
        <p className="print-only print-head">{e.name || e.reference} · {e.reference} · {e.client.name} · printed {niceDate(new Date().toISOString())}</p>
        <nav className="crumbs" aria-label="Breadcrumb"><a href="#/">Engagements</a><Icon name="chevronRight" size={14} /><span>{e.reference}</span><Icon name="chevronRight" size={14} /><span aria-current="page">{stage[1].replace(/^\d\.\s*/, "")} · {pages[active]}</span></nav>
        <div className="eng-head">
          <div>
            <h1>{e.name || e.reference}</h1>
            <div className="meta">
              <Badge tone={statusTone(e.status)}>{statusLabel(e.status)}</Badge>
              <Badge><Icon name="building" size={12} /> {e.client.name}</Badge>
              <Badge>Tier {e.tier}</Badge>
              <Badge>{e.size_class ? `${e.size_class}${e.size_provisional ? " (provisional)" : ""}` : "size not set"}</Badge>
              <Badge>revision {e.revision}</Badge>
              {e.purpose === "risk" && <Badge tone="blue">Risk and maturity audit</Badge>}
              {can("engagement_lead") && ["draft", "returned"].includes(e.status) && (
                <label className="purpose-pick">Purpose
                  <select value={e.purpose} onChange={(ev) => api(`engagements/${id}/`, { method: "PATCH", body: { purpose: ev.target.value } }).then(() => { eng.reload(); toast("Purpose changed"); })}>
                    <option value="funding">Funding decision and risk (full)</option>
                    <option value="risk">Risk and maturity only (no funding decision)</option>
                  </select>
                </label>
              )}
              {isStaff() && (can("engagement_lead")
                ? <button className="chip switch" role="switch" aria-checked={!!e.tracking_enabled} title="Turns development plans, KPIs, baselines, re-assessments and imports on or off for this engagement"
                    onClick={() => api(`engagements/${id}/tracking/`, { body: { enabled: !e.tracking_enabled } }).then(() => { eng.reload(); toast(e.tracking_enabled ? "Delivery tracking off" : "Delivery tracking on"); })}>
                    <span className="switch-knob" aria-hidden="true" />Delivery tracking: {e.tracking_enabled ? "on" : "off"}</button>
                : <Badge>{e.tracking_enabled ? "tracking on" : "advisory only"}</Badge>)}
            </div>
          </div>
          <Stepper status={e.status} />
        </div>
        <Tabs states={stageStates} tabs={stages.map(([k, l]) => [k, l] as [string, string])} active={stage[0]} onChange={(k) => (window.location.hash = `/e/${id}/${stages.find((x) => x[0] === k)![2][0]}`)} />
        {stage[2].length > 1 && (
          <nav className="subtabs" aria-label={`${stage[1]} sections`}>
            {stage[2].map((k) => <a key={k} href={`#/e/${id}/${k}`} className={k === active ? "on" : ""} aria-current={k === active ? "page" : undefined}>{pages[k]}</a>)}
          </nav>
        )}
      </section>
      {isStaff() && guided && <NextStep e={e} ready={ready.data} onFull={() => setGuided(false)}
        go={(page, t) => { if (t) { try { sessionStorage.setItem("scm.workspaceTab", t); } catch { /* ignore */ } } window.location.hash = `/e/${id}/${page}`; }} />}
      {isStaff() && !guided && <p className="guide-toggle"><button className="link" onClick={() => setGuided(true)}>Switch back to guided view</button></p>}
      {["dashboard", "risk", "actions"].includes(active) && <p className="print-link no-print"><button className="link" onClick={() => window.print()}>Print or save this page as PDF</button></p>}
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
