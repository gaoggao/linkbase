#!/usr/bin/env python3
"""安全追加 nplcn.cn site block 到 Caddyfile（幂等：已存在则跳过）
重建依据：之前看到的 nplcn.cn 配置模式（反代 zxf:8000 + 扫描器拦截 + gzip）
只加 nplcn.cn 块，不动其他任何配置"""

CADDYFILE = '/opt/sub2api/caddy/Caddyfile'

BLOCK = """
# ============================================================
# NPLCN 不良资产平台（2026-12-12 迁移自 47.82.68.246）
# 注：此块因 Caddyfile 被外部重置丢失，现重建恢复。仅反代 zxf:8000 + 扫描器拦截。
# ============================================================
nplcn.cn, www.nplcn.cn {
\t@scanners path /.env* /.git* /.aws* /.ssh* /wp-* /*.bak /*.sql /*.zip
\thandle @scanners {
\t\trespond "Not Found" 403
\t}
\thandle {
\t\treverse_proxy zxf:8000
\t\tencode zstd gzip
\t}
}
"""

with open(CADDYFILE, 'r') as f:
    content = f.read()

if 'nplcn.cn' in content:
    print('ALREADY_PRESENT: nplcn.cn block already exists, skipping')
else:
    with open(CADDYFILE, 'a') as f:
        f.write(BLOCK)
    print('ADDED: nplcn.cn block appended (rebuilt from known pattern)')

with open(CADDYFILE, 'r') as f:
    lines = f.readlines()
print(f'TOTAL_LINES: {len(lines)}')
print(f'HAS_NPLCN: {"nplcn.cn" in "".join(lines)}')
print(f'HAS_TEAM: {"team.ruilvs.com" in "".join(lines)}')