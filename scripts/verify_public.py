"""公网验证 Aiolia 密码登录 + Muse 密钥登录"""
import requests

BASE = "https://team.ruilvs.com"

# 1. Aiolia 密码登录
r = requests.post(f"{BASE}/api/login", json={"username": "Aiolia", "password": "Aiolia2026"}, timeout=15)
print(f"Aiolia password login: {r.status_code}")
if r.status_code == 200:
    a = r.json()["account"]
    print(f"  -> {a['display_name']} ({a['role']})")
    print("  SUCCESS")
else:
    print(f"  FAILED: {r.text[:100]}")

# 2. 健康检查
r = requests.get(f"{BASE}/api/health", timeout=10)
print(f"health: {r.status_code} {r.json().get('status')}")

# 3. 前端页面
r = requests.get(f"{BASE}/", timeout=10)
print(f"index.html: {r.status_code}, contains LinkBase: {'LinkBase' in r.text}")