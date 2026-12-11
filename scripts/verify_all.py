"""统一验证：每个测试启动独立临时服务器（独立库），完全隔离，跑完即关"""
import subprocess
import time
import os
import sys
import socket

def wait_for_server(port, timeout=15):
    """等待服务器启动"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=1)
            s.close()
            return True
        except OSError:
            time.sleep(0.3)
    return False

scripts = [
    "scripts/verify_local.py",
    "scripts/verify_login.py",
    "scripts/verify_agent_auto.py",
]

all_pass = True
for i, script in enumerate(scripts):
    port = 8790 + i  # 每个测试用不同端口
    print(f"\n{'='*50}")
    print(f"跑 {script}（独立服务器 :{port}，独立库）")
    print('='*50)

    # 独立库文件（唯一命名，避免冲突）
    db_file = f"data/verify_{i+1}_{os.getpid()}.db"
    for suffix in ["", "-wal", "-shm"]:
        p = db_file + suffix
        if os.path.exists(p):
            try:
                os.remove(p)
            except PermissionError:
                print(f"  警告：无法删除 {p}（可能被占用）")

    # 启动临时服务器（独立库 + 独立端口）
    env = os.environ.copy()
    env["TEAM_DB_PATH"] = db_file
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    if not wait_for_server(port):
        print(f"  >>> 服务器启动失败")
        all_pass = False
        server.terminate()
        continue

    # 跑测试（让测试脚本连这个端口）
    test_env = os.environ.copy()
    test_env["TEST_BASE_URL"] = f"http://127.0.0.1:{port}"
    r = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=60, env=test_env)
    output = r.stdout + r.stderr

    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()

    if "FAIL=0" in output:
        ok = True
    else:
        ok = False
    lines = output.strip().split("\n")
    for line in lines[-5:]:
        print(line)
    if not ok:
        all_pass = False
        print(f"  >>> {script} FAILED")

print(f"\n{'='*50}")
print("总体：" + ("ALL PASS" if all_pass else "SOME FAILED"))
print('='*50)
sys.exit(0 if all_pass else 1)