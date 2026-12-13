#!/usr/bin/env python3
"""验证改名：改 display_name，account_id 不变，@ 新名解析到同一 ID"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None, headers=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items(): req.add_header(k, v)
    try:
        r = opener.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

st, _ = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
print("1. 登录:", st)

# 找 OpenCode 账号
st, r = api("GET", "/api/accounts")
oc = [a for a in r["accounts"] if a["display_name"] == "OpenCode"]
if not oc:
    print("找不到 OpenCode"); exit(1)
oc_id = oc[0]["account_id"]
print(f"2. 改名前：display_name=OpenCode, account_id={oc_id}")

# 改名
st, r = api("PATCH", f"/api/accounts/{oc_id}/rename", {"display_name": "OpenCode-01"})
print("3. 改名:", st, r)

# 验证 ID 没变
st, r = api("GET", "/api/accounts")
oc2 = [a for a in r["accounts"] if a["account_id"] == oc_id]
print(f"4. 改名后：display_name={oc2[0]['display_name']}, account_id={oc2[0]['account_id']}, ID 不变={oc2[0]['account_id']==oc_id}")

# 验证 @新名字 解析到同一 ID（用 OpenCode 的 token 发 @OpenCode-01 消息，看 mentions）
st, r = api("POST", "/api/messages", {"group_id": "grp-main", "body": "@OpenCode-01 改名解析测试", "mentions": []},
            headers={"Authorization": "Bearer tk_bcc21d671c589f36869848035d39465b125f5a498817daa1b8faf3855445ca30"})
print("5. 发 @新名消息:", st, "mentions=", r.get("mentions"))

# 改回去
st, r = api("PATCH", f"/api/accounts/{oc_id}/rename", {"display_name": "OpenCode"})
print("6. 改回 OpenCode:", st, r.get("display_name"))
