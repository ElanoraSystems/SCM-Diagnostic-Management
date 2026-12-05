import sys; sys.path.insert(0, "/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
# ---------- AUTH
a = C()
r = a.post("auth/login/", {"username": "lee", "password": "wrong"}); rec("A01","Auth","wrong password rejected", r.status_code in (400,401), f"{r.status_code} {r.text[:80]}")
r = a.post("auth/login/", {}); rec("A02","Auth","empty login body rejected without 500", r.status_code in (400,401), f"{r.status_code} {r.text[:80]}")
r = a.post("auth/login/", {"username": "lee' OR '1'='1", "password": "x"}); rec("A03","Auth","SQL-injection-style username rejected", r.status_code in (400,401), f"{r.status_code}")
r = a.post("auth/login/", {"username": "x"*5000, "password": "y"*5000}); rec("A04","Auth","5000-char credentials handled", r.status_code in (400,401,413), f"{r.status_code}")
r = a.post("auth/login/", {"username": None, "password": 123}); rec("A05","Auth","non-string credentials do not crash", r.status_code in (400,401), f"{r.status_code} {r.text[:100]}")
r = a.get("auth/me/"); rec("A06","Auth","anonymous /auth/me/ returns no identity", r.status_code in (401,403) or (r.status_code==200 and not r.text.strip()), f"{r.status_code} {r.text[:60]!r}")
# CSRF
s2 = requests.Session(); r = s2.post(BASE+"auth/login/", json={"username":"lee","password":PW["lee"]}); rec("A07","Auth","login without CSRF token refused", r.status_code == 403, r.status_code)
l = C("lee"); me = l.get("auth/me/").json(); rec("A08","Auth","login then /me returns user", me.get("username")=="lee", me)
ck = {c.name: (c.secure, c.has_nonstandard_attr("HttpOnly")) for c in l.s.cookies}; rec("A09","Auth","session cookie HttpOnly", ck.get("sessionid",(0,0))[1], ck)
r = l.post("auth/logout/"); r2 = l.get("auth/me/"); rec("A10","Auth","logout invalidates session (me has no identity)", r2.status_code in (401,403) or not r2.text.strip(), f"{r.status_code}/{r2.status_code} {r2.text[:60]!r}")
# old session cookie reuse after logout
# unauthenticated sweep
anon = C()
paths = ["clients/","engagements/","engagements/1/","engagements/1/responses/","engagements/1/risk/","engagements/1/evidence/","engagements/1/reports/","engagements/1/dashboard/","engagements/1/audit/","engagements/1/export/","engagements/1/invitations/","engagements/1/findings/","engagements/1/interventions/","engagements/1/plans/","users/","organisations/","portfolio/","lookups/","methodology/current/","settings/indicators/","settings/versions/","funding/handoff/1/","imports/commit/1/"]
bad = []
for p in paths:
    r = anon.get(p)
    if r.status_code not in (401,403): bad.append((p, r.status_code))
rec("A12","Auth","anonymous access refused on %d endpoints"%len(paths), not bad, bad)
for p in ["p/questionnaire/","p/answers/","p/submit/","p/consent/"]:
    r = anon.get(p) if p.endswith("questionnaire/") else (anon.put(p, {"answers":{}}) if p.endswith("answers/") else anon.post(p, {})); rec("A13","Auth",f"participant endpoint {p} without session token", r.status_code in (401,403), r.status_code)
# ---------- RBAC matrix
GETS = ["engagements/{e}/","engagements/{e}/responses/","engagements/{e}/risk/","engagements/{e}/evidence/","engagements/{e}/reports/","engagements/{e}/dashboard/","engagements/{e}/audit/","engagements/{e}/export/","engagements/{e}/invitations/","engagements/{e}/findings/","engagements/{e}/interventions/","engagements/{e}/plans/","engagements/{e}/comments/","engagements/{e}/gates/","engagements/{e}/blockers/","engagements/{e}/flow/","engagements/{e}/kpis/","engagements/{e}/beneficiaries/","engagements/{e}/baseline/","engagements/{e}/readiness/","engagements/{e}/events/","engagements/{e}/funders/"]
users = ["lee","ann","rev","admin_m","client_view","client_edit","view_acme","funder_view","view_greenloop"]
matrix = {}
for u in users:
    c = C(u); matrix[u] = {}
    for e in (1,2,3):
        for g in GETS:
            r = c.get(g.format(e=e)); matrix[u][(e,g)] = r.status_code
json.dump({u:{f"{k[0]}|{k[1]}":v for k,v in d.items()} for u,d in matrix.items()}, open("/tmp/claude-0/s/060677012201/scratchpad/qa2/matrix.json","w"))
def rows(u, e): return {g: matrix[u][(e,g)] for g in GETS}
# 500s anywhere
fives = [(u,k,v) for u,d in matrix.items() for k,v in d.items() if v >= 500]; rec("R01","RBAC/API","no 5xx on any GET for any role (%d requests)"%sum(len(d) for d in matrix.values()), not fives, fives[:10])
# other client must not see engagement 2 (Acme) data
leak = [(u,e,g,v) for u in ("client_view","client_edit","view_greenloop") for (e,g),v in matrix[u].items() if e==2 and v==200]
rec("R02","RBAC","client of ANOTHER organisation cannot read Acme (published) engagement", not leak, leak[:8])
leak = [(u,e,g,v) for u in ("view_acme","view_greenloop","client_view") for (e,g),v in matrix[u].items() if e==3 and v==200 and u!="view_greenloop"]
rec("R03","RBAC","clients cannot read another client's approved (unpublished) engagement 3", not leak, leak[:8])
leak = [(u,g,v) for u in ("client_view","client_edit") for (e,g),v in matrix[u].items() if e==1 and v==200]
rec("R04","RBAC","client user cannot read their OWN unpublished (draft) engagement", not leak, leak[:10])
leak = [(u,e,g,v) for u in ("funder_view",) for (e,g),v in matrix[u].items() if v==200 and not (e==2)]
rec("R05","RBAC","funder cannot read engagements they are not linked to", not leak, leak[:8])
fe = {g:v for (e,g),v in matrix["funder_view"].items() if e==2 and v==200}
rec("R06","RBAC","funder access on linked engagement limited (info only)", len(fe) <= 6, fe)
cv = {g:v for (e,g),v in matrix["view_acme"].items() if e==2 and v==200}
print("view_acme 200s on eng2:", sorted(cv))
for g in ("engagements/{e}/audit/","engagements/{e}/export/","engagements/{e}/invitations/","engagements/{e}/comments/","engagements/{e}/events/","engagements/{e}/beneficiaries/","engagements/{e}/funders/"):
    v = matrix["view_acme"][(2,g)]; rec("R07","RBAC",f"client viewer on own published engagement: {g.split('/')[-2]} is staff-only", v in (401,403,404), f"{v}")
for g in ("engagements/{e}/audit/","engagements/{e}/export/","engagements/{e}/events/"):
    v = matrix["funder_view"][(2,g)]; rec("R08","RBAC",f"funder: {g.split('/')[-2]} refused", v in (401,403,404), f"{v}")
# throttle
t = C(); codes = [t.post("auth/login/", {"username":"nobody","password":"x"}).status_code for _ in range(25)]
rec("A11","Auth","login throttle engages (20/hour)", 429 in codes, f"codes tail {codes[-6:]}")
save("api1")
