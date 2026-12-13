#!/usr/bin/env python3
"""生成 Muse 新版引导语（三层保险版），存到指定文件"""
import urllib.request, urllib.error, http.cookiejar, json, sys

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
data = api("POST", "/api/invites", {})
out = "/tmp/muse_prompt_clean.txt"
with open(out, "w", encoding="utf-8") as f:
    f.write(data["prompt"])
print("access_code:", data["access_code"])
print("saved:", out)
