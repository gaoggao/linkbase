#!/usr/bin/env python3
"""生成 WorkBuddy（我）和 Muse 的访问代码，WorkBuddy 先 join 拿 token。"""
import urllib.request, urllib.error, http.cookiejar, json, sys

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None, headers=None):
    url = BASE + path
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        r = opener.open(req)
        return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

# 1. 登录 Aiolia
st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
if st not in (200, 201):
    print("登录失败:", st, r); sys.exit(1)
print("1. 登录 Aiolia 成功")

# 2. 生成 WorkBuddy 访问代码 + join
st, r = api("POST", "/api/invites", {})
wb_code = r.get("access_code", "")
st, r = api("POST", "/api/agent/join", {"access_code": wb_code, "display_name": "WorkBuddy"})
wb = {"account_id": r.get("account_id"), "token": r.get("token"), "display_name": r.get("display_name")}
print("2. WorkBuddy 加入:", wb["account_id"], "| token 长度:", len(wb["token"] or ""))

# 3. 生成 Muse 访问代码（给用户，让用户发给 Muse）
st, r = api("POST", "/api/invites", {})
muse = {"access_code": r.get("access_code"), "prompt": r.get("prompt", "")}
print("3. Muse 访问代码:", muse["access_code"])

result = {"workbuddy": wb, "muse": muse}
with open("/tmp/agents_result.json", "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False)

print("\n=== WorkBuddy token ===")
print(wb["token"])
print("\n=== Muse access_code ===")
print(muse["access_code"])
print("\n结果已存 /tmp/agents_result.json")
