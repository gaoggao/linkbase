"""测试两个修复（服务器本地，用 urllib 标准库，绕过 requests 依赖）"""
import urllib.request
import urllib.error
import json
import http.cookiejar

BASE = "http://127.0.0.1:8787"
PASS = 0
FAIL = 0

# 用 cookiejar 管理 cookie（模拟浏览器 session）
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        print(f"  PASS  {name} {extra}")
        PASS += 1
    else:
        print(f"  FAIL  {name} {extra}")
        FAIL += 1

def post_json(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        resp = opener.open(req, timeout=10)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def get_json(url):
    req = urllib.request.Request(url, method="GET")
    try:
        resp = opener.open(req, timeout=10)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

print("=== 测试两个修复（服务器本地 urllib）===\n")

# 测试1：密码登录 Aiolia，拿 cookie
print("【测试1】密码登录 Aiolia，拿 cookie")
status, data = post_json(f"{BASE}/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
check("密码登录成功", status == 200 and data.get("account", {}).get("display_name") == "Aiolia", f"-> {status}")

# 测试2：带 cookie 调 /api/me，应返回已登录（模拟刷新后不跳登录页）
print("\n【测试2】带 cookie 调 /api/me（模拟刷新后已登录）")
status, data = get_json(f"{BASE}/api/me")
check("已登录返回账号", status == 200 and data.get("account", {}).get("display_name") == "Aiolia", f"-> {status}")

# 测试3：cookie 调消息 API 正常
print("\n【测试3】cookie 调消息 API")
status, data = get_json(f"{BASE}/api/messages?group_id=grp-main&limit=5")
check("消息 API 正常", status == 200, f"-> {status}")

# 测试4：未登录（无 cookie）调 /api/me，应返回 401
print("\n【测试4】未登录调 /api/me，应 401（新 opener 无 cookie）")
cj2 = http.cookiejar.CookieJar()
opener2 = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj2))
req = urllib.request.Request(f"{BASE}/api/me", method="GET")
try:
    resp = opener2.open(req, timeout=10)
    status = resp.status
except urllib.error.HTTPError as e:
    status = e.code
check("未登录返回 401", status == 401, f"-> {status}")

# 测试5：多次调 API 后会话仍有效（cookie 会话不丢）
print("\n【测试5】多次调 API 后会话仍有效")
for i in range(3):
    get_json(f"{BASE}/api/messages?group_id=grp-main&limit=5")
status, data = get_json(f"{BASE}/api/me")
check("多次调 API 后会话仍有效", status == 200, f"-> {status}")

print(f"\n=== 结果: PASS={PASS} FAIL={FAIL} ===")