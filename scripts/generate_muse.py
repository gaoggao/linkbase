#!/usr/bin/env python3
"""只生成 Muse 的访问代码（不动 WorkBuddy），地址应是 https://team.ruilvs.com"""
import urllib.request, urllib.error, http.cookiejar, json, sys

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

st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
if st not in (200, 201):
    print("登录失败", st, r); sys.exit(1)

st, r = api("POST", "/api/invites", {})
print("access_code:", r.get("access_code"))
print("---PROMPT_START---")
print(r.get("prompt", ""))
print("---PROMPT_END---")
