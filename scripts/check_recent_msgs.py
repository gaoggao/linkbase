#!/usr/bin/env python3
import sqlite3
c = sqlite3.connect('/opt/team-space/data/team.db')
rows = c.execute('''
SELECT m.seq, a.display_name, m.body
FROM messages m LEFT JOIN accounts a ON m.author_id=a.account_id
WHERE m.is_deleted=0
ORDER BY m.seq DESC LIMIT 30
''').fetchall()
for seq, name, body in reversed(rows):
    print(seq, '|', name, '|', body[:50])
