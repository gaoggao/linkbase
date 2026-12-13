#!/usr/bin/env python3
"""强制清理所有测试账号（CheckAgent 等）"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = op.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})

st, r = api("GET", "/api/accounts")
print("当前账号:")
for a in r.get("accounts", []):
    print(" ", a["display_name"], a["account_id"], a["role"])

print("\n开始清理测试账号:")
for a in r.get("accounts", []):
    name = a["display_name"]
    if name in ("CheckAgent", "hermes") or name.startswith("CheckAgent") or name.startswith("KickTest"):
        st2, r2 = api("POST", f"/api/accounts/{a['account_id']}/kick")
        print(f"  删 {name}: {st2} {r2.get('note','')}")

st, r = api("GET", "/api/accounts")
print("\n清理后:")
for a in r.get("accounts", []):
    print(" ", a["display_name"], a["account_id"])
