import sys; sys.path.insert(0, "/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
l = C("lee"); ann = C("ann"); rev = C("rev"); cv = C("view_acme"); fund = C("funder_view")
cid = [c for c in l.get("clients/").json() if c["name"].startswith("Acme")][0]["id"]
base = {"name": "QA Engagement", "client": cid, "tier": 2, "sector": "Community, Social and Personal Services", "segments": [], "scope": "qa"}
def mk(**kw):
    b = dict(base); b.update(kw); return l.post("engagements/", b)
def bad(i, title, r, want=(400,), note=""):
    ok = r.status_code in want
    rec(i, "Validation", title, ok, f"HTTP {r.status_code} {'(HTML error page)' if r.text.startswith('<!DOCTYPE') else r.text[:100]!r} {note}")
n = 0
def V(title, r, want=(400,)):
    global n; n += 1; bad(f"V{n:02d}", title, r, want)
V("create: empty body", l.post("engagements/", {}))
V("create: blank name", mk(name=""))
V("create: tier 'x'", mk(tier="x")); V("create: tier null", mk(tier=None)); V("create: tier 9", mk(tier=9))
V("create: fte -5", mk(fte=-5)); V("create: fte 'abc'", mk(fte="abc"))
V("create: turnover -100", mk(turnover_zar="-100")); V("create: turnover 'NaN'", mk(turnover_zar="NaN")); V("create: turnover 'abc'", mk(turnover_zar="abc"))
V("create: funding_requested 'abc'", mk(funding_requested_zar="abc"))
V("create: period_end before period_start", mk(period_start="2026-12-31", period_end="2026-01-01"))
V("create: invalid calendar date 2026-13-45", mk(period_start="2026-13-45")); V("create: date 0000-00-00", mk(period_start="0000-00-00"))
V("create: profile is a string, not an object", mk(profile="str"))
V("create: segments given as string", mk(segments="S2"))
V("create: name 10,000 chars", mk(name="N"*10000), want=(400,413))
V("create: name 300 chars (field max 200)", mk(name="N"*300), want=(400,))
V("create: client missing", mk(client=None)); V("create: client 99999", mk(client=99999)); V("create: client = consultancy org", mk(client=1))
V("create: sector not configured", mk(sector="Nope")); V("create: segment not configured", mk(segments=["ZZ"]))
V("create: reviewer refused", rev.post("engagements/", dict(base)), want=(403,))
V("create: client viewer refused", cv.post("engagements/", dict(base)), want=(403,))
V("create: funder refused", fund.post("engagements/", dict(base)), want=(403,))
r = mk(name="Ünïcödé ☃ 日本語 😀 <script>alert(1)</script> & <b>x</b>"); V("create: unicode + HTML in name accepted", r, want=(201,))
uni = r.json() if r.status_code == 201 else {}
r = mk(status="published", tenant=999, revision=50); d = r.json() if r.status_code == 201 else {}
rec("V90","Mass-assignment","status/revision/tenant in create body ignored", d.get("status")=="draft" and d.get("revision")==1, {k: d.get(k) for k in ("status","revision")})
r = mk(enterprise_ref="X"); d = r.json() if r.status_code == 201 else {}
rec("V91","Validation","free-text enterprise_ref rejected or normalised (ref format is E-YY-NNNNNN-C)", r.status_code == 400 or (d.get("enterprise_ref","") != "X"), f"{r.status_code} ref={d.get('reference')}")
r2 = mk(enterprise_ref="X"); d2 = r2.json() if r2.status_code == 201 else {}
rec("V92","Data integrity","two engagements cannot be created with the same hand-typed enterprise_ref and the same reference", not (d and d2 and d.get("reference") == d2.get("reference")), f"{d.get('reference')} / {d2.get('reference')}")
r = mk(); eid = r.json()["id"] if r.status_code == 201 else None
rec("V93","Engagement","normal create works", r.status_code == 201, r.status_code)
# duplicate double-submit
import concurrent.futures as cf
def one(_): return mk(name="DOUBLE SUBMIT").status_code
with cf.ThreadPoolExecutor(6) as ex: codes = list(ex.map(one, range(6)))
refs = [e["reference"] for e in l.get("engagements/").json() if e["name"]=="DOUBLE SUBMIT"]
rec("V94","Concurrency","6 simultaneous creates give unique references", len(refs) == len(set(refs)) and all(c == 201 for c in codes), f"codes={codes} refs={refs}")
# PATCH validation
for t, body in [("tier 'x'", {"tier": "x"}), ("fte -1", {"fte": -1}), ("fte 'abc'", {"fte": "abc"}), ("turnover 'abc'", {"turnover_zar": "abc"}), ("bad date", {"period_start": "2026-02-30"}), ("name blank", {"name": ""}), ("name 500 chars", {"name": "x"*500}), ("segments ['ZZ']", {"segments": ["ZZ"]}), ("sector unknown", {"sector": "Nope"}), ("assessor = user of other org", {"assessor": 7})]:
    n += 1; bad(f"V{n:02d}", f"update: {t}", l.patch(f"engagements/{eid}/", body))
r = l.patch(f"engagements/{eid}/", {"status": "published", "revision": 9, "reference": "HACK", "tenant": 5}); d = r.json() if r.ok else {}
rec("V95","Mass-assignment","PATCH cannot change status/revision/reference/tenant", d.get("status")=="draft" and d.get("reference")!="HACK" and d.get("revision")==1, {k: d.get(k) for k in ("status","reference","revision")})
for who, c in (("assessor ann", ann), ("client viewer", cv), ("funder", fund), ("reviewer", rev)):
    r = c.patch(f"engagements/{eid}/", {"name": "changed by " + who}); rec("V96","RBAC",f"PATCH engagement as {who}", (r.status_code==200) if who in("assessor ann",) else r.status_code in (403,404), r.status_code)
save("api2")
