import sqlite3
c = sqlite3.connect('/app/data/team.db')
print('=== accounts ===')
for r in c.execute('SELECT account_id, display_name, role, state, key_hash IS NOT NULL as has_key, password_hash IS NOT NULL as has_pwd FROM accounts').fetchall():
    print(r)
print()
print('=== invites ===')
for r in c.execute('SELECT invite_id, invite_code, display_name, used_at FROM invites').fetchall():
    print(r)
print()
print('=== sessions ===')
for r in c.execute('SELECT session_id, account_id, expires_at FROM sessions').fetchall():
    print(r)