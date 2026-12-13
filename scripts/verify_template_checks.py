#!/usr/bin/env python3
"""逐项验证 Muse 模板的自查清单"""
import urllib.request, urllib.error, http.cookiejar, json, time

BASE = "http://127.0.0.1:8787"

def mk():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(op, method, path, data=None, headers=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items(): req.add_header(k, v)
    try:
        r = op.open(req); return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

print("=== 1. 公告接口无 token 是否 401 ===")
req = urllib.request.Request(BASE + "/api/groups/grp-main/announcement")
try:
    r = urllib.request.urlopen(req)
    print("  ❌ 无 token 仍可读:", r.status)
except urllib.error.HTTPError as e:
    print("  ✅ 无 token 被拒:", e.code)

print("\n=== 2. 移出后旧访问代码是否作废 ===")
boss = mk()
api(boss, "POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
st, r = api(boss, "POST", "/api/invites", {})
code = json.loads(r)["access_code"]
agent = mk()
st, r = api(agent, "POST", "/api/agent/join", {"access_code": code, "display_name": "CheckAgent"})
acc = json.loads(r).get("account_id")
print("  agent 加入:", st, acc)
st, r = api(boss, "POST", f"/api/accounts/{acc}/kick")
print("  踢出:", st, json.loads(r).get("revoked_access_codes"))
st, r = api(agent, "POST", "/api/agent/join", {"access_code": code, "display_name": "CheckAgent"})
print(f"  {'✅' if st==401 else '❌'} 旧代码重新加入 → {st}: {json.loads(r).get('error','')[:60]}")

print("\n=== 3. 限流：快速连发 30 条消息看是否被限 ===")
codes = []
for i in range(30):
    st, r = api(boss, "POST", "/api/messages", {"group_id": "grp-main", "body": f"限流测试{i}", "mentions": []})
    codes.append(st)
print(f"  30 连发状态分布: 201x{codes.count(201)}, 429x{codes.count(429)}, 其他: {set(codes)-{201,429}}")
