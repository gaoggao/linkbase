#!/usr/bin/env python3
"""踢出 Muse 和 TestMuse（软删除，从列表消失）"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    url = BASE + path
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = opener.open(req)
        return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

# 登录
st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
print("登录:", st)

# 列账号，找 Muse 和 TestMuse
st, r = api("GET", "/api/accounts")
targets = [a for a in r["accounts"] if a["display_name"] in ("Muse", "TestMuse")]
for t in targets:
    st, r2 = api("POST", f"/api/accounts/{t['account_id']}/kick")
    print(f"踢 {t['display_name']} ({t['account_id']}):", st, r2.get("kicked"))

# 验证：列账号（应该只剩 Aiolia 和 OpenCode）
st, r = api("GET", "/api/accounts")
names = [(a["display_name"], a["role"]) for a in r["accounts"]]
print("当前账号:", names)
