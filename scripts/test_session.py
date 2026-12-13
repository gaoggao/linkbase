#!/usr/bin/env python3
"""验证：登录 → 拿到 cookie → 用 cookie 调 /api/me → 重启容器后会话能否恢复"""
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

st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
print("登录:", st, r.get("account", {}).get("display_name"))

cookies = [c.name + "=" + c.value for c in cj]
print("cookie:", cookies)

st, r = api("GET", "/api/me")
print("/api/me:", st, r.get("account", {}).get("display_name"))

# 把 session cookie 写文件，供重启后测试
for c in cj:
    if c.name == "team_session":
        with open("/tmp/sess.txt", "w") as f:
            f.write(c.value)
        print("session saved")
