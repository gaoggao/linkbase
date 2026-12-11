#!/usr/bin/env python3
"""修复 app.js 所有语法错误"""
with open('/app/static/app.js', 'r') as f:
    lines = f.readlines()

# 修复第 615 行（索引 614）
# 原：escapeHtml(acc.display_name}', '
# 新：escapeHtml(acc.display_name)}', '
for i, line in enumerate(lines):
    if "escapeHtml(acc.display_name}', '" in line and "changeAccountState" in line:
        lines[i] = line.replace("escapeHtml(acc.display_name}', '", "escapeHtml(acc.display_name)}', '")
        print(f"Fixed line {i+1}")

with open('/app/static/app.js', 'w') as f:
    f.writelines(lines)

print('ALL FIXED')