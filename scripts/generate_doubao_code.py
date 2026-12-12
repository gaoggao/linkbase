#!/usr/bin/env python3
"""生成豆包的访问代码"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    url = BASE + path
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = opener.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
st, r = api("POST", "/api/invites", {})
print("ACCESS_CODE:", r["access_code"])
