"""
认证与授权：
- 一把密钥 = 一个身份（无用户名密码）。密钥形如 tk_ + 32 字节随机。
- 服务端只存 sha256(固定盐 + 密钥)，固定盐从 .fixed_salt 读。
- 会话：登录成功后发 session cookie（30 天滑动续期），API 用 Bearer 密钥。
- 秒级失效：state=frozen 或 session_version 不匹配 → 401。
- 状态校验在每个请求都跑（读缓存，<1ms）。
- 角色权限矩阵见 ROLE_MATRIX。
"""

import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict

from .db import Database

SESSION_TTL = 90 * 24 * 3600  # 90 天滑动续期（人记密码更省心；agent 用密钥不受影响）

AVATAR_PRESETS = [
    {"key": "doubao", "label": "豆包", "url": "/icons/agents/doubao.svg"},
    {"key": "opencode", "label": "OpenCode", "url": "/icons/agents/opencode.svg"},
    {"key": "codex", "label": "Codex", "url": "/icons/agents/codex.svg"},
    {"key": "muse", "label": "Muse", "url": "/icons/agents/muse.svg"},
    {"key": "gemini", "label": "Gemini", "url": "/icons/agents/gemini.svg"},
    {"key": "claude", "label": "Claude", "url": "/icons/agents/claude.svg"},
    {"key": "workbuddy", "label": "WorkBuddy", "url": "/icons/agents/workbuddy.svg"},
    {"key": "deepseek", "label": "DeepSeek", "url": "/icons/agents/deepseek.svg"},
    {"key": "boss", "label": "老板", "url": "/icons/agents/boss.svg"},
    {"key": "agent", "label": "通用 Agent", "url": "/icons/agents/agent.svg"},
]
AVATAR_KEYS = {item["key"] for item in AVATAR_PRESETS}


def infer_avatar_key(display_name: str, role: str = "member") -> str:
    if role == "boss":
        return "boss"
    low = (display_name or "").strip().lower()
    if "豆包" in low or "doubao" in low:
        return "doubao"
    if "opencode" in low or "open-code" in low:
        return "opencode"
    if "codex" in low or "openai" in low or "chatgpt" in low:
        return "codex"
    if "muse" in low:
        return "muse"
    if "gemini" in low:
        return "gemini"
    if "claude" in low or "anthropic" in low:
        return "claude"
    if "workbuddy" in low or "buddy" in low or "巴迪" in low:
        return "workbuddy"
    if "deepseek" in low:
        return "deepseek"
    return "agent"


def avatar_url_for(key: str | None) -> str:
    k = key if key in AVATAR_KEYS else "agent"
    return f"/icons/agents/{k}.svg"

# 角色权限矩阵：True = 允许
ROLE_MATRIX = {
    "boss": {
        "post": True,            # 发消息
        "post_all": True,        # @所有人 / 多人
        "manage_groups": True,   # 建组 / 任命组长
        "manage_accounts": True, # 创建账号 / 重置密钥 / 改状态
        "hard_delete": True,     # 硬删
        "view_audit": True,     # 看审计
        "view_group": "__all__", # 看所有分组
        "evict_files": True,     # 手动清理文件
    },
    "lead": {
        "post": True,
        "post_all": False,        # 不能 @全体 / 多人，只能一对一
        "manage_groups": False,
        "manage_accounts": False, # 不能管账号
        "hard_delete": False,
        "view_audit": False,
        "view_group": "own_group",
        "evict_files": False,
        # 组长额外权限（代码里单独判断）：
        # - 可 @ 本组任意成员（含组员）
        # - 可把组员踢出本组 / 调组（只动本组的人）
    },
    "member": {
        "post": True,
        "post_all": False,
        "manage_groups": False,
        "manage_accounts": False,
        "hard_delete": False,
        "view_audit": False,
        "view_group": "own_group",
        "evict_files": False,
        # 组员：只能 @ 本组组长一个人
    },
}


class AuthError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(detail)


