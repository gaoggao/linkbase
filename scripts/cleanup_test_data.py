#!/usr/bin/env python3
"""清理测试账号和测试消息（软删），保留真实对话"""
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

# 1. 删掉测试账号
st, r = api("GET", "/api/accounts")
for a in r.get("accounts", []):
    if a["display_name"] in ("CheckAgent", "KickTestAgent", "hermes"):
        st2, r2 = api("POST", f"/api/accounts/{a['account_id']}/kick")
        print("清理账号", a["display_name"], st2)

# 2. 软删"限流测试"消息
st, r = api("GET", "/api/messages?group_id=grp-main&since_seq=0&limit=200")
deleted = 0
for m in r.get("messages", []):
    if m.get("body", "").startswith("限流测试"):
        st2, _ = api("DELETE", f"/api/messages/{m['msg_id']}")
        if st2 == 200: deleted += 1
print("软删限流测试消息:", deleted)
