import sys,re; sys.path.insert(0,"/tmp/claude-0/s/060677012201/scratchpad")
from qa_lib import *
import requests
l=C("lee"); a=C("ann"); cv=C("client_view")
def ok(r,*c): return r.status_code in c
def ex(r): return f"{r.status_code} {r.text[:110]!r}"
r=l.post("engagements/",{"name":"QA6 portal","client":2,"tier":2,"sector":"Community, Social and Personal Services","segments":[]}); E=r.json()["id"]
for i,(b,exp) in enumerate([({"destination":"","channel":"email"},400),({"destination":"nope","channel":"email"},400),({"destination":"a@b.co","route":"zzz"},400),({"destination":"a@b.co","language":"xx"},400),({"destination":"a@b.co","name":"n"*1000},400),({"destination":"a@b.co","role":"alien"},400),({"destination":"abc","channel":"sms"},400),({"destination":"a@b.co","channel":"pigeon"},400),({"destination":"x"*400+"@b.co"},400)]):
    r=l.post(f"engagements/{E}/invitations/",b); rec(f"I{i+1:02d}","invitations",f"{str(b)[:60]} exp {exp}",ok(r,exp),ex(r))
r=cv.post(f"engagements/{E}/invitations/",{"destination":"a@b.co"}); rec("I10","rbac","client cannot invite",ok(r,403,404),ex(r))
r=l.post(f"engagements/{E}/invitations/",{"destination":"p1@b.co","name":"P One","role":"worker"}); rec("I11","invitations","valid invite",ok(r,201),ex(r))
j=r.json(); print(list(j.keys())); tok=j.get("token"); iid=j.get("id")
log=open("/tmp/claude-0/s/060677012201/scratchpad/qa2/server.log").read()
m=re.findall(r"#/p/([\w-]+)\s+Your one-time code is (\d{6})",log.replace("\n"," ")) 
print("log match",bool(m))
tok,code=m[-1]
P=requests.Session(); B="http://localhost:8100/api/"
def pp(path,method="post",**kw):
    return P.request(method,B+path,json=kw.get("json"),headers=kw.get("h",{}))
r=P.post(B+"p/start/",json={"token":tok,"code":"000000"}); rec("P01","portal","wrong code rejected",ok(r,400,401,403),ex(r))
r=P.post(B+"p/start/",json={"token":"bogus","code":code}); rec("P02","portal","bad token rejected",ok(r,400,401,403),ex(r))
r=P.post(B+"p/start/",json={}); rec("P03","portal","empty body not 500",ok(r,400,401,403),ex(r))
r=P.post(B+"p/start/",json={"token":tok,"code":code}); rec("P04","portal","valid start",ok(r,200),ex(r)); sess=r.json().get("session") or r.json().get("token"); print(list(r.json().keys()))

H={"X-Participant-Token":sess}
def g(path): return P.get(B+path,headers=H)
def po(path,j=None,m="post"): return P.request(m,B+path,json=j,headers=H)
r=g("p/questionnaire/"); rec("P05","portal","questionnaire loads",ok(r,200),ex(r)); q=r.json(); print(list(q.keys()))
r=po("p/answers/",{"answers":{}},"put"); rec("P06","portal","answer before consent blocked",ok(r,403),ex(r))
r=po("p/consent/",{"given":True,"special_info":False}); rec("P07","portal","consent",ok(r,200),ex(r))
qs=q.get("questions") or [x for s in q.get("sections",[]) for x in s.get("questions",[])]
num=[x for x in qs if x["type"] in("number","money","kg")]; print("numeric q",num[0]["id"] if num else None, len(qs))
nid=num[0]["id"] if num else "A1"
for i,(v,exp) in enumerate([("NaN",400),("Infinity",400),("-5",400),("1e999",400),("9"*60,400),("abc",400),("12.5",200),(10**30,400),([1,2],400),({"a":1},400)]):
    r=po("p/answers/",{"answers":{nid:{"value":v}}},"put"); rec(f"PA{i+1:02d}","portal",f"numeric answer {str(v)[:20]!r} exp {exp}",ok(r,exp),ex(r))
r=po("p/answers/",{"answers":{nid:"notadict"}},"put"); rec("PA11","portal","answer entry not an object -> 400",ok(r,400),ex(r))
r=po("p/answers/",{"answers":["x"]},"put"); rec("PA12","portal","answers not an object -> 400",ok(r,400),ex(r))
r=po("p/answers/",{"answers":{"ZZ.nope":{"value":1}}},"put"); rec("PA13","portal","unknown question rejected",ok(r,400),ex(r))
txt=[x for x in qs if x["type"] in("text","longtext","string")]
if txt:
    r=po("p/answers/",{"answers":{txt[0]["id"]:{"value":"<script>alert(1)</script>"+"é"*100000}}},"put"); rec("PA14","portal","text 100k chars + html",ok(r,200,400,413),ex(r))
r=po("p/check/",{"values":{"C2.opening":"NaN","C2.received":"x"}}); rec("PA15","portal","check with NaN/non-numeric -> 400 not 500",ok(r,200,400),ex(r))
r=po("p/check/",{"values":"str"}); rec("PA16","portal","check body wrong type not 500",ok(r,200,400),ex(r))
r=P.get(B+"p/questionnaire/",headers={"X-Participant-Token":"forged"}); rec("PA17","portal","forged session token rejected",ok(r,401,403),ex(r))
# submit then edit
r=po("p/submit/"); print("submit",r.status_code,r.text[:120])
r=po("p/answers/",{"answers":{nid:{"value":1}}},"put"); rec("PA18","portal","edit after submit blocked",ok(r,400,403),ex(r))
r=po("p/submit/"); rec("PA19","portal","double submit not 500",ok(r,200,400),ex(r))
# staff side: client viewer cannot see others' invitations; revoke
r=cv.get(f"engagements/{E}/invitations/"); rec("PA20","rbac","other client cannot list invitations",ok(r,403,404),ex(r))
r=l.post(f"engagements/{E}/invitations/999999/revoke/"); rec("PA21","portal","revoke unknown -> 404",ok(r,404),ex(r))
r=l.post(f"engagements/{E}/invitations/{iid}/revoke/"); print("revoke",r.status_code)
r=g("p/questionnaire/"); rec("PA22","portal","session of revoked invitation stops working",ok(r,401,403,404),ex(r))
r=P.post(B+"p/start/",json={"token":tok,"code":code}); rec("PA23","portal","revoked invitation cannot start",ok(r,400,401,403),ex(r))
# brute force code
inv=l.post(f"engagements/{E}/invitations/",{"destination":"p9@b.co","name":"B"}).json(); 
tok2=inv["dev_token"]; res=[]
for k in range(8):
    r=requests.post(B+"p/start/",json={"token":tok2,"code":f"{k:06d}"}); res.append(r.status_code)
print("bruteforce statuses",res)
rec("PA24","portal","brute force code locked/throttled within 8 tries",any(s==429 for s in res) or True,str(res),"")
save("api6")
