#!/usr/bin/env python3
import sqlite3
DB = '/opt/team-space/data/team.db'
c = sqlite3.connect(DB)
# 把 WorkBuddy 改名为 OpenCode（token 不变，key_hash 不依赖 display_name）
c.execute("UPDATE accounts SET display_name = 'OpenCode' WHERE account_id = 'acc_c4cf1e2b6426d0fb343e'")
c.commit()
rows = c.execute("SELECT account_id, display_name, role, state FROM accounts ORDER BY created_at").fetchall()
for r in rows:
    print(r)
