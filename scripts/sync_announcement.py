#!/usr/bin/env python3
"""从代码里的 MAIN_GROUP_RULES 取最新公告，写进数据库"""
import sys, json, urllib.request, http.cookiejar
sys.path.insert(0, '/app')
from app.services import MAIN_GROUP_RULES

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    r = opener.open(req)
    return json.loads(r.read().decode())

api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
api("PATCH", "/api/groups/grp-main/rules", {"rules_text": MAIN_GROUP_RULES})
r = api("GET", "/api/groups/grp-main/announcement")
print("公告长度:", len(r["rules_text"]))
print("前 120 字:", r["rules_text"][:120])
