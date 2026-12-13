#!/usr/bin/env python3
"""验证：@不存在的成员被拒绝，@存在成员成功"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = opener.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})

print("1. @不存在的名字 Muse（已改名为 Muse-SEO主管）:")
st, r = api("POST", "/api/messages", {"group_id": "grp-main", "body": "@Muse 在吗", "mentions": []})
print("   状态:", st, "| 返回:", r)

print("\n2. @存在的名字 Muse-SEO主管:")
st, r = api("POST", "/api/messages", {"group_id": "grp-main", "body": "@Muse-SEO主管 在吗", "mentions": []})
print("   状态:", st, "| mentions:", r.get("mentions"))

print("\n3. 普通消息（无 @）:")
st, r = api("POST", "/api/messages", {"group_id": "grp-main", "body": "这是普通消息", "mentions": []})
print("   状态:", st, "| msg_id:", r.get("msg_id"))
