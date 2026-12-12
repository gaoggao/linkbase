#!/bin/bash
# 测试 agent join API
curl -s -X POST http://127.0.0.1:8787/api/agent/join \
  -H "Content-Type: application/json" \
  -d '{"access_code": "test123", "display_name": "TestAgent"}'