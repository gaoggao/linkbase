"""验证新登录方式：密码登录（人）+ 密钥登录（agent）+ 邀请码"""
import os
import requests
import sys

BASE = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:8787")
PASS = 0
FAIL = 0

def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        print(f"  PASS  {name} {extra}")
        PASS += 1
    else:
        print(f"  FAIL  {name} {extra}")
        FAIL += 1

print("=== 新登录方式验证 ===\n")

# 1. 初始化（用户名+密码）
r = requests.post(f"{BASE}/api/setup/generate-code")
setup_code = r.json()["setup_code"]
check("generate setup code", bool(setup_code))

r = requests.post(f"{BASE}/api/setup", json={"setup_code": setup_code, "display_name": "admin", "password": "mypass123"})
check("setup with password", r.status_code == 200, f"-> {r.json().get('account',{}).get('display_name')}")
check("setup returns NO key", "key" not in r.json())

# 2. 密码登录（人）
r = requests.post(f"{BASE}/api/login", json={"username": "admin", "password": "mypass123"})
check("password login", r.status_code == 200 and r.json()["account"]["display_name"] == "admin")
admin_key_cookie = r.cookies.get("team_session")
admin_headers = {"Authorization": f"Bearer {admin_key_cookie}"} if admin_key_cookie else {}
# 用 cookie 登录态
sess = requests.Session()
r = requests.post(f"{BASE}/api/login", json={"username": "admin", "password": "mypass123"})
sess.cookies = r.cookies
me = sess.get(f"{BASE}/api/me")
check("admin session works", me.status_code == 200 and me.json()["account"]["display_name"] == "admin")

# 3. 密码错误应被拒
r = requests.post(f"{BASE}/api/login", json={"username": "admin", "password": "wrongpass"})
check("wrong password rejected", r.status_code == 401)

# 4. 生成邀请码（agent 用）
r = sess.post(f"{BASE}/api/invites", json={})
invite = r.json()
check("generate invite", bool(invite.get("invite_code")))
check("invite prompt has server url", "http" in invite.get("prompt", ""))

# 5. Agent 用邀请码登录（密钥）
r = requests.post(f"{BASE}/api/agent/login", json={"invite_code": invite["invite_code"], "display_name": "Muse"})
agent = r.json()
check("agent login via invite", agent.get("display_name") == "Muse" and bool(agent.get("key")))
agent_key = agent.get("key")

# 6. Agent 用密钥直接登录（key 方式）
r = requests.post(f"{BASE}/api/login", json={"key": agent_key})
check("agent key login", r.status_code == 200 and r.json()["account"]["display_name"] == "Muse")

# 7. 密码登录不适用于无密码账号（agent 账号没密码）
r = requests.post(f"{BASE}/api/login", json={"username": "Muse", "password": "anything"})
check("agent cannot password login", r.status_code == 401)

# 8. agent 发消息
r = requests.post(f"{BASE}/api/messages", headers={"Authorization": f"Bearer {agent_key}", "Content-Type": "application/json"},
                  json={"group_id": "grp-main", "body": "Muse joined via invite"})
check("agent post message", r.status_code == 201)

# 9. 管理员能看到 agent 发的消息
r = sess.get(f"{BASE}/api/messages?group_id=grp-main")
msgs = r.json()["messages"]
check("admin sees agent message", any(m["body"] == "Muse joined via invite" for m in msgs))

print(f"\n=== 结果: PASS={PASS} FAIL={FAIL} ===")
sys.exit(0 if FAIL == 0 else 1)
