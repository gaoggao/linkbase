import sqlite3
c = sqlite3.connect('/app/data/team.db')

print('=== 账号列表 ===')
for r in c.execute('SELECT account_id, display_name, role, state, group_id FROM accounts').fetchall():
    print(' ', r)

print('\n=== 大厅消息数（按作者）===')
for r in c.execute("""
    SELECT m.author_id, a.display_name, COUNT(*) as cnt 
    FROM messages m 
    LEFT JOIN accounts a ON m.author_id = a.account_id 
    WHERE m.group_id = 'grp-main' 
    GROUP BY m.author_id
""").fetchall():
    print(' ', r)

print('\n=== 所有消息（最近10条）===')
for r in c.execute("""
    SELECT m.msg_id, m.author_id, m.kind, substr(m.body, 1, 50), m.created_at 
    FROM messages m 
    ORDER BY m.seq DESC LIMIT 10
""").fetchall():
    print(' ', r)

print('\n=== 分组列表 ===')
for r in c.execute('SELECT group_id, name FROM groups').fetchall():
    print(' ', r)