#!/usr/bin/env python3
"""重启后验证：用之前保存的 session_id 调 /api/me"""
import urllib.request, urllib.error, json

BASE = "http://127.0.0.1:8787"
sid = open("/tmp/sess.txt").read().strip()

req = urllib.request.Request(BASE + "/api/me")
req.add_header("Cookie", "team_session=" + sid)
try:
    r = urllib.request.urlopen(req)
    d = json.loads(r.read().decode())
    print("重启后 /api/me:", r.status, "->", d.get("account", {}).get("display_name"))
except urllib.error.HTTPError as e:
    print("重启后 /api/me 失败:", e.code, e.read().decode())
