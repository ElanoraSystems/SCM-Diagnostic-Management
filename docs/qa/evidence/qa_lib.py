import json, re, time, requests
BASE = "http://localhost:8100/api/"
PW = {"lee": "demo-pass-12345", "ann": "demo-pass-12345", "rev": "demo-pass-12345", "admin_m": "demo-pass-12345"}
RESULTS = []

class C:
    def __init__(self, user=None):
        self.s = requests.Session(); self.user = user
        self.t = 0
        if user:
            r = self.login(user)
            assert r.status_code == 200, (user, r.status_code, r.text[:200])
    def csrf(self):
        r = self.s.get(BASE + "auth/csrf/"); return r.json()["csrfToken"]
    def login(self, user, pw=None):
        tok = self.csrf()
        for cand in ([pw] if pw else [PW.get(user, "demo-pass-2026"), "demo-pass-12345", "demo-pass-2026"]):
            r = self.s.post(BASE + "auth/login/", json={"username": user, "password": cand}, headers={"X-CSRFToken": tok})
            if r.status_code == 200:
                return r
        return r
    def req(self, method, path, **kw):
        tok = self.s.cookies.get("csrftoken") or self.csrf()
        h = {"X-CSRFToken": tok}; h.update(kw.pop("headers", {}))
        t = time.time(); r = self.s.request(method, BASE + path, headers=h, **kw); self.t = time.time() - t
        return r
    def get(self, p, **k): return self.req("GET", p, **k)
    def post(self, p, body=None, **k): return self.req("POST", p, json=body if body is not None else {}, **k)
    def put(self, p, body=None, **k): return self.req("PUT", p, json=body, **k)
    def patch(self, p, body=None, **k): return self.req("PATCH", p, json=body, **k)
    def delete(self, p, **k): return self.req("DELETE", p, **k)

def rec(id_, area, title, ok, detail="", sev=""):
    RESULTS.append({"id": id_, "area": area, "title": title, "ok": bool(ok), "detail": detail, "sev": sev})
    print(("PASS " if ok else "FAIL ") + f"[{id_}] {area}: {title}" + ("" if ok else f"  -> {detail}"))

def save(name):
    json.dump(RESULTS, open(f"/tmp/claude-0/s/060677012201/scratchpad/qa2/{name}.json", "w"), indent=1, default=str)
