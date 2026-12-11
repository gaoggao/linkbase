#!/usr/bin/env python3
"""修复 app.js 第 615 行"""
with open('/app/static/app.js', 'r') as f:
    content = f.read()

# 精确替换
old = """'${acc.state}')')">改状态</button>"""
new = """'${acc.state}')">改状态</button>"""

if old in content:
    content = content.replace(old, new)
    print("FIXED: removed extra quote")
else:
    print("Pattern not found, trying alternative...")
    # 尝试其他模式
    old2 = """'${acc.state}')\")>"""
    new2 = """'${acc.state}')\">"""
    if old2 in content:
        content = content.replace(old2, new2)
        print("FIXED: alternative pattern")
    else:
        print("Still not found")

with open('/app/static/app.js', 'w') as f:
    f.write(content)