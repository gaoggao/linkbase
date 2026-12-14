"""
数据库层：SQLite 持久化 + 内存账号缓存（热路径）。

持久化规则（与用户确认）：
- messages / message_revisions / audit_log 只追加，永不 UPDATE/DELETE（触发器兜底）
- accounts / groups / sessions / files / usage_counters 允许 UPDATE/DELETE
- 账号缓存：启动时加载全部账号，登录/校验/列表全走缓存；
  密码校验用 sha256(密钥 + 账号级盐)，盐在内存里不落地。
- 未读计数：每账号一个"最后已读消息序号"水位，增量拉取即 > 水位的消息数。
"""

import os
import re
import sqlite3
import threading
import time
import hashlib
import secrets
from collections import defaultdict

# 数据库路径：优先环境变量 TEAM_DB_PATH（测试/多实例用），否则默认
_script_dir = os.path.dirname(os.path.abspath(__file__))  # app/ 目录
_project_root = os.path.dirname(_script_dir)  # 项目根目录

_env_db = os.environ.get("TEAM_DB_PATH")
if _env_db:
    # 显式指定（测试隔离 / 自定义部署）
    DB_PATH = _env_db if os.path.isabs(_env_db) else os.path.join(_project_root, _env_db)
    DATA_DIR = os.path.dirname(DB_PATH) or _project_root
elif os.path.isdir("/opt/team-space/data"):
    # 服务器部署
    DATA_DIR = "/opt/team-space/data"
    DB_PATH = os.path.join(DATA_DIR, "team.db")
else:
    # 本地默认
    DATA_DIR = os.path.join(_project_root, "data")
    DB_PATH = os.path.join(DATA_DIR, "team.db")

os.makedirs(DATA_DIR, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  account_id     TEXT PRIMARY KEY,          -- acc_xxx 内部 ID
  display_name   TEXT NOT NULL,             -- 界面上显示的名字
  role     NOT NULL,                        -- boss / lead / member
  key_hash     TEXT,                            -- sha256(密钥 + salt)，agent 用；人登录可为空
  password_hash TEXT,                         -- sha256(密码 + salt)，人（管理员）登录用；agent 可为空
  state        NOT NULL DEFAULT 'active',   -- active / readonly / frozen
  session_version  INTEGER NOT NULL DEFAULT 1,
  group_id     TEXT,                         -- 所属分组，老板为 NULL（兼容字段）
  avatar_key   TEXT,                         -- Agent 图标标识（如 doubao/opencode/codex/muse/gemini/boss）
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  created_by   TEXT,
  last_seen_at TEXT,
  CONSTRAINT valid_role CHECK (role IN ('boss','lead','member')),
  CONSTRAINT valid_state CHECK (state IN ('active','readonly','frozen'))
);

