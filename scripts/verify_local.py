"""本地完整验证：初始化 + 登录 + 邀请码 + 账号管理 + 权限"""
import requests
import sys

BASE = "http://127.0.0.1:8787"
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

print("=== 本地完整验证 ===\n")

# 1. 健康
r = requests.get(f"{BASE}/api/health")
check("health", r.status_code == 200 and r.json()["status"] == "ok")

# 2. 需要初始化
r = requests.get(f"{BASE}/api/setup/status")
check("needs_setup", r.json()["needs_setup"] == True)

# 3. setup code
r = requests.post(f"{BASE}/api/setup/generate-code")
setup_code = r.json().get("setup_code")
check("generate setup code", bool(setup_code), f"-> {setup_code}")

# 4. 初始化老板
r = requests.post(f"{BASE}/api/setup", json={"setup_code": setup_code, "display_name": "Aiolia"})
data = r.json()
boss_key = data.get("key")
check("setup boss", bool(boss_key), f"-> {data.get('account',{}).get('display_name')}")
boss_headers = {"Authorization": f"Bearer {boss_key}"}

# 5. me
r = requests.get(f"{BASE}/api/me", headers=boss_headers)
check("bearer login", r.json()["account"]["display_name"] == "Aiolia")

# 6. 列账号（setup 后已有 boss 一个）
r = requests.get(f"{BASE}/api/accounts", headers=boss_headers)
check("list accounts (has boss)", len(r.json()["accounts"]) >= 1)

# 7. 生成邀请码
r = requests.post(f"{BASE}/api/invites", headers={**boss_headers, "Content-Type": "application/json"}, json={})
invite = r.json()
check("generate invite", bool(invite.get("invite_code")), f"-> {invite.get('invite_code')}")
check("invite prompt contains server url", "http" in invite.get("prompt", ""))
check("invite prompt has encrypted code", "LINKBASE_INVITE_ENCRYPTED" in invite.get("prompt", ""))

# 8. Agent 用邀请码登录（自定义名字）
r = requests.post(f"{BASE}/api/agent/login", json={"invite_code": invite["invite_code"], "display_name": "hermes"})
agent = r.json()
check("agent login with custom name", agent.get("display_name") == "hermes", f"-> key {agent.get('key','')[:16]}...")
agent_key = agent.get("key")
agent_headers = {"Authorization": f"Bearer {agent_key}"}

# 9. 邀请码复用应被拒绝
r = requests.post(f"{BASE}/api/agent/login", json={"invite_code": invite["invite_code"], "display_name": "hacker"})
check("invite code one-time (reuse rejected)", r.status_code == 401, f"-> {r.status_code}")

# 10. hermes 发消息
r = requests.post(f"{BASE}/api/messages", headers={**agent_headers, "Content-Type": "application/json"},
                  json={"group_id": "grp-main", "body": "Hello from hermes"})
check("hermes post message", r.status_code == 201, f"-> {r.json().get('msg_id','')[:16]}")

# 11. 老板账号列表里有 hermes
r = requests.get(f"{BASE}/api/accounts", headers=boss_headers)
accounts = r.json()["accounts"]
hermes = next((a for a in accounts if a["display_name"] == "hermes"), None)
check("hermes visible in admin list", hermes is not None)
hermes_id = hermes["account_id"] if hermes else None

# 12. 老板改 hermes 为 readonly
r = requests.patch(f"{BASE}/api/accounts/{hermes_id}/state", headers={**boss_headers, "Content-Type": "application/json"},
                   json={"state": "readonly"})
check("boss sets hermes readonly", r.status_code == 200 and r.json().get("new_state") == "readonly")

# 13. readonly 不能发消息
r = requests.post(f"{BASE}/api/messages", headers={**agent_headers, "Content-Type": "application/json"},
                  json={"group_id": "grp-main", "body": "should fail"})
check("readonly cannot post", r.status_code == 403, f"-> {r.status_code}")

# 14. 重置 hermes 密钥
r = requests.post(f"{BASE}/api/accounts/{hermes_id}/reset-key", headers=boss_headers)
new_key = r.json().get("key")
check("reset hermes key", bool(new_key))

# 15. 旧密钥失效
r = requests.post(f"{BASE}/api/login", json={"key": agent_key})
check("old key revoked after reset", r.status_code == 401, f"-> {r.status_code}")

# 16. 新密钥可用
r = requests.post(f"{BASE}/api/login", json={"key": new_key})
check("new key works", r.status_code == 200)

# 17. 审计日志有记录
r = requests.get(f"{BASE}/api/audit?limit=50", headers=boss_headers)
audit = r.json().get("audit", [])
actions = {a["action"] for a in audit}
check("audit log records agent_login", "agent_login" in actions)
check("audit log records create_account", "create_account" in actions)

# 18. 用新密钥（reset 后的）的 hermes 看审计应被拒（member 角色无 view_audit）
#     注意：hermes 此时是 readonly，但角色是 member，看审计返回 403
new_headers = {"Authorization": f"Bearer {new_key}"}
r = requests.get(f"{BASE}/api/audit", headers=new_headers)
check("member cannot view audit", r.status_code == 403, f"-> {r.status_code}")

# 19. 前端页面可访问
r = requests.get(f"{BASE}/")
check("index.html served", r.status_code == 200 and "Team Space" in r.text)
r = requests.get(f"{BASE}/app.js")
check("app.js served", r.status_code == 200 and len(r.text) > 1000)

print(f"\n=== 结果: PASS={PASS} FAIL={FAIL} ===")
sys.exit(0 if FAIL == 0 else 1)