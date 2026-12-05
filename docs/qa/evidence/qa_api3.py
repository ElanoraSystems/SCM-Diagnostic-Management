import sys,io,time; sys.path.insert(0,"/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
l=C("lee"); a=C("ann"); rv=C("rev"); cv=C("client_view"); fu=C("funder_view")
def ok(r,*c): return r.status_code in c
def ex(r): return f"{r.status_code} {r.headers.get('content-type','')[:20]} {r.text[:90]!r}"
r=l.post("engagements/",{"name":"QA3 workflow","client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[],"assessor":2})
E=r.json()["id"]; print("eng",E,r.json()["status"])
rs=l.get(f"engagements/{E}/responses/").json(); code=rs[0]["code"] if "code" in rs[0] else rs[0]["indicator"]["code"]; print("code",code,list(rs[0].keys()))
P=f"engagements/{E}/responses/{code}/"
# scoring validation
for i,(b,exp) in enumerate([({"score":6,"grade":"A"},400),({"score":-1,"grade":"A"},400),({"score":"abc","grade":"A"},400),({"score":2.5,"grade":"A"},400),({"score":3},400),({"score":3,"grade":"Z"},400),({"score":None,"grade":"A"},200),({"score":True,"grade":"A"},400),({"not_applicable":True},400),({"score":3,"grade":"B","rationale":"x"*100000},200),({"score":3,"grade":"B","revision":999},409),({"score":1e30,"grade":"A"},400),({"score":3,"grade":"B","red_flag":"maybe"},400),({"score":3,"grade":"B","target":99},400),({"score":3,"grade":"B","target":"abc"},400)]):
    r=l.put(P,b); rec(f"S{i+1:02d}","scoring",f"PUT {str(b)[:50]} expect {exp}",ok(r,exp) or (exp==400 and r.status_code in(400,422)),ex(r))
r=a.put(P,{"score":3,"grade":"B"}); rec("S20","scoring","assessor scores ok",ok(r,200),ex(r))
r=cv.put(P,{"score":3,"grade":"B"}); rec("S21","rbac","client cannot score",ok(r,403,404),ex(r))
r=rv.put(P,{"score":3,"grade":"B"}); rec("S22","rbac","reviewer cannot score",ok(r,403),ex(r))
r=l.put(f"engagements/{E}/responses/ZZZ99/",{"score":3,"grade":"B"}); rec("S23","scoring","unknown indicator code -> 404 not 500",ok(r,404),ex(r))
r=l.put(f"engagements/999999/responses/{code}/",{"score":3,"grade":"B"}); rec("S24","scoring","unknown engagement 404",ok(r,404),ex(r))
r=l.post(f"engagements/{E}/responses/{code}/approve-na/"); rec("S25","na","approve-na when not N/A (should reject)",ok(r,400,403,409),ex(r))
# gates
g=l.get(f"engagements/{E}/gates/").json(); gc=g[0].get("code") or g[0]["gate"]["code"]
for i,(b,exp) in enumerate([({"status":"conditional"},400),({"status":"bogus"},400),({"status":"pass"},200),({"due_date":"not-a-date"},400),({"status":"conditional","condition_text":"c","due_date":"2026-13-45"},400),({"evidence":["a"]},400),({"evidence":[999999]},200)]):
    r=l.put(f"engagements/{E}/gates/{gc}/",b); rec(f"G{i+1:02d}","gates",f"PUT {b} exp {exp}",ok(r,exp) or (exp==400 and r.status_code==422),ex(r))
r=l.put(f"engagements/{E}/gates/NOPE/",{"status":"pass"}); rec("G10","gates","unknown gate 404",ok(r,404),ex(r))
# transitions
def tr(c,to,**k): return c.post(f"engagements/{E}/transition/",{"to":to,**k})
r=l.post(f"engagements/{E}/transition/",{}); rec("T01","workflow","transition without 'to' -> 400 not 500",ok(r,400),ex(r))
r=tr(l,"bogus"); rec("T02","workflow","transition to unknown status -> 400",ok(r,400),ex(r))
r=tr(l,"published"); rec("T03","workflow","draft->published blocked",ok(r,400,403),ex(r))
r=tr(cv,"submitted"); rec("T04","rbac","client cannot submit",ok(r,403,404),ex(r))
r=tr(fu,"submitted"); rec("T05","rbac","funder cannot submit",ok(r,403,404),ex(r))
r=tr(a,"submitted"); rec("T06","workflow","assessor submits",ok(r,200),ex(r))
r=l.put(P,{"score":4,"grade":"B"}); rec("T07","workflow","cannot edit score after submit",ok(r,400,403,409),ex(r))
r=tr(a,"technical_review"); rec("T08","rbac","assessor cannot start review",ok(r,403),ex(r))
r=tr(rv,"technical_review"); rec("T09","workflow","reviewer starts review",ok(r,200),ex(r))
r=tr(rv,"approved"); rec("T10","workflow","reviewer approves (distinct from assessor)",ok(r,200),ex(r)+(" "+r.text[:150] if r.status_code!=200 else ""))
r=tr(rv,"approved"); rec("T11","workflow","double approve rejected",ok(r,400),ex(r))
r=l.put(P,{"score":4,"grade":"B"}); rec("T12","immut","approved engagement score edit blocked",ok(r,400,403,409),ex(r))
r=l.patch(f"engagements/{E}/",{"name":"tamper","tier":1}); rec("T13","immut","approved engagement PATCH of tier/name blocked",ok(r,400,403,409),ex(r)+" "+(r.text[:100]))
r=l.post(f"engagements/{E}/tracking/",{"enabled":"yes"}); rec("T14","validation","tracking enabled 'yes' -> 400?",ok(r,200,400),ex(r))
# self-approval: lead as assessor
r=l.post("engagements/",{"name":"QA3 selfapp","client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[],"assessor":1}); E2=r.json()["id"]
l.post(f"engagements/{E2}/transition/",{"to":"submitted"}); l.post(f"engagements/{E2}/transition/",{"to":"technical_review"})
r=l.post(f"engagements/{E2}/transition/",{"to":"approved"}); rec("T15","sod","lead who is assessor cannot self approve",ok(r,403),ex(r))
# comments
r=l.post(f"engagements/{E}/comments/",{"body":"<script>alert(1)</script>"}); rec("C01","comments","comment create",ok(r,201),ex(r))
r=l.post(f"engagements/{E}/comments/",{}); rec("C02","comments","empty comment -> 400",ok(r,400),ex(r))
r=l.post(f"engagements/{E}/comments/",{"body":"x"*200000}); rec("C03","comments","200KB comment",ok(r,201,400,413),ex(r))
r=cv.post(f"engagements/{E}/comments/",{"body":"hi"}); rec("C04","comments","client comment on engagement",ok(r,201,403,404),ex(r))
r=l.post(f"engagements/{E}/comments/999999/resolve/"); rec("C05","comments","resolve unknown -> 404",ok(r,404),ex(r))
for ep in ("events","audit"):
    r=cv.get(f"engagements/{E}/{ep}/"); rec(f"C1{ep[0]}","rbac",f"client reads {ep}",ok(r,403,404) ,ex(r))
    r=fu.get(f"engagements/{E}/{ep}/"); rec(f"C2{ep[0]}","rbac",f"funder reads {ep}",ok(r,403,404) ,ex(r))
save("api3")
