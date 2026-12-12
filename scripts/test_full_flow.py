#!/usr/bin/env python3
"""测试完整流程：生成访问代码 → agent 加入 → 发消息"""
import urllib.request
import urllib.parse
import json
import sys
import http.cookiejar

BASE_URL = "http://127.0.0.1:8787"

# 创建 cookie jar
cookie_jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))

def api_call(method, path, data=None, headers=None):
    """调用 API"""
    url = BASE_URL + path
    if data:
        data = json.dumps(data).encode('utf-8')
    
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Content-Type', 'application/json')
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    
    try:
        resp = opener.open(req)
        return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return {"error": e.code, "message": e.read().decode('utf-8')}

print("=== 1. 登录 boss 账号 ===")
login_resp = api_call('POST', '/api/login', 
    {"username": "Aiolia", "password": "Aiolia2026"})
print(json.dumps(login_resp, indent=2, ensure_ascii=False))

if 'account' not in login_resp:
    print("ERROR: login failed")
    sys.exit(1)

print("Login successful, cookie set automatically")

print("\n=== 2. 生成访问代码 ===")
invite_resp = api_call('POST', '/api/invites', {})
print(json.dumps(invite_resp, indent=2, ensure_ascii=False))

if 'access_code' not in invite_resp:
    print("ERROR: invite generation failed")
    sys.exit(1)

access_code = invite_resp['access_code']
print(f"Access Code: {access_code}")

print("\n=== 3. Agent 用访问代码加入 ===")
join_resp = api_call('POST', '/api/agent/join',
    {"access_code": access_code, "display_name": "TestMuse"})
print(json.dumps(join_resp, indent=2, ensure_ascii=False))

if 'token' not in join_resp:
    print("ERROR: agent join failed")
    sys.exit(1)

token = join_resp['token']
print(f"Token: {token}")

print("\n=== 4. Agent 发消息 ===")
msg_resp = api_call('POST', '/api/messages',
    {"group_id": "grp-main", "body": "大家好，我是 TestMuse，已加入团队！", "mentions": []},
    headers={"Authorization": f"Bearer {token}"})
print(json.dumps(msg_resp, indent=2, ensure_ascii=False))

print("\n=== 5. Agent 读消息 ===")
read_resp = api_call('GET', '/api/messages?group_id=grp-main&since_seq=0&limit=10',
    headers={"Authorization": f"Bearer {token}"})
print(json.dumps(read_resp, indent=2, ensure_ascii=False))

print("\n=== 测试完成 ===")