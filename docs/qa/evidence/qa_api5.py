import sys,time; sys.path.insert(0,"/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
l=C("lee"); a=C("ann"); rv=C("rev"); cv=C("client_view"); fu=C("funder_view"); am=C("admin_m")
def ok(r,*c): return r.status_code in c
def ex(r): return f"{r.status_code} {r.text[:100]!r}"
# self-approval where reviewer == assessor
me=rv.get("auth/me/").json(); rid=me["id"]; print("rev id",rid)
r=l.post("engagements/",{"name":"QA5 selfapp","client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[]}); E=r.json()["id"]
r=l.patch(f"engagements/{E}/",{"assessor":rid}); print("assign rev as assessor:",r.status_code,r.json().get("assessor"))
l.post(f"engagements/{E}/transition/",{"to":"submitted"}); rv.post(f"engagements/{E}/transition/",{"to":"technical_review"})
r=rv.post(f"engagements/{E}/transition/",{"to":"approved"}); rec("SoD1","sod","reviewer==assessor cannot approve",ok(r,403),ex(r))
# settings / admin RBAC
for who,c in (("assessor",a),("lead",l),("client",cv),("funder",fu),("reviewer",rv)):
    r=c.post("settings/domains/",{"code":"DXX","name":"hack"}); rec(f"A1-{who}","rbac",f"{who} cannot create domain",ok(r,403,404),ex(r))
    r=c.get("users/"); exp=(200,) if who=="lead" else (403,404); rec(f"A2-{who}","rbac",f"{who} users list expects {exp}",ok(r,*exp),ex(r))
for who,c in (("client",cv),("funder",fu)):
    r=c.get("settings/indicators/"); rec(f"A3-{who}","rbac",f"{who} cannot read settings",ok(r,403,404),ex(r))
    r=c.get("organisations/"); rec(f"A4-{who}","rbac",f"{who} cannot list orgs",ok(r,403,404),ex(r))
    r=c.get("portfolio/"); rec(f"A5-{who}","rbac",f"{who} portfolio",ok(r,403,404,200),ex(r))
r=l.post("users/",{"username":"qa_u1","email":"a@","role":"assessor"}); rec("U01","validation","invalid email 'a@' rejected",ok(r,400),ex(r))
r=l.post("users/",{"username":"qa u 2","email":"u2@x.co","role":"assessor"}); rec("U02","validation","username with space rejected",ok(r,400),ex(r))
r=l.post("users/",{"username":"x"*300,"email":"u3@x.co","role":"assessor"}); rec("U03","validation","300-char username -> 400",ok(r,400),ex(r))
r=l.post("users/",{"username":"qa_u4","email":"u4@x.co","role":"superuser"}); rec("U04","validation","bad role",ok(r,400),ex(r))
r=l.post("users/",{"username":"QA_U5","email":"u5@x.co","role":"assessor"}); r2=l.post("users/",{"username":"qa_u5","email":"u5@x.co","role":"assessor"}); rec("U05","validation","case-insensitive duplicate username",ok(r2,400),ex(r2))
r=l.post("users/",{"username":"qa_u6","email":"u6@x.co","role":"client_viewer","organisation":3}); rec("U06","validation","role/org kind mismatch",ok(r,400),ex(r))
r=l.patch("users/999999/",{"role":"assessor"}); rec("U07","rbac","unknown user 404",ok(r,404),ex(r))
r=l.patch(f"users/{me['id']}/",{"role":"bogus"}); rec("U08","validation","bad role patch",ok(r,400),ex(r))
r=l.patch("users/1/",{"is_active":False}); rec("U09","validation","self-deactivate blocked",ok(r,400),ex(r))
r=l.patch("users/1/",{"role":"assessor"}); rec("U10","rbac","lead demotes self (last lead lockout)?",ok(r,400,403),ex(r)+" (potential risk if 200)")
# settings validation (admin_m)
r=am.post("settings/domains/",{"code":"","name":""}); rec("ST1","settings","blank domain rejected",ok(r,400),ex(r))
r=am.post("settings/bands/",{"name":"x","lower":"abc","horizon":"","meaning":""}); rec("ST2","settings","non-numeric band lower -> 400",ok(r,400),ex(r))
r=am.post("settings/indicators/",{"code":"ZZ","title":"t","weight":-1}); rec("ST3","settings","negative weight / bad fk -> 400",ok(r,400),ex(r))
r=am.get("settings/indicators/?q="+"%25"*50); rec("ST4","settings","search weird q",ok(r,200),ex(r))
r=am.put("settings/versions/999/"); rec("ST5","settings","unknown version 404/405",ok(r,404,405),ex(r))
# reports special chars
nm="Ünïcødé & <b>Tags</b> \"quotes\" 日本語 ‮ rtl"
r=l.post("engagements/",{"name":nm,"client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[]}); print("create special", r.status_code); E2=r.json()["id"]
a.put(f"engagements/{E2}/responses/D01-C/",{"score":3,"grade":"B","rationale":"Line1\n<script>x</script> & é 日本 "+"w"*3000})
a.post(f"engagements/{E2}/transition/",{"to":"submitted"}); rv.post(f"engagements/{E2}/transition/",{"to":"technical_review"}); r=rv.post(f"engagements/{E2}/transition/",{"to":"approved"}); print("approve",r.status_code)
for t in ("owner","funder","full","risk","vcam"):
    t0=time.time(); r=l.post(f"engagements/{E2}/reports/",{"type":t}); dt=time.time()-t0
    rec(f"R-{t}","reports",f"generate {t} w/ special chars ({dt:.1f}s)",ok(r,201,200),ex(r))
    if r.status_code in(200,201):
        rid=r.json()["id"]
        for fmt in ("pdf","docx"):
            d=l.get(f"engagements/{E2}/reports/{rid}/download/{fmt}/"); rec(f"R-{t}-{fmt}","reports",f"download {fmt} valid file",ok(d,200) and len(d.content)>1000 and (d.content[:4]==b"%PDF" if fmt=="pdf" else d.content[:2]==b"PK"),f"{d.status_code} {len(d.content)}B")
r=l.post(f"engagements/{E2}/reports/",{"type":"nope"}); rec("R-bad","reports","bad type 400",ok(r,400),ex(r))
r=l.post(f"engagements/{E2}/reports/",{}); rec("R-none","reports","no type 400",ok(r,400),ex(r))
r=cv.post(f"engagements/{E2}/reports/",{"type":"owner"}); rec("R-rbac","rbac","client cannot generate",ok(r,403,404),ex(r))
r=l.get(f"engagements/{E2}/reports/999999/download/pdf/"); rec("R-404","reports","unknown report 404",ok(r,404),ex(r))
r=l.get(f"engagements/{E2}/reports/1/download/exe/"); rec("R-fmt","reports","bad format 404/400",ok(r,400,404),ex(r))
save("api5")
