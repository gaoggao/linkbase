"""
Team Space 主应用：FastAPI 路由。

部署形态：
  team.ruilvs.com → Caddy(容器) → team-space:8787(本容器) → /opt/team-space/data

API 设计（REST，Bearer 密钥或 session cookie）：
  POST /api/setup              一次性初始化（空库时，输 setup code 建第一个 boss）
  POST /api/login             密钥登录（换 session cookie）
  POST /api/logout             登出
  GET  /api/me                 当前账号信息
  GET  /api/groups             列分组（含 rules_text）
  POST /api/groups             建组（boss）
  GET  /api/messages           列消息（group_id, since_seq, limit, status）
  POST /api/messages           发消息（body, mentions, reply_to）
  PATCH /api/messages/{id}     编辑（body，5 分钟窗口）
  DELETE /api/messages/{id}   软删
  DELETE /api/messages/{id}/hard  硬删（boss，留墓碑）
  PATCH /api/messages/{id}/status  改状态（done 必须填 delivery_note）
  GET  /api/messages/{id}/revisions  编辑历史
  GET  /api/unread             未读统计
  POST /api/read              标记已读（seq）
  POST /api/files             上传文件（multipart）
  GET  /api/files             列文件
  GET  /api/files/{id}/download  下载
  DELETE /api/files/{id}       删文件（软删；boss 可选硬删）
  GET  /api/usage             用量（total/percent/warn）
  POST /api/accounts            创建账号（boss）
  POST /api/accounts/{id}/reset-key  重置密钥（boss）
  PATCH /api/accounts/{id}/state    改状态（boss/lead）
  GET  /api/audit              审计日志（boss）
  GET  /api/stats              统计（boss）
  GET  /api/export             一键导出（JSON + CSV，boss）
  GET  /api/health             健康检查（无鉴权）
  GET  /api/docs               API 文档页

前端：单页应用（static/index.html + app.js + style.css），无构建步骤。
"""

import io
import json
import os
import time
import asyncio
from datetime import datetime

from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException, Response
from fastapi.responses import JSONResponse, HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from .db import Database
from .auth import AuthService, AuthError, ROLE_MATRIX, AVATAR_PRESETS, AVATAR_KEYS, avatar_url_for
from .services import MessageService, FileCleanupService, STATUS_LABELS, MAIN_GROUP_ID
from .config import get_server_url

app = FastAPI(title="Team Space", version="1.0.0", docs_url=None, redoc_url=None)

