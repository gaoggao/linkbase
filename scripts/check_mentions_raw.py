#!/usr/bin/env python3
import sqlite3
c = sqlite3.connect('/opt/team-space/data/team.db')
c.row_factory = sqlite3.Row
print("=== seq 54 之后的 messages.mentions 原始值 ===")
for r in c.execute('SELECT seq, body, mentions FROM messages WHERE seq >= 54 ORDER BY seq'):
    print(r['seq'], '|', r['body'][:32], '| mentions =', r['mentions'])
print()
print("=== 当前账号名（cache 来源）===")
for r in c.execute("SELECT account_id, display_name, is_deleted FROM accounts WHERE is_deleted=0"):
    print(r['account_id'], '|', r['display_name'])
