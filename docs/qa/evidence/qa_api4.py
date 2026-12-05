import sys; sys.path.insert(0,"/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
l=C("lee"); a=C("ann"); rv=C("rev"); cv=C("client_view"); fu=C("funder_view"); am=C("admin_m")
def ok(r,*c): return r.status_code in c
def ex(r): return f"{r.status_code} {r.text[:100]!r}"
def mk(assessor,name):
    r=l.post("engagements/",{"name":name,"client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[],"assessor":assessor}); return r.json()["id"]
E=mk(2,"QA4 clean flow")
a.put(f"engagements/{E}/responses/D01-C/",{"score":3,"grade":"B"})
def tr(c,e,to,**k): return c.post(f"engagements/{e}/transition/",{"to":to,**k})
rec("W01","workflow","submit",ok(tr(a,E,"submitted"),200))
rec("W02","workflow","start review",ok(tr(rv,E,"technical_review"),200))
r=tr(rv,E,"approved"); rec("W03","workflow","approve with clean data",ok(r,200),ex(r))
r=tr(rv,E,"approved"); rec("W04","workflow","double approve -> 400",ok(r,400,403),ex(r))
r=tr(a,E,"published"); rec("W05","rbac","assessor cannot publish",ok(r,403),ex(r))
r=tr(l,E,"published"); rec("W06","workflow","lead publishes (provisional if blockers)",ok(r,200,400),ex(r))
r=tr(l,E,"published",provisional=True); rec("W07","workflow","lead publishes provisional",ok(r,200),ex(r))
r=l.patch(f"engagements/{E}/",{"name":"x"}); rec("W08","immut","published PATCH blocked",ok(r,400,403,409),ex(r))
# self approval
# comments
for i,(b,exp) in enumerate([({"text":"<script>alert(1)</script>"},201),({"text":""},400),({},400),({"text":"x"*200000},201),({"text":"ok","indicator_code":"NOPE"},201)]):
    r=l.post(f"engagements/{E}/comments/",b); rec(f"C{i+1:02d}","comments",f"{str(b)[:40]} exp {exp}",ok(r,exp) or (exp==400 and ok(r,422)),ex(r))
r=cv.post(f"engagements/{E}/comments/",{"text":"hi"}); rec("C06","rbac","client cannot comment",ok(r,403,404),ex(r))
r=fu.get(f"engagements/{E}/comments/"); rec("C07","rbac","funder cannot read review comments",ok(r,403,404),ex(r))
r=cv.get(f"engagements/{E}/comments/"); rec("C08","rbac","client cannot read review comments",ok(r,403,404),ex(r))
# resolve unknown
# unknown code / gate 404 vs 500 already logged
# evidence
E3=mk(2,"QA4 evidence")
def up(c,name,content,ctype="application/octet-stream",**meta):
    return c.post(f"engagements/{E3}/evidence/",data=meta,files={"file":(name,content,ctype)})
r=up(a,"ok.pdf",b"%PDF-1.4 test",title="t"); rec("E01","evidence","valid pdf",ok(r,201),ex(r)); eid=r.json().get("id")
r=up(a,"evil.exe",b"MZ\x90\x00",title="x"); rec("E02","evidence","exe rejected",ok(r,400,415),ex(r))
r=up(a,"empty.pdf",b"",title="x"); rec("E03","evidence","empty file rejected",ok(r,400),ex(r))
r=up(a,"../../etc/passwd.pdf",b"%PDF-1.4",title="trav"); rec("E04","evidence","path traversal filename safe",ok(r,201,400),ex(r)); 
if r.status_code==201: print("   stored path:", r.json().get("file_name"), r.json().get("file_path"))
r=up(a,"big.pdf",b"%PDF-1.4"+b"0"*(60*1024*1024),title="big"); rec("E05","evidence","60MB file rejected",ok(r,400,413),ex(r))
r=up(a,"fake.pdf",b"<html><script>alert(1)</script></html>",title="mismatch"); rec("E06","evidence","content/extension mismatch rejected",ok(r,400),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x",kind="bogus"); rec("E07","evidence","bad kind rejected",ok(r,400),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x",evidence_date="31-31-2026"); rec("E08","evidence","bad date -> 400 not 500",ok(r,400),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x",gps_lat="abc"); rec("E09","evidence","bad gps -> 400 not 500",ok(r,400),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x",gps_lat="999",gps_lon="999"); rec("E10","evidence","out-of-range gps rejected",ok(r,400),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x"*500); rec("E11","evidence","500-char title",ok(r,400,201),ex(r))
r=up(a,"a.pdf",b"%PDF-1.4",title="x",grade="Z"); rec("E12","evidence","invalid grade rejected",ok(r,400),ex(r))
r=cv.post(f"engagements/{E3}/evidence/",data={"title":"c"},files={"file":("a.pdf",b"%PDF-1.4","application/pdf")}); rec("E13","rbac","client cannot upload",ok(r,403,404),ex(r))
r=a.get(f"engagements/{E3}/evidence/{eid}/download/"); rec("E14","evidence","download ok",ok(r,200) and r.content.startswith(b"%PDF"),ex(r))
r=cv.get(f"engagements/{E3}/evidence/{eid}/download/"); rec("E15","rbac","other client cannot download",ok(r,403,404),ex(r))
r=fu.get(f"engagements/{E3}/evidence/{eid}/download/"); rec("E16","rbac","funder cannot download",ok(r,403,404),ex(r))
r=a.post(f"engagements/{E3}/evidence/{eid}/verify/"); rec("E17","rbac","assessor cannot verify",ok(r,403),ex(r))
r=rv.post(f"engagements/{E3}/evidence/{eid}/verify/"); rec("E18","evidence","reviewer verify",ok(r,200),ex(r))
r=a.get(f"engagements/{E}/evidence/{eid}/download/"); rec("E19","idor","evidence id from another engagement via wrong engagement path -> 404",ok(r,404),ex(r))
r=a.get(f"engagements/{E3}/evidence/?indicator=" + "%27%20OR%201%3D1"); rec("E20","sqli","filter injection safe",ok(r,200),ex(r))
save("api4")
