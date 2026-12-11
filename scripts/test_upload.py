"""
Python 端到端测试（绕过 PowerShell 兼容问题）
"""
import requests
import os
import tempfile

BASE = "http://127.0.0.1:8787"

def test_upload():
    # 1. 初始化
    r = requests.post(f"{BASE}/api/setup/generate-code")
    setup_code = r.json()["setup_code"]
    print(f"setup_code: {setup_code}")
    
    r = requests.post(f"{BASE}/api/setup", json={"setup_code": setup_code, "display_name": "Aiolia"})
    boss_key = r.json()["key"]
    print(f"boss_key: {boss_key[:20]}...")
    
    # 2. 上传文件
    test_file = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt')
    test_file.write("test content for upload")
    test_file.close()
    
    with open(test_file.name, 'rb') as f:
        file_content = f.read()
    
    r = requests.post(
        f"{BASE}/api/files",
        headers={"Authorization": f"Bearer {boss_key}"},
        files={"file": ("test.txt", file_content, "text/plain")}
    )
    
    os.unlink(test_file.name)
    
    print(f"upload status: {r.status_code}")
    print(f"upload response: {r.json()}")
    
    if r.status_code == 201:
        data = r.json()
        print(f"file_id: {data['file_id']}")
        print(f"size: {data['size_bytes']} bytes")
        
        # 3. 下载文件
        r = requests.get(f"{BASE}/api/files/{data['file_id']}/download",
                        headers={"Authorization": f"Bearer {boss_key}"})
        print(f"download status: {r.status_code}")
        print(f"download size: {len(r.content)} bytes")
        
        return True
    else:
        return False

if __name__ == "__main__":
    if test_upload():
        print("\n=== UPLOAD TEST PASSED ===")
    else:
        print("\n=== UPLOAD TEST FAILED ===")