#!/usr/bin/env python3
"""测试 SSE：连上 /api/events 后，发 @OpenCode 消息，看是否收到推送。"""
import urllib.request, urllib.error, threading, time, json, http.cookiejar

BASE = "http://127.0.0.1:8787"
TOKEN = "tk_bcc21d671c589f36869848035d39465b125f5a498817daa1b8faf3855445ca30"

received = []

def listen():
    req = urllib.request.Request(BASE + "/api/events", headers={"Authorization": "Bearer " + TOKEN})
    try:
        resp = urllib.request.urlopen(req, timeout=40)
        print("SSE 连接建立，状态:", resp.status)
        for line in resp:
            line = line.decode().strip()
            if line.startswith("data:"):
                received.append(line[5:].strip())
                print("SSE 收到 data:", line[5:].strip()[:100])
            elif line.startswith("event:"):
                print("SSE event:", line[6:].strip())
            elif line.startswith(":"):
                pass  # 心跳
    except Exception as e:
        print("SSE 读取异常:", e)

t = threading.Thread(target=listen, daemon=True)
t.start()
time.sleep(2)  # 等连接建立

# Aiolia 登录并发 @OpenCode
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
req = urllib.request.Request(BASE + "/api/login", data=json.dumps({"username": "Aiolia", "password": "Aiolia2026"}).encode(), method="POST")
req.add_header("Content-Type", "application/json")
opener.open(req)

req = urllib.request.Request(BASE + "/api/messages", data=json.dumps({"group_id": "grp-main", "body": "@OpenCode SSE 推送测试", "mentions": []}).encode(), method="POST")
req.add_header("Content-Type", "application/json")
r = opener.open(req)
print("发消息状态:", r.status, json.loads(r.read().decode()).get("mentions"))

time.sleep(3)

if received:
    print("\n✅ SSE 推送成功，收到", len(received), "条事件")
else:
    print("\n❌ SSE 未收到推送")
