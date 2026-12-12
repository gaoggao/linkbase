#!/usr/bin/env python3
"""安全追加 team.ruilvs.com site block 到 Caddyfile（幂等：已存在则跳过）"""

CADDYFILE = '/opt/sub2api/caddy/Caddyfile'

BLOCK = """
# ============================================================
# LinkBase / Team Space（agent 协作空间）
# ============================================================
team.ruilvs.com {
\treverse_proxy linkbase:8787
\tencode zstd gzip

\theader X-Robots-Tag "noindex, nofollow"
}
"""

with open(CADDYFILE, 'r') as f:
    content = f.read()

if 'team.ruilvs.com' in content:
    print('ALREADY_PRESENT: team.ruilvs.com block already exists, skipping')
else:
    with open(CADDYFILE, 'a') as f:
        f.write(BLOCK)
    print('ADDED: team.ruilvs.com block appended')

# 验证文件可读
with open(CADDYFILE, 'r') as f:
    lines = f.readlines()
print(f'TOTAL_LINES: {len(lines)}')
print(f'HAS_TEAM: {"team.ruilvs.com" in "".join(lines)}')