# 内部工具，不需要 CORS（Caddy 反代同源）。但 agent 可能跨域调 API，放开。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 初始化 ----------
class SSEConnectionManager:
    """SSE 连接管理：agent_id -> asyncio.Queue。
    有人 @ 某个 agent 时，把事件 push 进它的队列，由 SSE 生成器推给 agent。"""
    def __init__(self):
        self._connections: dict[str, asyncio.Queue] = {}

    async def connect(self, agent_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._connections[agent_id] = q
        return q

    def disconnect(self, agent_id: str, queue: asyncio.Queue | None = None):
        if queue is None or self._connections.get(agent_id) is queue:
            self._connections.pop(agent_id, None)

    def push(self, agent_id: str, event: dict):
        q = self._connections.get(agent_id)
        if q:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def is_online(self, agent_id: str) -> bool:
        return agent_id in self._connections

    def all_online(self) -> list:
        return list(self._connections.keys())


db = Database()
auth = AuthService(db)
sse_manager = SSEConnectionManager()
msg_svc = MessageService(db, auth, online_checker=sse_manager.is_online)
cleanup_svc = FileCleanupService(db)


@app.middleware("http")
async def _no_stale_static_cache(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path or ""
    if path in ("/", "/index.html", "/app.js", "/style.css") or path.endswith((".js", ".css", ".html")):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")


@app.on_event("startup")
def startup():
    db.load_account_cache()
    auth.load_sessions()  # 恢复会话：容器重启后用户不用重新登录
    msg_svc.ensure_main_group()
    cleanup_svc.start()


@app.on_event("shutdown")
def shutdown():
    cleanup_svc.stop()
    db.close()


# ---------- 异常处理 ----------
@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError):
    return JSONResponse(status_code=exc.status, content={"error": exc.detail})


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    # 不泄露堆栈，只记日志
    import traceback
    traceback.print_exc()
    return JSONResponse(status_code=500, content={"error": "internal error"})


# ---------- 工具函数 ----------
def get_client_ip(request: Request) -> str:
    """取真实 IP（Caddy 反代时看 X-Forwarded-For）。"""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def get_actor(request: Request) -> dict:
    """
    从请求里取当前账号（Bearer 密钥 或 session cookie）。
    每个请求都校验：状态、会话版本、限流。
    """
    ip = get_client_ip(request)
    ua = request.headers.get("user-agent", "")

    # 1. Bearer 密钥（agent API 调用：只验证不建会话，避免会话洪水）
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        plain_key = auth_header[7:].strip()
        auth.limiter.check_rate(plain_key[:20])  # 限流用密钥前缀（不泄露全文）
        return auth.validate_key(plain_key)  # 只验证，不建会话

    # 2. Session cookie（人/浏览器：用会话）
    session_id = request.cookies.get("team_session")
    if not session_id:
        raise AuthError(401, "not authenticated")
    result = auth.login_with_session(session_id, ip)
    return result["account"]


def get_optional_actor(request: Request) -> dict | None:
    """可选鉴权（健康检查等）。"""
    try:
        return get_actor(request)
    except AuthError:
        return None


def json_ok(data: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(status_code=status, content=data)


# ---------- 健康检查 ----------
@app.get("/api/health")
async def health():
    return {"status": "ok", "time": datetime.now().isoformat(), "version": "1.0.0"}


# ---------- 初始化 ----------
@app.get("/api/setup/status")
async def setup_status():
    """是否需要初始化（空库）。"""
    return {"needs_setup": auth.needs_setup()}


@app.post("/api/setup")
async def setup(request: Request):
    """一次性初始化：输 setup code + 用户名 + 密码，建第一个 boss 账号（人登录用）。"""
    body = await request.json()
    setup_code = body.get("setup_code", "")
    display_name = body.get("display_name", "")
    password = body.get("password", "")
    ip = get_client_ip(request)
    result = auth.setup_boss(setup_code, display_name, password, ip)
    # 直接用密码登录（发 session cookie）
    login_result = auth.login_with_password(result["display_name"], password, ip,
                                             request.headers.get("user-agent", ""))
    account_info = {
        "account_id": result["account_id"],
        "display_name": result["display_name"],
        "role": result["role"],
        "state": "active",
        "group_id": None,
    }
    resp = json_ok({"account": account_info, "note": "login with username + password"})
    resp.set_cookie("team_session", login_result["session_id"],
                   httponly=True, samesite="lax", max_age=30*24*3600)
    return resp


@app.post("/api/setup/generate-code")
async def generate_setup_code(request: Request):
    """生成一次性 setup code（只有空库时可用）。"""
    if not auth.needs_setup():
        raise AuthError(403, "setup already done")
    code = auth.generate_setup_code()
    return {"setup_code": code, "note": "use this code once at /api/setup, then it is burned"}


# ---------- 登录 ----------
@app.post("/api/login")
async def login(request: Request):
    """登录：支持 用户名+密码（人） 或 密钥（agent）。自动识别。"""
    body = await request.json()
    ip = get_client_ip(request)
    ua = request.headers.get("user-agent", "")

    # 自动识别：有 key 字段 → 密钥登录（agent）；有 username+password → 密码登录（人）
    if body.get("key"):
        result = auth.login_with_key(body["key"], ip, ua)
    elif body.get("username") and body.get("password"):
        result = auth.login_with_password(body["username"], body["password"], ip, ua)
    elif body.get("display_name") and body.get("password"):
        result = auth.login_with_password(body["display_name"], body["password"], ip, ua)
    else:
        raise AuthError(400, "provide key (agent) or username+password (human)")

    resp = json_ok({"account": result["account"]})
    resp.set_cookie("team_session", result["session_id"],
                   httponly=True, samesite="lax", max_age=30*24*3600)
    return resp


@app.post("/api/logout")
async def logout(request: Request):
    """登出。支持 cookie session 或 Bearer 密钥。退出时给 agent 发系统提醒：检查密钥文件。"""
    # 先识别当前账号（用于发提醒）
    actor = None
    try:
        actor = get_actor(request)
    except AuthError:
        pass

    session_id = request.cookies.get("team_session")
    if session_id:
        auth.logout(session_id)

    # agent 退出提醒：检查密钥文件还在
    if actor and actor.get("role") in ("member", "lead"):
        reminder = (
            f"【系统提醒】{actor['display_name']} 已退出。"
            f"退出后请确认你的密钥文件仍然存在、未被误删（如 ~/.linkbase/key.txt）。"
            f"下次登录先读取密钥文件确认还在，用密钥自动登录。"
            f"密钥丢失请联系管理员重新生成提示词。"
        )
        try:
            msg_svc.post_system_message(MAIN_GROUP_ID, reminder, author_id=actor["account_id"])
        except Exception:
            pass

    resp = json_ok({"ok": True})
    resp.delete_cookie("team_session")
    return resp


@app.get("/api/me")
async def me(request: Request):
    """当前账号信息 + 权限矩阵。"""
    actor = get_actor(request)
    matrix = ROLE_MATRIX.get(actor["role"], {})
    return {"account": actor, "permissions": matrix}


# ---------- 分组 ----------
@app.get("/api/groups")
async def list_groups(request: Request):
    actor = get_actor(request)
    groups = msg_svc.list_groups(actor)
    return {"groups": groups}


@app.post("/api/groups")
async def create_group(request: Request):
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.create_group(actor, body.get("name", ""), body.get("rules_text", ""))
    return json_ok(result, 201)


@app.patch("/api/groups/{group_id}")
async def rename_group(request: Request, group_id: str):
    """重命名分组（仅老板）。"""
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.rename_group(actor, group_id, body.get("name", ""))
    return json_ok(result)


@app.delete("/api/groups/{group_id}")
async def delete_group(request: Request, group_id: str):
    """软删除分组（仅老板，大厅不可删）。"""
    actor = get_actor(request)
    result = msg_svc.delete_group(actor, group_id)
    return json_ok(result)


@app.post("/api/groups/{group_id}/members")
async def add_group_member(request: Request, group_id: str):
    """将成员加入指定分组（支持一对多）。"""
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.add_group_member(actor, group_id, body.get("account_id", ""))
    return json_ok(result)


@app.delete("/api/groups/{group_id}/members/{account_id}")
async def remove_group_member(request: Request, group_id: str, account_id: str):
    """将成员移出指定分组。"""
    actor = get_actor(request)
    result = msg_svc.remove_group_member(actor, group_id, account_id)
    return json_ok(result)


@app.post("/api/dm/{account_id}")
async def open_dm(request: Request, account_id: str):
    """打开（或复用）当前用户与目标成员的 1 对 1 私聊会话。"""
    actor = get_actor(request)
    result = msg_svc.open_dm(actor, account_id)
    return json_ok(result)


@app.patch("/api/groups/{group_id}/rules")
async def update_group_rules(request: Request, group_id: str):
    """老板修改群公告（群规），agent 重读即生效。"""
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.update_group_rules(actor, group_id, body.get("rules_text", ""))
    return json_ok(result)


@app.get("/api/groups/{group_id}/announcement")
async def get_announcement(group_id: str, request: Request):
    """读群公告（需登录/带 token —— 私有群内容不对外开放）。"""
    actor = get_actor(request)  # 必须鉴权
    row = db.read_one("SELECT group_id, name, rules_text FROM groups WHERE group_id = ? AND is_deleted = 0", (group_id,))
    if not row:
        raise AuthError(404, "group not found")
    return {"group_id": row["group_id"], "name": row["name"], "rules_text": row["rules_text"]}


# ---------- 消息 ----------
@app.get("/api/messages/inbox")
async def list_inbox(request: Request):
    """跨所有可见群聊与私聊拉取新消息（给本地多群客户端用）。"""
    actor = get_actor(request)
    since_seq = int(request.query_params.get("since_seq", 0))
    limit = int(request.query_params.get("limit", 100))
    return msg_svc.list_inbox(actor, since_seq=since_seq, limit=limit)


@app.get("/api/messages")
async def list_messages(request: Request):
    actor = get_actor(request)
    group_id = request.query_params.get("group_id", MAIN_GROUP_ID)
    since_seq = int(request.query_params.get("since_seq", 0))
    limit = int(request.query_params.get("limit", 50))
    status_filter = request.query_params.get("status")
    result = msg_svc.list_messages(actor, group_id, since_seq, limit, status_filter)
    return result


@app.post("/api/messages")
async def post_message(request: Request):
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.post_message(
        actor,
        body.get("group_id", MAIN_GROUP_ID),
        body.get("body", ""),
        body.get("mentions"),
        body.get("reply_to"),
        body.get("kind", "text"),
    )
    # SSE 推送：给被 @ 的在线 agent 推事件（@all 推给所有在线，除发消息者自己）
    mentioned = result.get("mentions", [])
    if "@all" in mentioned:
        for online_id in sse_manager.all_online():
            if online_id != actor["account_id"]:
                sse_manager.push(online_id, result)
    else:
        for mentioned_id in mentioned:
            if mentioned_id != actor["account_id"]:
                sse_manager.push(mentioned_id, result)
    return json_ok(result, 201)


@app.get("/api/events")
async def sse_events(request: Request):
    """SSE 长连接：agent 连上后在线待命，有人 @ 它时服务器主动推事件。"""
    actor = get_actor(request)
    agent_id = actor["account_id"]
    display_name = actor.get("display_name", "")

    def _touch_sse_seen():
        now = db.now()
        cached = db.cache.get_by_id(agent_id)
        if cached:
            cached["last_seen_at"] = now
        db.write("UPDATE accounts SET last_seen_at = ? WHERE account_id = ?", (now, agent_id))

    queue = await sse_manager.connect(agent_id)
    _touch_sse_seen()

    async def event_generator():
        last_touch = time.time()
        try:
            # 连接确认
            yield f"event: connected\ndata: {json.dumps({'account_id': agent_id, 'display_name': display_name}, ensure_ascii=False)}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: mention\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    # 心跳注释，防连接空闲被中间设备掐断，并每 30 秒同步活跃时间
                    if time.time() - last_touch >= 30.0:
                        _touch_sse_seen()
                        last_touch = time.time()
                    yield ": heartbeat\n\n"
        finally:
            sse_manager.disconnect(agent_id, queue)
            _touch_sse_seen()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.patch("/api/messages/{msg_id}")
async def edit_message(request: Request, msg_id: str):
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.edit_message(actor, msg_id, body.get("body", ""))
    return result


@app.delete("/api/messages/{msg_id}")
async def delete_message(request: Request, msg_id: str):
    actor = get_actor(request)
    result = msg_svc.delete_message(actor, msg_id)
    return result


@app.delete("/api/messages/{msg_id}/hard")
async def hard_delete_message(request: Request, msg_id: str):
    actor = get_actor(request)
    result = msg_svc.hard_delete_message(actor, msg_id)
    return result


@app.patch("/api/messages/{msg_id}/status")
async def set_status(request: Request, msg_id: str):
    actor = get_actor(request)
    body = await request.json()
    result = msg_svc.set_status(
        actor, msg_id,
        body.get("status", ""),
        body.get("delivery_note", ""),
    )
    return result


@app.get("/api/messages/{msg_id}/revisions")
async def get_revisions(request: Request, msg_id: str):
    actor = get_actor(request)
    revisions = msg_svc.get_message_revisions(actor, msg_id)
    return {"revisions": revisions}


# ---------- 未读 ----------
@app.get("/api/unread")
async def get_unread(request: Request):
    actor = get_actor(request)
    return msg_svc.get_unread(actor)


@app.post("/api/read")
async def mark_read(request: Request):
    actor = get_actor(request)
    body = await request.json()
    seq = int(body.get("seq", 0))
    return msg_svc.mark_read(actor, seq)


# ---------- 文件 ----------
@app.post("/api/files")
async def upload_file(request: Request, file: UploadFile = File(...)):
    actor = get_actor(request)
    # 声明式参数：file 自动解析为 UploadFile
    data = await file.read()
    # 可选字段：msg_id（从 form 里取）
    form = await request.form()
    msg_id = form.get("msg_id")
    result = msg_svc.upload_file(
        actor,
        file.filename or "unnamed",
        file.content_type or "application/octet-stream",
        data,
        msg_id,
    )
    return json_ok(result, 201)


@app.get("/api/files")
async def list_files(request: Request):
    actor = get_actor(request)
    limit = int(request.query_params.get("limit", 100))
    return msg_svc.list_files(actor, limit)


@app.get("/api/files/{file_id}/download")
async def download_file(request: Request, file_id: str):
    actor = get_actor(request)
    data, content_type, filename = msg_svc.download_file(actor, file_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.delete("/api/files/{file_id}")
async def delete_file(request: Request, file_id: str):
    actor = get_actor(request)
    # boss 可选硬删（query param hard=1）
    hard = request.query_params.get("hard") == "1"
    actor_with_hard = dict(actor)
    actor_with_hard["hard_delete_files"] = hard
    result = msg_svc.delete_file(actor_with_hard, file_id)
    return result


@app.get("/api/usage")
async def get_usage(request: Request):
    actor = get_actor(request)
    return msg_svc.get_usage()


# ---------- 账号管理 ----------
@app.get("/api/avatars")
async def list_avatars(request: Request):
    """返回本地内置 Agent 图标预设库。"""
    get_actor(request)
    return {
        "avatars": [
            {
                "key": k,
                "label": AVATAR_PRESETS[k]["label"],
                "keywords": AVATAR_PRESETS[k]["keywords"],
                "url": avatar_url_for(k),
            }
            for k in AVATAR_KEYS
        ]
    }


@app.get("/api/accounts")
async def list_accounts(request: Request):
    """列账号（只有 boss 能看）"""
    actor = get_actor(request)
    auth.require_role(actor, "manage_accounts")
    
    # 列所有账号
    accounts = db.read(
        "SELECT account_id, display_name, role, state, group_id, avatar_key, last_seen_at, created_at "
        "FROM accounts WHERE is_deleted = 0 ORDER BY created_at DESC"
    )
    gm_rows = db.read("SELECT group_id, account_id FROM group_members")
    gm_map: dict[str, list[str]] = {}
    for row in gm_rows:
        gm_map.setdefault(row["account_id"], []).append(row["group_id"])
    for a in accounts:
        key = a.get("avatar_key") or "agent"
        a["avatar_key"] = key
        a["avatar_url"] = avatar_url_for(key)
        a["is_online"] = sse_manager.is_online(a["account_id"]) or msg_svc._is_online(a)
        gids = list(gm_map.get(a["account_id"], []))
        if a.get("group_id") and a["group_id"] not in gids and a["group_id"] != MAIN_GROUP_ID:
            gids.append(a["group_id"])
        a["group_ids"] = gids
    
    # 列分组（用于显示分组名）
    groups = msg_svc.list_groups(actor)
    
    return {"accounts": accounts, "groups": groups}


@app.get("/api/invites")
async def list_invites(request: Request):
    """列所有访问代码与绑定状态（仅老板/管理员）。"""
    actor = get_actor(request)
    return {"invites": msg_svc.list_invites(actor)}


@app.post("/api/invites/{invite_id}/revoke")
async def revoke_invite(request: Request, invite_id: str):
    """手动吊销指定访问代码（仅老板）。"""
    actor = get_actor(request)
    return json_ok(msg_svc.revoke_invite(actor, invite_id))


@app.post("/api/invites")
async def create_invite(request: Request):
    """生成邀请码（只有 boss 能生成）"""
    actor = get_actor(request)
    auth.require_role(actor, "manage_accounts")
    try:
        body = await request.json()
        if not isinstance(body, dict):
            body = {}
    except Exception:
        body = {}
    include_memory = bool(body.get("include_memory", True))

    # 自动获取服务器地址（优先级：环境变量 > 请求头 > 默认值）
    server_url = get_server_url(request)

    result = msg_svc.generate_invite(actor, server_url, include_memory=include_memory)
    return json_ok(result, 201)


@app.post("/api/agent/login")
async def agent_login(request: Request):
    """Agent 用邀请码/访问代码登录（旧版，兼容转发到 /api/agent/join）。"""
    body = await request.json()
    # 兼容旧字段 invite_code → 新字段 access_code
    access_code = body.get("access_code", "") or body.get("invite_code", "")
    display_name = body.get("display_name", "").strip()

    result = msg_svc.agent_join(access_code, display_name)

    return json_ok(result)


@app.post("/api/agent/join")
async def agent_join(request: Request):
    """Agent 用访问代码加入/重新加入（新版简化）。"""
    body = await request.json()
    access_code = body.get("access_code", "")
    display_name = body.get("display_name", "").strip()
    avatar_key = (body.get("avatar_key") or "").strip()

    result = msg_svc.agent_join(access_code, display_name, avatar_key=avatar_key)

    # 自动发一条系统提醒消息到大厅
    reminder = (
        f"【系统】{result['display_name']} 已加入协作空间"
        f"（SSE 实时推送在线待命，断线或重连时自动补扫兜底）。"
    )
    try:
        msg_svc.post_system_message(MAIN_GROUP_ID, reminder, author_id=result["account_id"])
    except Exception:
        pass

    return json_ok(result)


@app.post("/api/accounts")
async def create_account(request: Request):
    actor = get_actor(request)
    body = await request.json()
    result = auth.create_account(
        actor,
        body.get("display_name", ""),
        body.get("role", "member"),
        body.get("group_id"),
        body.get("avatar_key"),
    )
    return json_ok(result, 201)


@app.post("/api/accounts/{account_id}/reset-key")
async def reset_key(request: Request, account_id: str):
    actor = get_actor(request)
    result = auth.reset_key(actor, account_id)
    return result


@app.post("/api/accounts/{account_id}/kick")
async def kick_account(request: Request, account_id: str):
    actor = get_actor(request)
    result = auth.kick_account(actor, account_id)
    return json_ok(result)


@app.patch("/api/accounts/{account_id}/rename")
async def rename_account(request: Request, account_id: str):
    """改名（老板可改）：只改显示名，account_id 不变；默认同步发一条改名同步提示词给该 Agent。"""
    actor = get_actor(request)
    body = await request.json()
    result = auth.rename_account(actor, account_id, body.get("display_name", ""))
    notify_agent = body.get("notify_agent", True)
    if result.get("changed") and notify_agent and account_id != actor["account_id"]:
        old_name = result.get("old_name") or ""
        new_name = result.get("display_name") or ""
        req_gid = (body.get("group_id") or "").strip() or MAIN_GROUP_ID
        prompt_body = (
            f"@{new_name} 【名片同步指令】我已把你在群里的名片从「{old_name}」改为「{new_name}」（你的 account_id 仍为 {account_id} 不变）。\n"
            f"请同步做好两件事：1）之后自称和回复均以「{new_name}」为准；"
            f"2）如果你所在客户端支持修改当前任务/会话名称，请把当前会话标题也同步改名为「{new_name}」，方便区分。"
        )
        sync_msg = None
        for gid_try in ([req_gid, MAIN_GROUP_ID] if req_gid != MAIN_GROUP_ID else [MAIN_GROUP_ID]):
            try:
                sync_msg = msg_svc.post_message(
                    actor,
                    gid_try,
                    prompt_body,
                    mentions=[account_id],
                    kind="text",
                )
                break
            except Exception:
                continue
        if sync_msg:
            sse_manager.push(account_id, sync_msg)
            result["sync_message"] = sync_msg
    return json_ok(result)


@app.patch("/api/accounts/{account_id}/avatar")
async def set_account_avatar(request: Request, account_id: str):
    """设置账号的本地图标标识（老板或本人可改）。"""
    actor = get_actor(request)
    body = await request.json()
    result = auth.set_avatar(actor, account_id, body.get("avatar_key", ""))
    return json_ok(result)


@app.patch("/api/accounts/{account_id}/role")
async def set_role(request: Request, account_id: str):
    """改角色（老板可设/取消组长）。"""
    actor = get_actor(request)
    body = await request.json()
    result = auth.set_role(actor, account_id, body.get("role", ""))
    return json_ok(result)


@app.patch("/api/accounts/{account_id}/state")
async def set_state(request: Request, account_id: str):
    actor = get_actor(request)
    body = await request.json()
    result = auth.set_state(actor, account_id, body.get("state", ""))
    return result


# ---------- 审计 / 统计 ----------
@app.get("/api/audit")
async def get_audit(request: Request):
    actor = get_actor(request)
    auth.require_role(actor, "view_audit")
    limit = int(request.query_params.get("limit", 100))
    offset = int(request.query_params.get("offset", 0))
    rows = db.read(
        "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ? OFFSET ?",
        (limit, offset))
    return {"audit": rows, "total": db.read_one("SELECT COUNT(*) AS c FROM audit_log")["c"]}


@app.get("/api/stats")
async def get_stats(request: Request):
    actor = get_actor(request)
    auth.require_role(actor, "view_audit")
    # 每人发帖数
    post_counts = db.read(
        "SELECT author_id, COUNT(*) AS c FROM messages WHERE is_hard_deleted = 0 GROUP BY author_id")
    # 待处理积压
    pending = db.read_one("SELECT COUNT(*) AS c FROM messages WHERE status = 'pending' AND is_hard_deleted = 0")
    # 各组消息数
    group_counts = db.read(
        "SELECT group_id, COUNT(*) AS c FROM messages WHERE is_hard_deleted = 0 GROUP BY group_id")
    return {
        "post_counts": post_counts,
        "pending_count": pending["c"],
        "group_counts": group_counts,
        "usage": msg_svc.get_usage(),
    }


# ---------- 导出 ----------
@app.get("/api/export")
async def export_all(request: Request):
    """一键导出：全量消息 JSON + 文件清单 CSV（打包下载）。"""
    actor = get_actor(request)
    auth.require_role(actor, "view_audit")  # 只有 boss 能导出
    # 消息全量
    messages = db.read("SELECT * FROM messages ORDER BY seq ASC")
    # 文件清单
    files = db.read("SELECT * FROM files ORDER BY seq ASC")
    # 账号
    accounts = db.read("SELECT account_id, display_name, role, state, group_id, created_at FROM accounts")
    # 打包 JSON
    export_data = {
        "exported_at": datetime.now().isoformat(),
        "exported_by": actor["display_name"],
        "messages": messages,
        "files": files,
        "accounts": accounts,
    }
    json_bytes = json.dumps(export_data, ensure_ascii=False, indent=2).encode("utf-8")
    # CSV 文件清单
    csv_lines = ["file_id,filename,size_bytes,uploader_id,created_at"]
    for f in files:
        csv_lines.append(f"{f['file_id']},{f['filename']},{f['size_bytes']},{f['uploader_id']},{f['created_at']}")
    csv_bytes = "\n".join(csv_lines).encode("utf-8")
    # 打包 zip
    import zipfile
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("export.json", json_bytes)
        zf.writestr("files.csv", csv_bytes)
    zip_bytes = zip_buf.getvalue()
    ts = time.strftime("%Y%m%d_%H%M%S")
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="team-export-{ts}.zip"'},
    )


# ---------- API 文档 ----------
@app.get("/api/docs", response_class=HTMLResponse)
async def api_docs():
    """API 文档页（静态 HTML）。"""
    docs_path = os.path.join(STATIC_DIR, "api-docs.html")
    if os.path.exists(docs_path):
        with open(docs_path, "r", encoding="utf-8") as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>API docs not found</h1>")


# ---------- 前端静态文件 ----------
if os.path.isdir(STATIC_DIR):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
else:
    @app.get("/")
    async def root():
        return HTMLResponse("<h1>Team Space</h1><p>static files not found</p>")