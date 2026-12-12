#!/usr/bin/env python3
"""测试踢下线：登录 Aiolia → kick TestMuse → 验证。"""
import urllib.request, urllib.error, http.cookiejar, json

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

# 登录
st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
print("登录:", st)

# 列账号，找 TestMuse
st, r = api("GET", "/api/accounts")
testmuse = [a for a in r["accounts"] if a["display_name"] == "TestMuse"]
if not testmuse:
    print("没有 TestMuse 账号")
else:
    tid = testmuse[0]["account_id"]
    print("TestMuse account_id:", tid)
    # 踢下线
    st, r = api("POST", f"/api/accounts/{tid}/kick")
    print("踢下线结果:", st, r)
    # 验证：列账号
    st, r = api("GET", "/api/accounts")
    names = [(a["display_name"], a["role"]) for a in r["accounts"]]
    print("当前账号列表:", names)
