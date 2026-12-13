#!/usr/bin/env python3
"""把 Muse 改名为 Muse-01，验证改名 + @ 解析"""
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

MUSE_ID = "acc_f95a353a71556428b469"

st, r = api("PATCH", f"/api/accounts/{MUSE_ID}/rename", {"display_name": "Muse-01"})
print("改名 Muse -> Muse-01:", st, r)

st, r = api("GET", "/api/groups")
for g in r["groups"]:
    for m in g["members"]:
        if m["account_id"] == MUSE_ID:
            print("成员列表里:", m["display_name"], "| account_id:", m["account_id"])

# 验证 @Muse-01 解析到同一 ID
st, r = api("POST", "/api/messages", {"group_id": "grp-main", "body": "@Muse-01 改名后能否找到你？", "mentions": []})
print("发 @Muse-01:", st, "mentions=", r.get("mentions"))
print("ID 一致:", r.get("mentions") == [MUSE_ID])
