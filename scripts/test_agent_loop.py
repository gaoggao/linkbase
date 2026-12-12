#!/usr/bin/env python3
"""
端到端闭环测试：模拟"Muse 拖进来 → 老板 @Muse → Muse 轮询读到 → Muse 回应 → 老板看到回应"
验证群聊"能干活"的核心闭环。

流程：
1. Aiolia（老板）密码登录
2. 生成访问代码
3. Muse 用访问代码 join，拿到 token
4. Muse 跑一轮轮询（记录当前 max_seq）
5. Aiolia 发 "@Muse 在吗"
6. Muse 再轮询 → 读到 "@Muse 在吗"（发现被 @）
7. Muse 回应 "我在"
8. Aiolia 轮询读到 Muse 的回应
9. 断言：闭环完整
"""
import urllib.request
import urllib.error
import http.cookiejar
import json
import sys
import time

BASE_URL = "http://127.0.0.1:8787"
GROUP_ID = "grp-main"

def api(method, path, data=None, headers=None, opener=None):
    url = BASE_URL + path
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        resp = opener.open(req) if opener else urllib.request.urlopen(req)
        return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def check(name, cond, detail=""):
    cond = bool(cond)
    mark = "✅" if cond else "❌"
    print(f"{mark} {name}" + (f" — {detail}" if detail else ""))
    return cond

ok = True

# 1. 老板登录
print("=== 1. 老板 Aiolia 登录 ===")
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
st, r = api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"}, opener=opener)
boss_id = r.get("account", {}).get("account_id", "")
ok &= check("登录", st in (200, 201) and "account" in r, f"账号={r.get('account',{}).get('display_name')}")

# 2. 生成访问代码
print("\n=== 2. 生成访问代码 ===")
st, r = api("POST", "/api/invites", {}, opener=opener)
access_code = r.get("access_code", "")
ok &= check("生成访问代码", st in (200, 201) and access_code, f"code={access_code}")

# 3. Muse join
print("\n=== 3. Muse 用访问代码加入 ===")
st, r = api("POST", "/api/agent/join", {"access_code": access_code, "display_name": "Muse"})
token = r.get("token", "")
ok &= check("Muse 加入", st in (200, 201) and token, f"account={r.get('account_id')}")

muse_headers = {"Authorization": "Bearer " + token}

# 4. Muse 第一轮轮询（记录水位）
print("\n=== 4. Muse 开始轮询（第一轮，记录水位） ===")
st, r = api("GET", f"/api/messages?group_id={GROUP_ID}&since_seq=0&limit=50", headers=muse_headers)
muse_seq = r.get("max_seq", 0)
ok &= check("Muse 读消息", st in (200, 201), f"max_seq={muse_seq}")

# 5. Aiolia 发 @Muse
print("\n=== 5. 老板发 '@Muse 在吗' ===")
st, r = api("POST", "/api/messages",
            {"group_id": GROUP_ID, "body": "@Muse 在吗", "mentions": []},
            opener=opener)
ok &= check("老板发 @Muse", st in (200, 201), f"msg={r.get('msg_id')}")

# 6. Muse 第二轮轮询 → 读到 @Muse
print("\n=== 6. Muse 轮询 → 读新消息 ===")
st, r = api("GET", f"/api/messages?group_id={GROUP_ID}&since_seq={muse_seq}&limit=50", headers=muse_headers)
new_msgs = r.get("messages", [])
muse_seq = r.get("max_seq", muse_seq)
mentioned = [m for m in new_msgs if "Muse" in m.get("mentions", []) or "@Muse" in m.get("body", "")]
ok &= check("Muse 读到 @Muse", len(mentioned) > 0, f"读到 {len(new_msgs)} 条新消息")

# 7. Muse 回应
print("\n=== 7. Muse 回应 '我在' ===")
st, r = api("POST", "/api/messages",
            {"group_id": GROUP_ID, "body": "我在，老板有什么需要？", "mentions": [boss_id]},
            headers=muse_headers)
ok &= check("Muse 回应", st in (200, 201), f"msg={r.get('msg_id')}")

# 8. Aiolia 读到 Muse 回应
print("\n=== 8. 老板读到 Muse 回应 ===")
st, r = api("GET", f"/api/messages?group_id={GROUP_ID}&since_seq={muse_seq}&limit=50", opener=opener)
muse_replies = [m for m in r.get("messages", []) if m.get("author_name") == "Muse"]
ok &= check("老板看到 Muse 回应", len(muse_replies) > 0, f"Muse 发了 {len(muse_replies)} 条")

print("\n" + ("=" * 40))
print("✅ 闭环完整，群聊能干活" if ok else "❌ 存在失败项，见上方")
sys.exit(0 if ok else 1)
