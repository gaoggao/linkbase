#!/usr/bin/env python3
"""测 SSE 推送实时性：连 SSE，后台发 @OpenCode，计时收到 mention 的延迟"""
import urllib.request, json, threading, time

BASE = "http://127.0.0.1:8787"
TOKEN = "tk_bcc21d671c589f36869848035d39465b125f5a498817daa1b8faf3855445ca30"

timing = {"connected": None, "mention": None, "post_done": None}
t0 = time.time()

def listen():
    req = urllib.request.Request(BASE + "/api/events", headers={"Authorization": "Bearer " + TOKEN})
    resp = urllib.request.urlopen(req, timeout=15)
    for line in resp:
        line = line.decode().strip()
        if "connected" in line and timing["connected"] is None:
            timing["connected"] = round((time.time()-t0)*1000)
        if line.startswith("data:"):
            # mention 事件
            if timing["connected"] is not None and timing["mention"] is None:
                timing["mention"] = round((time.time()-t0)*1000)
                break

t = threading.Thread(target=listen, daemon=True)
t.start()
time.sleep(1.0)  # 等连接建立

# 发消息
req = urllib.request.Request(
    BASE + "/api/messages",
    data=json.dumps({"group_id": "grp-main", "body": "@OpenCode SSE实时性测试", "mentions": []}).encode(),
    method="POST",
    headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
urllib.request.urlopen(req)
timing["post_done"] = round((time.time()-t0)*1000)

time.sleep(2)
print("连接建立(ms):", timing["connected"])
print("发消息完成(ms):", timing["post_done"])
print("收到mention(ms):", timing["mention"])
if timing["mention"] and timing["post_done"]:
    print("→ 发消息到收到推送:", timing["mention"] - timing["post_done"], "ms")
