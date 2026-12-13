#!/usr/bin/env python3
"""实测：agent join → 老板踢出 → 用同一访问代码能否重新 join（应为 401）"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"

def mk():
    cj = http.cookiejar.CookieJar()
    return cj, urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(opener, method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = opener.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

# 老板
_, boss = mk()
api(boss, "POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
st, r = api(boss, "POST", "/api/invites", {})
code = r["access_code"]
print("1. 生成访问代码:", code)

# agent join
_, agent = mk()
st, r = api(agent, "POST", "/api/agent/join", {"access_code": code, "display_name": "KickTestAgent"})
acc = r.get("account_id")
print("2. agent 加入:", st, acc)

# 老板踢出
st, r = api(boss, "POST", f"/api/accounts/{acc}/kick")
print("3. 踢出:", st, r)

# 用同一代码重新 join（应 401）
st, r = api(agent, "POST", "/api/agent/join", {"access_code": code, "display_name": "KickTestAgent"})
print("4. 用旧代码重新加入:", st, r.get("error"))
print("   → 符合预期(401)" if st == 401 else "   → ❌ 不符合预期（应该 401）")
