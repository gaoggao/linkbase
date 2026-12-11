"""验证 agent 全自动登录 + 系统提醒 + 密钥保管"""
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

print("=== agent 全自动 + 系统提醒验证 ===\n")

# 1. 初始化老板（密码）
r = requests.post(f"{BASE}/api/setup/generate-code")
code = r.json()["setup_code"]
r = requests.post(f"{BASE}/api/setup", json={"setup_code": code, "display_name": "admin", "password": "adminpass123"})
check("setup admin", r.status_code == 200)
sess = requests.Session()
r = sess.post(f"{BASE}/api/login", json={"username": "admin", "password": "adminpass123"})
check("admin password login", r.status_code == 200)

# 2. 生成邀请码，检查提示词含密钥保管规则
r = sess.post(f"{BASE}/api/invites", json={})
invite = r.json()
prompt = invite.get("prompt", "")
check("prompt has key-keeping rule", "密钥保管规则" in prompt)
check("prompt tells agent to save key to disk", "硬盘" in prompt or "落盘" in prompt or "保存" in prompt)
check("prompt tells agent to check key on login/logout", "每次登录" in prompt and "每次退出" in prompt)
check("prompt says key is long-term", "长期" in prompt)

# 3. Agent 用邀请码登录
r = requests.post(f"{BASE}/api/agent/login", json={"invite_code": invite["invite_code"], "display_name": "hermes"})
agent = r.json()
check("agent login", agent.get("display_name") == "hermes" and bool(agent.get("key")))
agent_key = agent.get("key")
agent_headers = {"Authorization": f"Bearer {agent_key}"}

# 4. 检查系统提醒消息已发到大厅（登录提醒）
r = sess.get(f"{BASE}/api/messages?group_id=grp-main&limit=10")
msgs = r.json()["messages"]
login_reminder = [m for m in msgs if m["kind"] == "system" and "已加入团队" in m["body"]]
check("login reminder posted to hall", len(login_reminder) >= 1)
if login_reminder:
    check("reminder mentions saving key", "密钥" in login_reminder[0]["body"] and "保存" in login_reminder[0]["body"])

# 5. Agent 用密钥重新登录（模拟掉线重连，全自动）
r = requests.post(f"{BASE}/api/login", json={"key": agent_key})
check("agent auto-relogin with key", r.status_code == 200 and r.json()["account"]["display_name"] == "hermes")

# 6. Agent 退出，检查退出提醒
r = requests.post(f"{BASE}/api/logout", headers=agent_headers)
check("agent logout", r.status_code == 200)
r = sess.get(f"{BASE}/api/messages?group_id=grp-main&limit=10")
msgs = r.json()["messages"]
logout_reminder = [m for m in msgs if m["kind"] == "system" and "已退出" in m["body"]]
check("logout reminder posted to hall", len(logout_reminder) >= 1)

# 7. 退出后 agent 仍能用密钥登录（密钥长期有效）
r = requests.post(f"{BASE}/api/login", json={"key": agent_key})
check("key still valid after logout (long-term)", r.status_code == 200)

# 8. 老板踢 agent（重置密钥）→ 旧密钥失效
r = sess.get(f"{BASE}/api/accounts")
hermes = next(a for a in r.json()["accounts"] if a["display_name"] == "hermes")
r = sess.post(f"{BASE}/api/accounts/{hermes['account_id']}/reset-key")
check("boss reset hermes key", bool(r.json().get("key")))
r = requests.post(f"{BASE}/api/login", json={"key": agent_key})
check("old key revoked after boss reset", r.status_code == 401)

print(f"\n=== 结果: PASS={PASS} FAIL={FAIL} ===")
sys.exit(0 if FAIL == 0 else 1)
