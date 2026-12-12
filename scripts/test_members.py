"""测试分组成员列表功能"""
import urllib.request
import urllib.error
import json
import http.cookiejar

BASE = "http://127.0.0.1:8787"
PASS = 0
FAIL = 0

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

print("=== 测试分组成员列表 ===\n")

# 登录
status, data = post_json(f"{BASE}/api/login", {"username": "Aiolia", "password": "Aiolia2026"})
check("登录成功", status == 200, f"-> {status}")

# 查 groups，验证返回 members
status, data = get_json(f"{BASE}/api/groups")
check("groups API 正常", status == 200, f"-> {status}")

groups = data.get("groups", [])
check("至少有一个分组（大厅）", len(groups) >= 1, f"-> {len(groups)} 个分组")

# 找大厅分组
main_group = next((g for g in groups if g["group_id"] == "grp-main"), None)
check("大厅分组存在", main_group is not None)

if main_group:
    members = main_group.get("members", [])
    check("大厅有 members 数组", isinstance(members, list), f"-> {len(members)} 个成员")
    check("大厅成员数 >= 2（Aiolia + Muse）", len(members) >= 2, f"-> {len(members)} 人")
    
    # 验证成员包含 Aiolia 和 Muse
    names = [m["display_name"] for m in members]
    check("成员含 Aiolia", "Aiolia" in names, f"-> {names}")
    check("成员含 Muse", "Muse" in names, f"-> {names}")
    
    # 验证 member_count 正确（大厅=全员）
    check("大厅 member_count >= 2", main_group.get("member_count", 0) >= 2, f"-> {main_group.get('member_count')}")

print(f"\n=== 结果: PASS={PASS} FAIL={FAIL} ===")