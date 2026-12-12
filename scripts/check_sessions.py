import sqlite3
c = sqlite3.connect('/app/data/team.db')
print('总会话数:', c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0])
print('按账号分布:')
for r in c.execute('SELECT account_id, COUNT(*) FROM sessions GROUP BY account_id').fetchall():
    print(' ', r[0], '->', r[1], '条')
print()
print('最近5条会话:')
for r in c.execute('SELECT session_id, account_id, created_at FROM sessions ORDER BY created_at DESC LIMIT 5').fetchall():
    print(' ', r)