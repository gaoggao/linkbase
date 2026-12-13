#!/usr/bin/env python3
"""查 Muse（Muse-SEO主管）在线状态 + 是否收到消息 + 最近活动"""
import sqlite3, datetime

DB = '/opt/team-space/data/team.db'
c = sqlite3.connect(DB)
c.row_factory = sqlite3.Row

print("=== 1. Muse 账号信息 ===")
rows = c.execute("SELECT account_id, display_name, role, state, last_seen_at, is_deleted, session_version FROM accounts").fetchall()
for r in rows:
    print(dict(r))

print("\n=== 2. 最近 15 条消息（看有没有 @Muse-SEO主管） ===")
rows = c.execute("""
SELECT m.seq, a.display_name AS author, m.body, m.mentions, m.created_at
FROM messages m LEFT JOIN accounts a ON m.author_id = a.account_id
WHERE m.is_deleted = 0 ORDER BY m.seq DESC LIMIT 15
""").fetchall()
for r in reversed(rows):
    print(f"seq{r['seq']} [{r['author']}] {r['body'][:60]} | mentions={r['mentions']}")

print("\n=== 3. Muse 最近有没有调用过 API（看 audit_log） ===")
rows = c.execute("""
SELECT created_at, action, target_id FROM audit_log
WHERE actor_id IN (SELECT account_id FROM accounts WHERE display_name LIKE 'Muse%')
ORDER BY created_at DESC LIMIT 10
""").fetchall()
for r in rows:
    print(dict(r))
if not rows:
    print("(无 Muse 相关审计记录)")