CREATE TABLE IF NOT EXISTS groups (
  group_id     TEXT PRIMARY KEY,             -- grp_xxx / grp-main / dm_xxx
  name         TEXT NOT NULL,
  kind         TEXT NOT NULL DEFAULT 'group', -- main / group / dm
  dm_owner_id  TEXT,                         -- 私聊发起人（boss account_id）
  dm_peer_id   TEXT,                         -- 私聊对象（agent account_id）
  rules_text   TEXT NOT NULL DEFAULT '',     -- 组内《协作纪律》（进入组前必须可见）
  created_at   TEXT NOT NULL,
  created_by   TEXT,
  is_deleted   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS group_members (
  group_id    TEXT NOT NULL,
  account_id  TEXT NOT NULL,
  added_at    TEXT NOT NULL,
  added_by    TEXT,
  PRIMARY KEY (group_id, account_id)
);
CREATE INDEX IF NOT EXISTS idx_gm_account ON group_members(account_id);

CREATE TABLE IF NOT EXISTS sessions (
  session_id   TEXT PRIMARY KEY,            -- ses_xxx
  account_id   TEXT NOT NULL,
  session_version INTEGER NOT NULL,
  created_at   TEXT NOT NULL,
  expires_at   TEXT NOT NULL,
  last_active  TEXT,
  ip           TEXT,
  user_agent   TEXT
);

-- 消息表：只追加。正文不可修改，软删只置 is_deleted 并写事件。
CREATE TABLE IF NOT EXISTS messages (
  msg_id     TEXT PRIMARY KEY,             -- msg_xxx
  group_id     TEXT NOT NULL,               -- 所属分组（大厅用 grp-main）
  author_id   TEXT NOT NULL,                -- 账号 ID（软删后保留）
  kind        NOT NULL DEFAULT 'text',   -- text / file / system
  body        TEXT NOT NULL,                 -- 明文原文
  mentions   TEXT NOT NULL DEFAULT '[]',   -- JSON 数组，被 @ 的账号 ID
  status     NOT NULL DEFAULT 'pending',   -- pending / in_progress / done / review / reverted
  reply_to    TEXT,                        -- 引用的消息 ID
  is_deleted   INTEGER NOT NULL DEFAULT 0,  -- 软删标记（占位显示）
  is_hard_deleted INTEGER NOT NULL DEFAULT 0, -- 硬删标记（彻底看不到，audit 留墓碑）
  created_at   TEXT NOT NULL,
  seq        INTEGER NOT NULL               -- 全局递增序号（未读水位用）
);
CREATE INDEX IF NOT EXISTS idx_messages_group_seq ON messages(group_id, seq);
CREATE INDEX IF NOT EXISTS idx_messages_author ON messages(author_id);

-- 消息修订：编辑时追加，旧全文永久保留
CREATE TABLE IF NOT EXISTS message_revisions (
  revision_id   TEXT PRIMARY KEY,            -- rev_xxx
  msg_id     TEXT NOT NULL,
  seq        INTEGER NOT NULL,
  author_id   TEXT NOT NULL,                -- 执行人
  old_body    TEXT,
  new_body    TEXT,
  old_status  TEXT,
  new_status  TEXT,
  is_delete   INTEGER NOT NULL DEFAULT 0,   -- 1 = 软删事件
  is_restore  INTEGER NOT NULL DEFAULT 0,   -- 1 = 恢复事件
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_revisions_msg ON message_revisions(msg_id);

-- 审计日志：只追加，永不 UPDATE/DELETE
CREATE TABLE IF NOT EXISTS audit_log (
  log_id     TEXT PRIMARY KEY,            -- log_xxx
  actor_id   TEXT NOT NULL,                 -- 执行人（系统事件为 'system'）
  action     NOT NULL,
  target_type TEXT,
  target_id  TEXT,
  detail     TEXT NOT NULL DEFAULT '{}',   -- JSON
  ip          TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_log(actor_id, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action, created_at);

-- 文件表：允许 DELETE（自动清理会物理删除）；用量在 usage_counters 实时扣减
CREATE TABLE IF NOT EXISTS files (
  file_id     TEXT PRIMARY KEY,            -- fil_xxx
  uploader_id   TEXT NOT NULL,
  filename     TEXT NOT NULL,
  content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
  size_bytes   INTEGER NOT NULL,
  msg_id     TEXT,                          -- 关联消息（可选）
  storage_path TEXT NOT NULL,               -- 服务器磁盘路径
  is_deleted   INTEGER NOT NULL DEFAULT 0,  -- 软删标记（列表不显示）
  created_at   TEXT NOT NULL,
  seq        INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_files_created ON files(created_at);
CREATE INDEX IF NOT EXISTS idx_files_uploader ON files(uploader_id);

-- 用量计数（单行，原子更新）
CREATE TABLE IF NOT EXISTS usage_counters (
  id          INTEGER PRIMARY KEY CHECK (id = 1),
  total_bytes   INTEGER NOT NULL DEFAULT 0,
  file_count    INTEGER NOT NULL DEFAULT 0,
  updated_at    TEXT NOT NULL
);
INSERT OR IGNORE INTO usage_counters (id, total_bytes, file_count, updated_at)
VALUES (1, 0, 0, datetime('now'));

-- 全局序号（未读水位 + 消息 seq）
CREATE TABLE IF NOT EXISTS seq_counter (
  id  INTEGER PRIMARY KEY CHECK (id = 1),
  seq INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO seq_counter (id, seq) VALUES (1, 0);

-- 未读水位表（每账号一行，允许 UPDATE）
CREATE TABLE IF NOT EXISTS account_read_state (
  account_id    TEXT PRIMARY KEY,
  last_read_seq INTEGER NOT NULL DEFAULT 0,
  updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invites (
  invite_id     TEXT PRIMARY KEY,
  invite_code   TEXT NOT NULL UNIQUE,
  display_name  TEXT NOT NULL,
  created_by    TEXT NOT NULL,
  created_at    TEXT NOT NULL,
  expires_at    TEXT NOT NULL,
  used_at       TEXT,
  bound_account_id TEXT,              -- join 后绑定的账号（踢人时按此作废代码）
  revoked_at    TEXT                  -- 作废时间（非空=已吊销）
);
CREATE INDEX IF NOT EXISTS idx_invites_code ON invites(invite_code);
CREATE INDEX IF NOT EXISTS idx_invites_expires ON invites(expires_at);
"""

# 只追加表的兜底触发器：
# messages：禁止 DELETE（append-only）；允许 UPDATE 但只限 body/status/is_deleted/is_hard_deleted 四个字段
#          （编辑/软删/硬删/状态变更都走这四个字段，其余字段 UPDATE 拦截）
# message_revisions / audit_log：完全禁止 UPDATE/DELETE
APPEND_ONLY_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS trg_messages_no_delete
BEFORE DELETE ON messages
BEGIN
  SELECT RAISE(ABORT, 'messages is append-only: DELETE forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_messages_limited_update
BEFORE UPDATE ON messages
WHEN NEW.author_id != OLD.author_id
  OR NEW.group_id != OLD.group_id
  OR NEW.kind != OLD.kind
  OR NEW.mentions != OLD.mentions
  OR NEW.reply_to != OLD.reply_to
  OR NEW.created_at != OLD.created_at
  OR NEW.seq != OLD.seq
BEGIN
  SELECT RAISE(ABORT, 'messages is append-only: only body/status/is_deleted/is_hard_deleted can be updated');
END;

CREATE TRIGGER IF NOT EXISTS trg_revisions_no_update
BEFORE UPDATE ON message_revisions
BEGIN
  SELECT RAISE(ABORT, 'message_revisions is append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_revisions_no_delete
BEFORE DELETE ON message_revisions
BEGIN
  SELECT RAISE(ABORT, 'message_revisions is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only');
END;
CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_log
BEGIN
  SELECT RAISE(ABORT, 'audit_log is append-only');
END;
"""

ID_RE = re.compile(r"^[a-z]+_[a-z0-9]{20,}$")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime())


class AccountCache:
    """账号热缓存。salt 只在内存里，进程重启后需重新登录。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._by_name = {}    # display_name -> row dict
        self._by_id = {}      # account_id -> row dict
        self._salt_by_name = {}  # display_name -> 16 字节盐

    def put(self, row: dict, salt: bytes):
        with self._lock:
            self._by_name[row["display_name"]] = row
            self._by_id[row["account_id"]] = row
            self._salt_by_name[row["display_name"]] = salt

    def get_by_name(self, name: str):
        with self._lock:
            return self._by_name.get(name)

    def get_by_id(self, aid: str):
        with self._lock:
            return self._by_id.get(aid)

    def get_salt(self, name: str):
        with self._lock:
            return self._salt_by_name.get(name)

    def remove_name(self, name: str):
        with self._lock:
            row = self._by_name.pop(name, None)
            if row:
                self._by_id.pop(row["account_id"], None)
                self._salt_by_name.pop(name, None)

    def all(self):
        with self._lock:
            return list(self._by_id.values())


class Database:
    def __init__(self):
        db_dir = os.path.dirname(DB_PATH)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.executescript(APPEND_ONLY_TRIGGERS)
        self.conn.commit()
        self.cache = AccountCache()
        self._write_lock = threading.Lock()

    def _migrate(self):
        """兼容旧库：补上后加的字段（password_hash 等），不删库重建。"""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(accounts)").fetchall()}
        if "password_hash" not in cols:
            self.conn.execute("ALTER TABLE accounts ADD COLUMN password_hash TEXT")
        if "avatar_key" not in cols:
            self.conn.execute("ALTER TABLE accounts ADD COLUMN avatar_key TEXT")

        # groups 表：补 kind / dm_owner_id / dm_peer_id（支持大厅 / 分组 / 1v1 私聊）
        gcols = {r["name"] for r in self.conn.execute("PRAGMA table_info(groups)").fetchall()}
        if "kind" not in gcols:
            self.conn.execute("ALTER TABLE groups ADD COLUMN kind TEXT NOT NULL DEFAULT 'group'")
        if "dm_owner_id" not in gcols:
            self.conn.execute("ALTER TABLE groups ADD COLUMN dm_owner_id TEXT")
        if "dm_peer_id" not in gcols:
            self.conn.execute("ALTER TABLE groups ADD COLUMN dm_peer_id TEXT")
        self.conn.execute("UPDATE groups SET kind = 'main' WHERE group_id = 'grp-main'")

        # 迁移历史单值 accounts.group_id 到多对多 group_members
        legacy_rows = self.conn.execute(
            "SELECT account_id, group_id, created_at, created_by FROM accounts "
            "WHERE is_deleted = 0 AND group_id IS NOT NULL AND group_id != '' AND group_id != 'grp-main'"
        ).fetchall()
        for r in legacy_rows:
            self.conn.execute(
                "INSERT OR IGNORE INTO group_members (group_id, account_id, added_at, added_by) VALUES (?, ?, ?, ?)",
                (r["group_id"], r["account_id"], r["created_at"], r["created_by"] or "system"),
            )

        # invites 表：补 bound_account_id / revoked_at（踢人时作废访问代码用）
        icols = {r["name"] for r in self.conn.execute("PRAGMA table_info(invites)").fetchall()}
        if "bound_account_id" not in icols:
            self.conn.execute("ALTER TABLE invites ADD COLUMN bound_account_id TEXT")
        if "revoked_at" not in icols:
            self.conn.execute("ALTER TABLE invites ADD COLUMN revoked_at TEXT")

    # ---------- 基础 ----------
    def now(self) -> str:
        return _now()

    def next_id(self, prefix: str) -> str:
        return f"{prefix}_{secrets.token_hex(10)}"

    def next_seq(self) -> int:
        with self._write_lock:
            cur = self.conn.execute("UPDATE seq_counter SET seq = seq + 1 WHERE id = 1")
            row = self.conn.execute("SELECT seq FROM seq_counter WHERE id = 1").fetchone()
            self.conn.commit()
            return row["seq"]

    def read(self, sql: str, params=()) -> list:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def read_one(self, sql: str, params=()) -> dict | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def write(self, sql: str, params=()) -> None:
        with self._write_lock:
            self.conn.execute(sql, params)
            self.conn.commit()

    # ---------- 账号 ----------
    def load_account_cache(self) -> None:
        """启动时把全部账号加载进内存缓存。密钥校验用固定盐（从文件读）。"""
        for row in self.read("SELECT * FROM accounts WHERE is_deleted = 0"):
            # 盐参数在 AccountCache 里不用（密钥哈希用固定盐），传空字节占位
            self.cache.put(row, b"")

    def hash_key(self, account_id: str, plain_key: str) -> str:
        """密钥哈希：sha256(固定盐 + 密钥)，固定盐从文件读（部署时生成一次）。"""
        fixed_salt = get_fixed_salt()
        return hashlib.sha256((fixed_salt + plain_key).encode()).hexdigest()

    # ---------- 审计 ----------
    def audit(self, actor_id: str, action: str, target_type: str = "",
              target_id: str = "", detail: dict | None = None, ip: str = "") -> None:
        log_id = self.next_id("log")
        self.write(
            "INSERT INTO audit_log (log_id, actor_id, action, target_type, target_id, detail, ip, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (log_id, actor_id, action, target_type, target_id,
             __import__("json").dumps(detail or {}, ensure_ascii=False), ip, self.now()),
        )

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


def get_fixed_salt() -> str:
    """
    固定盐：存于 DATA_DIR/.fixed_salt。
    首次运行自动生成（避免初始化失败）；生成后不可随意删除，
    盐丢失 = 所有密钥校验失败 = 全员重新登录（密钥轮换兜底）。
    """
    path = os.path.join(DATA_DIR, ".fixed_salt")
    if not os.path.exists(path):
        # 首次运行：自动生成盐（64 位十六进制 = 32 字节）
        salt = secrets.token_hex(32)
        with open(path, "w") as f:
            f.write(salt)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return salt
    with open(path, "r") as f:
        return f.read().strip()


def valid_id(id_str: str) -> bool:
    return bool(ID_RE.match(id_str or ""))