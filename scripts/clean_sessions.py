import sqlite3
c = sqlite3.connect('/app/data/team.db')
# 清理所有旧会话（Muse 洪水 + 历史残留），只保留结构
cur = c.execute('DELETE FROM sessions')
c.commit()
print(f'cleared {cur.rowcount} sessions')
# 验证
for r in c.execute('SELECT COUNT(*) FROM sessions').fetchall():
    print(f'remaining sessions: {r[0]}')