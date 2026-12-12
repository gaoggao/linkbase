#!/usr/bin/env python3
"""给 team.ruilvs.com 加 SSE 反代配置（/api/events 不压缩、立即 flush），带备份。"""
import shutil, sys

path = '/opt/sub2api/caddy/Caddyfile'
shutil.copy(path, path + '.bak.sse')

with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

start = content.find('team.ruilvs.com {')
if start == -1:
    print("ERROR: 未找到 team.ruilvs.com 块")
    sys.exit(1)

brace = content.find('{', start)
end = content.find('\n}', brace)
if end == -1:
    print("ERROR: 未找到块结束")
    sys.exit(1)
end_block = end + 2

new_block = '''team.ruilvs.com {
	# SSE 长连接：不压缩、立即 flush（否则消息被缓冲，推送变卡住）
	handle /api/events {
		reverse_proxy linkbase:8787 {
			flush_interval -1
		}
	}

	# 其他请求：正常反代 + 压缩
	handle {
		reverse_proxy linkbase:8787
		encode zstd gzip
	}

	header X-Robots-Tag "noindex, nofollow"
}'''

content = content[:start] + new_block + content[end_block:]
with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print("Caddyfile 已更新，备份在", path + '.bak.sse')
