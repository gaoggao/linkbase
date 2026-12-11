#!/usr/bin/env python3
"""修复 app.js 语法错误"""
with open('/app/static/app.js', 'r') as f:
    content = f.read()

# 修复缺引号的 console.log
content = content.replace(
    'console.log( checkSetup started);',
    'console.log("checkSetup started");'
)

with open('/app/static/app.js', 'w') as f:
    f.write(content)

print('FIXED')