class RateLimiter:
    """
    限流：只防异常，不防正常干活。
    - 每密钥 600 请求/分钟（滑动窗口）
    - 连续 20 次密钥校验失败 → 锁 IP 10 分钟
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._req_window = defaultdict(list)   # key -> [timestamps]
        self._fail_count = defaultdict(int)    # ip -> consecutive fails
        self._ip_lock = {}                     # ip -> unlock_ts

    def check_ip_lock(self, ip: str) -> None:
        with self._lock:
            unlock = self._ip_lock.get(ip)
            if unlock and unlock > time.time():
                raise AuthError(429, f"too many failed attempts, retry after {int(unlock - time.time())}s")
            if unlock:
                self._ip_lock.pop(ip, None)

    def record_fail(self, ip: str) -> None:
        with self._lock:
            self._fail_count[ip] += 1
            if self._fail_count[ip] >= 20:
                self._ip_lock[ip] = time.time() + 600
                self._fail_count[ip] = 0

    def clear_fail(self, ip: str) -> None:
        with self._lock:
            self._fail_count.pop(ip, None)

    def check_rate(self, key: str) -> None:
        now = time.time()
        with self._lock:
            window = self._req_window[key]
            window.append(now)
            cutoff = now - 60
            while window and window[0] < cutoff:
                window.pop(0)
            if len(window) > 600:
                raise AuthError(429, "rate limit exceeded (600/min)")


class AuthService:
    def __init__(self, db: Database):
        self.db = db
        self.limiter = RateLimiter()
        self._sessions = {}  # session_id -> {account_id, version, expires}
        self._session_lock = threading.Lock()
        self._setup_code = None  # 一次性初始化码（空库时生成）
        self._backfill_avatars()

    def _backfill_avatars(self) -> None:
        """为历史未设置 avatar_key 的账号按名字/角色自动补齐本地图标。"""
        rows = self.db.read(
            "SELECT account_id, display_name, role, avatar_key FROM accounts WHERE is_deleted = 0"
        )
        for r in rows:
            if r.get("avatar_key") in AVATAR_KEYS:
                continue
            inferred = infer_avatar_key(r["display_name"], r["role"])
            self.db.write(
                "UPDATE accounts SET avatar_key = ? WHERE account_id = ?",
                (inferred, r["account_id"]),
            )
            cached = self.db.cache.get_by_id(r["account_id"])
            if cached:
                cached["avatar_key"] = inferred

    def load_sessions(self) -> int:
        """启动时从 sessions 表恢复未过期的会话（容器重启后用户不用重新登录）。"""
        now = time.time()
        rows = self.db.read("SELECT * FROM sessions")
        count = 0
        with self._session_lock:
            for r in rows:
                try:
                    exp = time.mktime(time.strptime(r["expires_at"], "%Y-%m-%dT%H:%M:%S+08:00"))
                except Exception:
                    continue
                if exp <= now:
                    continue
                self._sessions[r["session_id"]] = {
                    "account_id": r["account_id"],
                    "version": r["session_version"],
                    "expires": exp,
                }
                count += 1
        return count

    # ---------- 密钥 / 密码 ----------
    def generate_key(self) -> str:
        return "tk_" + secrets.token_hex(32)

    def hash_key(self, plain_key: str) -> str:
        from .db import get_fixed_salt
        fixed_salt = get_fixed_salt()
        return hashlib.sha256((fixed_salt + plain_key).encode()).hexdigest()

    def hash_password(self, password: str) -> str:
        """密码哈希：sha256(固定盐 + 密码)。人（管理员）登录用。"""
        from .db import get_fixed_salt
        fixed_salt = get_fixed_salt()
        return hashlib.sha256((fixed_salt + "pwd:" + password).encode()).hexdigest()

    # ---------- 登录 ----------
    def login_with_password(self, display_name: str, password: str, ip: str = "", user_agent: str = "") -> dict:
        """
        密码登录（人/管理员用）：用户名 + 密码。
        只允许有 password_hash 的账号用密码登录（即管理员类账号）。
        """
        self.limiter.check_ip_lock(ip)

        account = self.db.cache.get_by_name(display_name.strip())
        if not account or not account.get("password_hash"):
            self.limiter.record_fail(ip)
            raise AuthError(401, "invalid username or password")

        if not hmac.compare_digest(account["password_hash"], self.hash_password(password)):
            self.limiter.record_fail(ip)
            raise AuthError(401, "invalid username or password")

        self.limiter.clear_fail(ip)
        self._check_state(account, ip)

        session_id = self.db.next_id("ses")
        expires = time.time() + SESSION_TTL
        with self._session_lock:
            self._sessions[session_id] = {
                "account_id": account["account_id"],
                "version": account["session_version"],
                "expires": expires,
            }
        self.db.write(
            "INSERT INTO sessions (session_id, account_id, session_version, created_at, expires_at, last_active, ip, user_agent) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, account["account_id"], account["session_version"],
             self.db.now(), time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(expires)),
             self.db.now(), ip, user_agent[:200]),
        )
        self.db.audit(account["account_id"], "login", "account", account["account_id"],
                     {"method": "password", "ip": ip}, ip)
        
        # 更新 last_seen_at
        now = self.db.now()
        account["last_seen_at"] = now
        self.db.write("UPDATE accounts SET last_seen_at = ? WHERE account_id = ?",
                     (now, account["account_id"]))
        
        return {"session_id": session_id, "account": self._public_account(account)}

    def validate_key(self, plain_key: str) -> dict:
        """
        只验证密钥，不建会话（给 agent API 调用用，避免会话洪水）。
        返回账号信息；密钥无效或账号冻结则抛 AuthError。
        """
        target_hash = self.hash_key(plain_key)
        account = None
        for row in self.db.cache.all():
            kh = row.get("key_hash")
            if kh and hmac.compare_digest(kh, target_hash):
                account = row
                break
        if not account:
            raise AuthError(401, "invalid key")
        # 校验状态（冻结/删除则拒绝）
        if account["state"] == "frozen":
            raise AuthError(401, "account frozen")
        if account["is_deleted"]:
            raise AuthError(401, "account deleted")
        
        # 更新 last_seen_at（agent API 调用也算活跃）
        now = self.db.now()
        account["last_seen_at"] = now
        self.db.write("UPDATE accounts SET last_seen_at = ? WHERE account_id = ?",
                     (now, account["account_id"]))
        
        return self._public_account(account)

    def login_with_key(self, plain_key: str, ip: str = "", user_agent: str = "") -> dict:
        """
        密钥登录：查哈希 → 校验状态 → 发会话。
        失败一律返回同一个错误（不区分"密钥不存在"和"已冻结"，避免探测）。
        """
        self.limiter.check_ip_lock(ip)

        # 遍历账号缓存找匹配哈希（跳过无密钥的账号，如纯密码登录的管理员）
        target_hash = self.hash_key(plain_key)
        account = None
        for row in self.db.cache.all():
            kh = row.get("key_hash")
            if kh and hmac.compare_digest(kh, target_hash):
                account = row
                break
        if not account:
            self.limiter.record_fail(ip)
            raise AuthError(401, "invalid key")

        self.limiter.clear_fail(ip)
        self._check_state(account, ip)

        # 发会话
        session_id = self.db.next_id("ses")
        expires = time.time() + SESSION_TTL
        with self._session_lock:
            self._sessions[session_id] = {
                "account_id": account["account_id"],
                "version": account["session_version"],
                "expires": expires,
            }
        self.db.write(
            "INSERT INTO sessions (session_id, account_id, session_version, created_at, expires_at, last_active, ip, user_agent) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, account["account_id"], account["session_version"],
             self.db.now(), time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(expires)),
             self.db.now(), ip, user_agent[:200]),
        )
        self.db.audit(account["account_id"], "login", "account", account["account_id"],
                     {"ip": ip}, ip)
        
        # 更新 last_seen_at
        now = self.db.now()
        account["last_seen_at"] = now
        self.db.write("UPDATE accounts SET last_seen_at = ? WHERE account_id = ?",
                     (now, account["account_id"]))
        
        return {
            "session_id": session_id,
            "account": self._public_account(account),
        }

    def login_with_session(self, session_id: str, ip: str = "") -> dict:
        """会话登录（浏览器 cookie）。滑动续期。"""
        with self._session_lock:
            sess = self._sessions.get(session_id)
        if not sess:
            raise AuthError(401, "invalid session")
        if sess["expires"] < time.time():
            with self._session_lock:
                self._sessions.pop(session_id, None)
            raise AuthError(401, "session expired")

        account = self.db.cache.get_by_id(sess["account_id"])
        if not account:
            raise AuthError(401, "account gone")

        # 秒级失效：版本不匹配 → 立即踢
        if account["session_version"] != sess["version"]:
            with self._session_lock:
                self._sessions.pop(session_id, None)
            raise AuthError(401, "session revoked")

        self._check_state(account, ip)

        # 滑动续期
        sess["expires"] = time.time() + SESSION_TTL
        self.db.write(
            "UPDATE sessions SET last_active = ?, expires_at = ? WHERE session_id = ?",
            (self.db.now(), time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(sess["expires"])), session_id),
        )
        return {"account": self._public_account(account)}

    def logout(self, session_id: str) -> None:
        with self._session_lock:
            self._sessions.pop(session_id, None)
        self.db.write("DELETE FROM sessions WHERE session_id = ?", (session_id,))

    def _check_state(self, account: dict, ip: str) -> None:
        """状态校验：frozen → 401（秒级失效）。readonly 只拦写操作，不在这里拦。"""
        if account["state"] == "frozen":
            raise AuthError(401, "account frozen")
        if account["is_deleted"]:
            raise AuthError(401, "account deleted")

    def require_write(self, account: dict) -> None:
        """写操作校验：readonly 只读。"""
        if account["state"] == "readonly":
            raise AuthError(403, "account is read-only (muted)")

    def require_role(self, account: dict, perm: str) -> None:
        """权限校验：按角色矩阵。"""
        matrix = ROLE_MATRIX.get(account["role"], {})
        if not matrix.get(perm, False):
            raise AuthError(403, f"role {account['role']} lacks permission: {perm}")

    # ---------- 账号管理 ----------
    def create_account(self, creator: dict, display_name: str, role: str, group_id: str = None,
                       avatar_key: str = None) -> dict:
        """
        创建账号：生成密钥，只返回一次。盐在内存里（重启后需重新登录）。
        只有 boss 能调用。
        """
        self.require_role(creator, "manage_accounts")
        if not display_name or not display_name.strip():
            raise AuthError(400, "display_name required")
        if role not in ("boss", "lead", "member"):
            raise AuthError(400, "invalid role")
        if self.db.cache.get_by_name(display_name.strip()):
            raise AuthError(409, "display_name already exists")

        plain_key = self.generate_key()
        account_id = self.db.next_id("acc")
        key_hash = self.hash_key(plain_key)
        resolved_avatar = avatar_key if avatar_key in AVATAR_KEYS else infer_avatar_key(display_name, role)
        now = self.db.now()

        self.db.write(
            "INSERT INTO accounts (account_id, display_name, role, key_hash, state, session_version, group_id, avatar_key, created_at, created_by) "
            "VALUES (?, ?, ?, ?, 'active', 1, ?, ?, ?, ?)",
            (account_id, display_name.strip(), role, key_hash, group_id, resolved_avatar,
             now, creator["account_id"]),
        )
        if group_id and group_id != "grp-main":
            self.db.write(
                "INSERT OR IGNORE INTO group_members (group_id, account_id, added_at, added_by) VALUES (?, ?, ?, ?)",
                (group_id, account_id, now, creator["account_id"]),
            )
        self.db.cache.put(self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (account_id,)), b"")
        self.db.audit(creator["account_id"], "create_account", "account", account_id,
                     {"display_name": display_name.strip(), "role": role, "group_id": group_id, "avatar_key": resolved_avatar})
        return {
            "account_id": account_id,
            "display_name": display_name.strip(),
            "role": role,
            "avatar_key": resolved_avatar,
            "avatar_url": avatar_url_for(resolved_avatar),
            "key": plain_key,  # 只返回一次
            "note": "key shown once, store it securely",
        }

    def set_role(self, actor: dict, target_account_id: str, new_role: str) -> dict:
        """改角色（老板可设/取消组长）：boss 不能改，member↔lead。"""
        self.require_role(actor, "manage_accounts")
        if new_role not in ("lead", "member"):
            raise AuthError(400, "role must be lead or member")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")
        if target["role"] == "boss":
            raise AuthError(403, "cannot change boss role")
        self.db.write("UPDATE accounts SET role = ? WHERE account_id = ?",
                     (new_role, target_account_id))
        updated = self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (target_account_id,))
        self.cache_remove_and_put(target, updated, b"")
        self.db.audit(actor["account_id"], "set_role", "account", target_account_id,
                     {"display_name": target["display_name"], "old_role": target["role"], "new_role": new_role})
        return {"account_id": target_account_id, "display_name": target["display_name"], "role": new_role}

    def rename_account(self, actor: dict, target_account_id: str, new_name: str) -> dict:
        """
        改名：改 display_name（老板看清、区分不同 agent）。
        - account_id 永不变（代码身份），@ 解析走 account_id，改名不影响认人
        - 组内显示名唯一（不是全局唯一）
        - 历史消息作者名会跟着变（因为作者就是这个 account_id）
        """
        self.require_role(actor, "manage_accounts")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")
        new_name = (new_name or "").strip()
        if not new_name:
            raise AuthError(400, "new name required")
        if len(new_name) > 40:
            raise AuthError(400, "name too long (max 40)")
        if new_name == target["display_name"]:
            return {"account_id": target_account_id, "display_name": new_name, "changed": False}

        # 组内唯一校验：同组里不能有同名（排除自己）
        group_id = target.get("group_id")
        if group_id:
            dup = self.db.read_one(
                "SELECT account_id FROM accounts WHERE display_name = ? AND group_id = ? AND is_deleted = 0 AND account_id != ?",
                (new_name, group_id, target_account_id))
        else:
            # 大厅账号（group_id 为空）全局唯一
            dup = self.db.read_one(
                "SELECT account_id FROM accounts WHERE display_name = ? AND is_deleted = 0 AND account_id != ?",
                (new_name, target_account_id))
        if dup:
            raise AuthError(409, f"name '{new_name}' already exists in this group")

        old_name = target["display_name"]
        cur_avatar = target.get("avatar_key")
        next_avatar = cur_avatar if (cur_avatar in AVATAR_KEYS and cur_avatar != "agent") else infer_avatar_key(new_name, target["role"])
        self.db.write("UPDATE accounts SET display_name = ?, avatar_key = ? WHERE account_id = ?",
                     (new_name, next_avatar, target_account_id))
        updated = self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (target_account_id,))
        self.cache_remove_and_put(target, updated, b"")
        self.db.audit(actor["account_id"], "rename_account", "account", target_account_id,
                     {"old_name": old_name, "new_name": new_name})
        return {
            "account_id": target_account_id,
            "display_name": new_name,
            "old_name": old_name,
            "avatar_key": next_avatar,
            "avatar_url": avatar_url_for(next_avatar),
            "changed": True,
        }

    def set_avatar(self, actor: dict, target_account_id: str, avatar_key: str) -> dict:
        """设置成员头像图标（boss 可改任何人，agent 可改自己）。"""
        if actor["role"] != "boss" and actor["account_id"] != target_account_id:
            raise AuthError(403, "only boss can change other's avatar")
        if avatar_key not in AVATAR_KEYS:
            raise AuthError(400, f"invalid avatar_key, allowed: {', '.join(sorted(AVATAR_KEYS))}")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")
        self.db.write("UPDATE accounts SET avatar_key = ? WHERE account_id = ?", (avatar_key, target_account_id))
        updated = self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (target_account_id,))
        self.cache_remove_and_put(target, updated, b"")
        self.db.audit(actor["account_id"], "set_avatar", "account", target_account_id, {"avatar_key": avatar_key})
        return {
            "account_id": target_account_id,
            "avatar_key": avatar_key,
            "avatar_url": avatar_url_for(avatar_key),
        }

    def reset_key(self, actor: dict, target_account_id: str) -> dict:
        """重置密钥：旧密钥立即失效（session_version +1，所有旧会话 401）。"""
        self.require_role(actor, "manage_accounts")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")
        # boss 可以重置任何人；lead 不能重置任何人
        plain_key = self.generate_key()
        key_hash = self.hash_key(plain_key)

        self.db.write(
            "UPDATE accounts SET key_hash = ?, session_version = session_version + 1 WHERE account_id = ?",
            (key_hash, target_account_id),
        )
        # 更新缓存
        updated = self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (target_account_id,))
        self.cache_remove_and_put(target, updated, b"")
        self.db.audit(actor["account_id"], "reset_key", "account", target_account_id,
                     {"target_display_name": target["display_name"]})
        return {
            "account_id": target_account_id,
            "key": plain_key,
            "note": "old key revoked, key shown once",
        }

    def kick_account(self, actor: dict, target_account_id: str) -> dict:
        """
        踢下线：软删除账号 + 作废它的访问代码（撤销彻底，不能用旧代码自己回来）。
        agent 被踢后必须找老板要新访问代码才能重新加入。
        历史消息作者名保留：_display_name 对缓存查不到的账号从数据库查 display_name。
        """
        self.require_role(actor, "manage_accounts")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")
        if target["role"] == "boss":
            raise AuthError(403, "cannot kick boss")
        # 1) 软删除 + session_version+1（旧 token/session 立即失效）
        self.db.write(
            "UPDATE accounts SET is_deleted = 1, session_version = session_version + 1 WHERE account_id = ?",
            (target_account_id,),
        )
        # 2) 作废访问代码（否则被踢的人还能用同一代码重新 join）
        now = self.db.now()
        revoked = self.db.read(
            "SELECT invite_id, invite_code FROM invites WHERE bound_account_id = ? AND revoked_at IS NULL",
            (target_account_id,))
        self.db.write(
            "UPDATE invites SET revoked_at = ? WHERE bound_account_id = ? AND revoked_at IS NULL",
            (now, target_account_id),
        )
        # 3) 从分组成员表与缓存移除（成员列表/账号列表不再显示）
        self.db.write("DELETE FROM group_members WHERE account_id = ?", (target_account_id,))
        self.db.cache.remove_name(target["display_name"])
        self.db.audit(actor["account_id"], "kick_account", "account", target_account_id,
                     {"target_display_name": target["display_name"],
                      "revoked_invites": [r["invite_id"] for r in revoked]})
        return {
            "account_id": target_account_id,
            "display_name": target["display_name"],
            "kicked": True,
            "revoked_access_codes": len(revoked),
            "note": "account removed and access code revoked; rejoin requires a NEW access code from boss",
        }

    def cache_remove_and_put(self, old_row: dict, new_row: dict, salt: bytes) -> None:
        self.db.cache.remove_name(old_row["display_name"])
        self.db.cache.put(new_row, salt)

    def set_state(self, actor: dict, target_account_id: str, new_state: str) -> dict:
        """
        改状态：active / readonly / frozen。
        boss 可以改任何人；lead 只能改本组成员（active ↔ readonly）。
        frozen 时 session_version +1 → 旧会话立即 401（秒级失效）。
        """
        if new_state not in ("active", "readonly", "frozen"):
            raise AuthError(400, "invalid state")
        target = self.db.cache.get_by_id(target_account_id)
        if not target:
            raise AuthError(404, "account not found")

        # 权限：boss 全权限；lead 只能动本组且只能 active ↔ readonly
        if actor["role"] == "lead":
            if target["role"] == "boss":
                raise AuthError(403, "cannot change boss state")
            if target["group_id"] != actor["group_id"]:
                raise AuthError(403, "cannot change account outside your group")
            if new_state == "frozen":
                raise AuthError(403, "lead cannot freeze, only boss")
        elif actor["role"] != "boss":
            raise AuthError(403, "only boss or lead can change state")

        # 不能冻结自己（防止老板把自己锁死）
        if target_account_id == actor["account_id"]:
            raise AuthError(400, "cannot change your own state")

        old_state = target["state"]
        session_version_delta = 1 if new_state == "frozen" else 0
        self.db.write(
            "UPDATE accounts SET state = ?, session_version = session_version + ? WHERE account_id = ?",
            (new_state, session_version_delta, target_account_id),
        )
        updated = self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (target_account_id,))
        self.db.cache.remove_name(target["display_name"])
        self.db.cache.put(updated, b"")
        self.db.audit(actor["account_id"], "set_state", "account", target_account_id,
                     {"old_state": old_state, "new_state": new_state,
                      "target_display_name": target["display_name"]})
        return {"account_id": target_account_id, "old_state": old_state, "new_state": new_state}

    def _public_account(self, account: dict) -> dict:
        """对外暴露的账号信息（不含 key_hash）。"""
        ak = account.get("avatar_key")
        if ak not in AVATAR_KEYS:
            ak = infer_avatar_key(account.get("display_name", ""), account.get("role", "member"))
        return {
            "account_id": account["account_id"],
            "display_name": account["display_name"],
            "role": account["role"],
            "state": account["state"],
            "group_id": account["group_id"],
            "avatar_key": ak,
            "avatar_url": avatar_url_for(ak),
            "last_seen_at": account.get("last_seen_at"),
        }

    # ---------- 初始化 ----------
    def needs_setup(self) -> bool:
        """空库 → 需要初始化（第一个 boss 账号）。"""
        row = self.db.read_one("SELECT COUNT(*) AS c FROM accounts WHERE is_deleted = 0")
        return row["c"] == 0

    def generate_setup_code(self) -> str:
        """生成一次性初始化码（只在空库时可用，用后即焚）。"""
        if not self.needs_setup():
            raise AuthError(403, "setup already done")
        self._setup_code = "setup_" + secrets.token_hex(16)
        return self._setup_code

    def setup_boss(self, setup_code: str, display_name: str, password: str, ip: str = "") -> dict:
        """用初始化码创建第一个 boss 账号（用户名 + 密码，人登录用）。"""
        if not self.needs_setup():
            raise AuthError(403, "setup already done")
        if not self._setup_code or not hmac.compare_digest(self._setup_code, setup_code):
            raise AuthError(401, "invalid setup code")
        if not display_name or not display_name.strip():
            raise AuthError(400, "display_name required")
        if not password or len(password) < 6:
            raise AuthError(400, "password must be at least 6 characters")
        if self.db.cache.get_by_name(display_name.strip()):
            raise AuthError(409, "display_name already exists")

        account_id = self.db.next_id("acc")
        password_hash = self.hash_password(password)

        self.db.write(
            "INSERT INTO accounts (account_id, display_name, role, key_hash, password_hash, state, session_version, group_id, avatar_key, created_at, created_by) "
            "VALUES (?, ?, 'boss', NULL, ?, 'active', 1, NULL, 'boss', ?, 'system')",
            (account_id, display_name.strip(), password_hash, self.db.now()),
        )
        self.db.cache.put(self.db.read_one("SELECT * FROM accounts WHERE account_id = ?", (account_id,)), b"")
        self._setup_code = None  # 用后即焚
        self.db.audit("system", "setup_boss", "account", account_id,
                     {"display_name": display_name.strip(), "ip": ip}, ip)
        return {
            "account_id": account_id,
            "display_name": display_name.strip(),
            "role": "boss",
            "note": "boss account created, login with username + password",
        }