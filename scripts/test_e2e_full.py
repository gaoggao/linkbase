"""
Team Space 完整端到端测试（Python 版，绕过 PowerShell 兼容问题）
"""
import requests
import os
import tempfile
import sys

BASE = "https://team.ruilvs.com"
PASS = 0
FAIL = 0

def test(name, func):
    global PASS, FAIL
    print(f"==> {name}")
    try:
        func()
        print("    PASS")
        PASS += 1
        return True
    except Exception as e:
        print(f"    FAIL: {e}")
        FAIL += 1
        return False

# 全局变量
boss_key = None
boss_id = None
muse_key = None
muse_id = None
msg1_id = None
file_id = None

def t_health():
    r = requests.get(f"{BASE}/api/health")
    assert r.json()["status"] == "ok"

def t_setup_status():
    r = requests.get(f"{BASE}/api/setup/status")
    assert r.json()["needs_setup"] == True

def t_generate_code():
    global setup_code
    r = requests.post(f"{BASE}/api/setup/generate-code")
    setup_code = r.json()["setup_code"]
    assert setup_code

def t_setup_boss():
    global boss_key, boss_id
    r = requests.post(f"{BASE}/api/setup", json={"setup_code": setup_code, "display_name": "Aiolia"})
    data = r.json()
    boss_key = data["key"]
    boss_id = data["account"]["account_id"]
    assert boss_key

def t_bearer_login():
    r = requests.get(f"{BASE}/api/me", headers={"Authorization": f"Bearer {boss_key}"})
    assert r.json()["account"]["display_name"] == "Aiolia"

def t_post_message():
    global msg1_id
    r = requests.post(f"{BASE}/api/messages",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"group_id": "grp-main", "body": "Hello team"})
    msg1_id = r.json()["msg_id"]
    assert msg1_id

def t_create_muse():
    global muse_key, muse_id
    r = requests.post(f"{BASE}/api/accounts",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"display_name": "Muse", "role": "member"})
    data = r.json()
    muse_key = data["key"]
    muse_id = data["account_id"]
    assert muse_key

def t_muse_post():
    r = requests.post(f"{BASE}/api/messages",
        headers={"Authorization": f"Bearer {muse_key}", "Content-Type": "application/json"},
        json={"group_id": "grp-main", "body": "Hi Aiolia"})
    assert r.json()["msg_id"]

def t_muse_at_all_rejected():
    r = requests.post(f"{BASE}/api/messages",
        headers={"Authorization": f"Bearer {muse_key}", "Content-Type": "application/json"},
        json={"group_id": "grp-main", "body": "@all hi", "mentions": ["@all"]})
    assert r.status_code == 403

def t_status_change():
    r = requests.patch(f"{BASE}/api/messages/{msg1_id}/status",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"status": "in_progress"})
    assert r.json()["new_status"] == "in_progress"

def t_done_without_note_rejected():
    r = requests.patch(f"{BASE}/api/messages/{msg1_id}/status",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"status": "done", "delivery_note": ""})
    assert r.status_code == 400

def t_done_with_note():
    r = requests.patch(f"{BASE}/api/messages/{msg1_id}/status",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"status": "done", "delivery_note": "Completed"})
    assert r.json()["new_status"] == "done"

def t_upload_file():
    global file_id
    test_file = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt')
    test_file.write("test content")
    test_file.close()
    
    with open(test_file.name, 'rb') as f:
        content = f.read()
    
    r = requests.post(f"{BASE}/api/files",
        headers={"Authorization": f"Bearer {boss_key}"},
        files={"file": ("test.txt", content, "text/plain")})
    
    os.unlink(test_file.name)
    
    assert r.status_code == 201
    data = r.json()
    file_id = data["file_id"]
    assert file_id
    print(f"    file_id: {file_id}, size: {data['size_bytes']}")

def t_list_files():
    r = requests.get(f"{BASE}/api/files", headers={"Authorization": f"Bearer {boss_key}"})
    assert len(r.json()["files"]) >= 1

def t_download_file():
    r = requests.get(f"{BASE}/api/files/{file_id}/download",
        headers={"Authorization": f"Bearer {boss_key}"})
    assert r.status_code == 200
    assert len(r.content) == 12  # "test content"

def t_freeze_muse():
    r = requests.patch(f"{BASE}/api/accounts/{muse_id}/state",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"state": "frozen"})
    assert r.json()["new_state"] == "frozen"

def t_muse_login_after_freeze_rejected():
    r = requests.post(f"{BASE}/api/login", json={"key": muse_key})
    assert r.status_code == 401

def t_unfreeze_muse():
    r = requests.patch(f"{BASE}/api/accounts/{muse_id}/state",
        headers={"Authorization": f"Bearer {boss_key}", "Content-Type": "application/json"},
        json={"state": "active"})
    assert r.json()["new_state"] == "active"

def t_muse_login_after_unfreeze():
    r = requests.post(f"{BASE}/api/login", json={"key": muse_key})
    assert r.json()["account"]["display_name"] == "Muse"

def t_unread():
    r = requests.get(f"{BASE}/api/unread", headers={"Authorization": f"Bearer {boss_key}"})
    data = r.json()
    assert "total_unread" in data
    print(f"    total_unread: {data['total_unread']}")

def t_audit():
    r = requests.get(f"{BASE}/api/audit?limit=5", headers={"Authorization": f"Bearer {boss_key}"})
    assert len(r.json()["audit"]) >= 1

def t_muse_audit_rejected():
    r = requests.get(f"{BASE}/api/audit", headers={"Authorization": f"Bearer {muse_key}"})
    assert r.status_code == 403

def t_stats():
    r = requests.get(f"{BASE}/api/stats", headers={"Authorization": f"Bearer {boss_key}"})
    data = r.json()
    assert "pending_count" in data
    print(f"    pending: {data['pending_count']}")

def t_export():
    r = requests.get(f"{BASE}/api/export", headers={"Authorization": f"Bearer {boss_key}"})
    assert r.status_code == 200
    print(f"    exported {len(r.content)} bytes")

# 运行测试
test("health", t_health)
test("setup status", t_setup_status)
test("generate code", t_generate_code)
test("setup boss", t_setup_boss)
test("bearer login", t_bearer_login)
test("post message", t_post_message)
test("create Muse", t_create_muse)
test("Muse post", t_muse_post)
test("Muse @all rejected", t_muse_at_all_rejected)
test("status change", t_status_change)
test("done without note rejected", t_done_without_note_rejected)
test("done with note", t_done_with_note)
test("upload file", t_upload_file)
test("list files", t_list_files)
test("download file", t_download_file)
test("freeze Muse", t_freeze_muse)
test("Muse login after freeze rejected", t_muse_login_after_freeze_rejected)
test("unfreeze Muse", t_unfreeze_muse)
test("Muse login after unfreeze", t_muse_login_after_unfreeze)
test("unread", t_unread)
test("audit", t_audit)
test("Muse audit rejected", t_muse_audit_rejected)
test("stats", t_stats)
test("export", t_export)

print("\n==============================")
print(f"PASS: {PASS}  FAIL: {FAIL}")
print("==============================")
sys.exit(0 if FAIL == 0 else 1)