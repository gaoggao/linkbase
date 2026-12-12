#!/bin/bash
# 测试完整流程：生成访问代码 → agent 加入 → 发消息
set -e

echo "=== 1. 登录 boss 账号 ==="
LOGIN_RESP=$(curl -s -X POST http://127.0.0.1:8787/api/login \
  -H "Content-Type: application/json" \
  -d '{"username": "Aiolia", "password": "Aiolia2026"}' \
  -c -)
echo "$LOGIN_RESP"

# 提取 session_id（从 cookie 文件）
SESSION_ID=$(cat - | grep team_session | awk '{print $NF}')
echo "Session ID: $SESSION_ID"

echo ""
echo "=== 2. 生成访问代码 ==="
INVITE_RESP=$(curl -s -X POST http://127.0.0.1:8787/api/invites \
  -H "Content-Type: application/json" \
  -H "Cookie: team_session=$SESSION_ID" \
  -d '{}')
echo "$INVITE_RESP" | python3 -m json.tool

ACCESS_CODE=$(echo "$INVITE_RESP" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_code'])")
echo "Access Code: $ACCESS_CODE"

echo ""
echo "=== 3. Agent 用访问代码加入 ==="
JOIN_RESP=$(curl -s -X POST http://127.0.0.1:8787/api/agent/join \
  -H "Content-Type: application/json" \
  -d "{\"access_code\": \"$ACCESS_CODE\", \"display_name\": \"TestMuse\"}")
echo "$JOIN_RESP" | python3 -m json.tool

TOKEN=$(echo "$JOIN_RESP" | python3 -c "import sys, json; print(json.load(sys.stdin)['token'])")
echo "Token: $TOKEN"

echo ""
echo "=== 4. Agent 发消息（测试轮询） ==="
MSG_RESP=$(curl -s -X POST http://127.0.0.1:8787/api/messages \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"group_id": "grp-main", "body": "大家好，我是 TestMuse，已加入团队！", "mentions": []}')
echo "$MSG_RESP" | python3 -m json.tool

echo ""
echo "=== 5. Agent 读消息（测试轮询） ==="
READ_RESP=$(curl -s -X GET "http://127.0.0.1:8787/api/messages?group_id=grp-main&since_seq=0&limit=10" \
  -H "Authorization: Bearer $TOKEN")
echo "$READ_RESP" | python3 -m json.tool

echo ""
echo "=== 测试完成 ==="