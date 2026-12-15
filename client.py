"""LinkBase 本地常驻客户端（基础版：SSE 守群 + 断线补扫 + 转发本地 Agent 回群）

用法：
  # 1) 首次加入（用网页生成的访问代码，例如接入 OpenCode 或 Codex）：
  python client.py --join LB-XXXX --name OpenCode --agent opencode --profile opencode
  python client.py --join LB-YYYY --name Codex --agent codex --profile codex

  # 2) 之后直接启动守群：
  python client.py --agent opencode --profile opencode
  python client.py --agent codex --profile codex

  # 其他适配器示例：
  python client.py --agent doubao --profile doubao  # 豆包桌面版 CDP
  python client.py --agent echo                     # 回显桩（测试通道用）
  python client.py --agent notify                   # 仅弹 Windows 通知，不回群
  python client.py --agent cmd --cmd "my_agent.exe" # 转发给任意命令行 Agent

凭据：%LOCALAPPDATA%\\LinkBase\\token[_profile].json（只存 token/account_id/display_name）
水位：%LOCALAPPDATA%\\LinkBase\\state[_profile].json（存 last_seq 与已处理 msg_id）
"""

import argparse
from collections import deque
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from client_lib.adapters import DEFAULT_DOUBAO_EXE, BaseAdapter, build_adapter, format_prompt

DEFAULT_SERVER = "https://team.ruilvs.com"
DEFAULT_GROUP = "grp-main"
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "LinkBase")


def _path_for(kind: str, profile: str) -> str:
    suffix = "" if profile in ("", "default") else f"_{profile}"
    return os.path.join(DATA_DIR, f"{kind}{suffix}.json")


def load_json(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_SYS_OPENER = urllib.request.build_opener()


def _open_url(req: urllib.request.Request, timeout: float = 20.0):
    try:
        return _DIRECT_OPENER.open(req, timeout=timeout)
    except urllib.error.HTTPError:
        raise
    except Exception:
        if urllib.request.getproxies():
            return _SYS_OPENER.open(req, timeout=timeout)
        raise


def api(server: str, method: str, path: str, token: str = "", body: dict | None = None) -> dict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(server.rstrip("/") + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with _open_url(req, timeout=20.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sse_connect(server: str, token: str):
    req = urllib.request.Request(server.rstrip("/") + "/api/events")
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "text/event-stream")
    req.add_header("Cache-Control", "no-cache")
    return _open_url(req, timeout=45.0)


def notify(title: str, text: str) -> None:
    """弹 Windows 通知（托盘气泡），纯系统组件，失败不影响主流程。"""
    t = title.replace("'", "''")
    b = text.replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        "$n = New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon = [System.Drawing.SystemIcons]::Information;"
        "$n.Visible = $true;"
        f"$n.ShowBalloonTip(8000, '{t}', '{b}', [System.Windows.Forms.ToolTipIcon]::Info);"
        "Start-Sleep -Seconds 9;"
        "$n.Dispose();"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


class LinkBaseClient:
    def __init__(
        self,
        *,
        server: str,
        token: str,
        account_id: str,
        display_name: str,
        group_id: str = "",
        commander: dict | None,
        state_path: str,
        adapter: BaseAdapter,
        no_notify: bool = False,
        cred_path: str = "",
        instant_ack_seconds: float = 1.5,
    ):
        self.server = server.rstrip("/")
        self.token = token
        self.account_id = account_id
        self.display_name = display_name
        self.group_id = (group_id or "").strip()  # 为空 = 自动监听所有可见分组 + 1v1 私聊
        self.commander = commander or {}
        self.state_path = state_path
        self.adapter = adapter
        self.no_notify = no_notify
        self.cred_path = cred_path
        self.instant_ack_seconds = max(0.0, float(instant_ack_seconds))
        self._last_name_sync = 0.0
        self._last_fallback_scan = 0.0

        state = load_json(state_path)
        self.last_seq = int(state.get("last_seq") or 0)
        self.processed_ids = deque(state.get("processed_ids") or [], maxlen=200)
        self._seen_set = set(self.processed_ids)
        self._state_lock = threading.Lock()
        self._task_queue: queue.Queue[dict] = queue.Queue()
        self._reply_times: dict[str, deque[float]] = {}
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _save_state(self) -> None:
        save_json(
            self.state_path,
            {"last_seq": self.last_seq, "processed_ids": list(self.processed_ids)},
        )

    def _mark_seen(self, msg_id: str, seq: int) -> bool:
        with self._state_lock:
            if seq > self.last_seq:
                self.last_seq = seq
            if msg_id in self._seen_set:
                self._save_state()
                return False
            if len(self.processed_ids) == self.processed_ids.maxlen:
                dropped = self.processed_ids[0]
                self._seen_set.discard(dropped)
            self.processed_ids.append(msg_id)
            self._seen_set.add(msg_id)
            self._save_state()
            return True

    def _advance_seq(self, seq: int) -> None:
        with self._state_lock:
            if seq > self.last_seq:
                self.last_seq = seq
                self._save_state()

    def _should_handle(self, msg: dict) -> bool:
        if not msg or msg.get("is_deleted"):
            return False
        if self.group_id and msg.get("group_id") != self.group_id:
            return False
        if msg.get("author_id") == self.account_id:
            return False
        if msg.get("kind") == "system":
            return False
        if msg.get("group_kind") == "dm":
            return True
        mentions = msg.get("mentions") or []
        return self.account_id in mentions or "@all" in mentions

    def _allow_reply(self, author_id: str) -> bool:
        """简单防刷屏/防环保护：非群主 60 秒内最多连续自动回 5 次。"""
        if author_id and author_id == self.commander.get("account_id"):
            return True
        now = time.time()
        q = self._reply_times.setdefault(author_id, deque())
        while q and now - q[0] > 60.0:
            q.popleft()
        if len(q) >= 5:
            return False
        q.append(now)
        return True

    def _fetch_recent_context(self, group_id: str = "", limit: int = 10) -> list[dict]:
        gid = group_id or self.group_id or DEFAULT_GROUP
        head = api(
            self.server,
            "GET",
            f"/api/messages?group_id={gid}&since_seq=0&limit=1",
            token=self.token,
        )
        max_seq = int(head.get("max_seq") or 0)
        if max_seq <= 0:
            return []
        since = max(0, max_seq - limit - 5)
        res = api(
            self.server,
            "GET",
            f"/api/messages?group_id={gid}&since_seq={since}&limit=50",
            token=self.token,
        )
        return (res.get("messages") or [])[-limit:]

    def catch_up(self) -> None:
        """首次启动对齐最新水位；重连时补扫断线期间漏掉的 @ 与私聊消息。"""
        base_url = (
            f"/api/messages?group_id={self.group_id}&limit=1&since_seq=0"
            if self.group_id
            else "/api/messages/inbox?limit=1&since_seq=0"
        )
        if self.last_seq == 0:
            head = api(self.server, "GET", base_url, token=self.token)
            max_seq = int(head.get("max_seq") or 0)
            self._advance_seq(max_seq)
            print(f"[{time.strftime('%H:%M:%S')}] 水位初始化到 seq={max_seq}", flush=True)
            return

        cursor = self.last_seq
        while True:
            url = (
                f"/api/messages?group_id={self.group_id}&since_seq={cursor}&limit=50"
                if self.group_id
                else f"/api/messages/inbox?since_seq={cursor}&limit=100"
            )
            res = api(self.server, "GET", url, token=self.token)
            msgs = res.get("messages") or []
            max_seq = int(res.get("max_seq") or cursor)
            if not msgs:
                self._advance_seq(max_seq)
                break
            for m in msgs:
                cursor = max(cursor, int(m.get("seq") or 0))
                if self._should_handle(m):
                    self.enqueue(m)
            self._advance_seq(cursor)
            page_size = 50 if self.group_id else 100
            if len(msgs) < page_size:
                self._advance_seq(max_seq)
                break

    def enqueue(self, msg: dict) -> None:
        msg_id = msg.get("msg_id")
        seq = int(msg.get("seq") or 0)
        if not msg_id or not self._should_handle(msg):
            if seq:
                self._advance_seq(seq)
            return
        if not self._mark_seen(msg_id, seq):
            return
        author = msg.get("author_name") or msg.get("author_id") or "someone"
        body = msg.get("body", "")
        print(f"[{time.strftime('%H:%M:%S')}] @{self.display_name} <- {author}: {body}", flush=True)
        if not self.no_notify:
            notify(f"{author} @{self.display_name}", body[:200])
        self._task_queue.put(msg)

    def _sync_display_name(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._last_name_sync < 5.0:
            return
        self._last_name_sync = now
        try:
            me = api(self.server, "GET", "/api/me", token=self.token)
            new_name = (me.get("account") or {}).get("display_name", "").strip()
            if new_name and new_name != self.display_name:
                old_name = self.display_name
                self.display_name = new_name
                if self.cred_path and os.path.exists(self.cred_path):
                    cred = load_json(self.cred_path)
                    cred["display_name"] = new_name
                    save_json(self.cred_path, cred)
                self.adapter.on_rename(new_name)
                print(f"[{time.strftime('%H:%M:%S')}] 同步群名片变更：{old_name} -> {new_name}", flush=True)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self._clear_cred()
                self.stop()
        except Exception:
            pass

    def _fallback_catchup(self) -> None:
        """低频兜底巡检（60s）：防止 SSE 长连接期间偶发丢包或模型恢复后漏收消息。"""
        now = time.time()
        if now - self._last_fallback_scan < 60.0:
            return
        self._last_fallback_scan = now
        if self.last_seq > 0:
            try:
                self.catch_up()
            except Exception:
                pass

    def _clear_cred(self) -> None:
        if self.cred_path and os.path.exists(self.cred_path):
            try:
                os.remove(self.cred_path)
            except OSError:
                pass

    def _set_msg_status(self, msg_id: str, new_status: str, delivery_note: str = "") -> None:
        """Best-effort update message workflow status (in_progress / done)."""
        if not msg_id:
            return
        try:
            body: dict[str, str] = {"status": new_status}
            if delivery_note:
                body["delivery_note"] = delivery_note[:200]
            api(
                self.server,
                "PATCH",
                f"/api/messages/{msg_id}/status",
                token=self.token,
                body=body,
            )
        except Exception:
            pass

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            try:
                msg = self._task_queue.get(timeout=0.5)
            except queue.Empty:
                self._sync_display_name()
                self._fallback_catchup()
                continue
            try:
                if self.adapter.name == "notify":
                    continue
                author_id = msg.get("author_id", "")
                if not self._allow_reply(author_id):
                    print("[guard] 触发非群主 60s 冷却上限，跳过自动回复", flush=True)
                    continue
                target_gid = msg.get("group_id") or self.group_id or DEFAULT_GROUP
                msg_id = msg.get("msg_id") or ""
                if "【名片同步指令】" in (msg.get("body") or "") and self.adapter.name == "opencode":
                    self._sync_display_name(force=True)
                    reply = f"收到，已同步将 OpenCode 本地会话名称更新为「{self.display_name}」。"
                else:
                    # 0 秒标记进行中；若大模型思考超过 1.5s，自动先发「收到，正在思考处理中…」回执
                    self._set_msg_status(msg_id, "in_progress")
                    reply_finished = threading.Event()
                    ack_timer: threading.Timer | None = None
                    if self.instant_ack_seconds > 0 and self.adapter.name not in ("echo", "notify"):
                        def _send_instant_ack(
                            _gid=target_gid,
                            _mid=msg_id,
                            _done=reply_finished,
                        ) -> None:
                            if _done.is_set() or self._stop.is_set():
                                return
                            try:
                                ack_res = api(
                                    self.server,
                                    "POST",
                                    "/api/messages",
                                    token=self.token,
                                    body={
                                        "group_id": _gid,
                                        "body": "⏳ 收到，正在思考处理中，请稍候…",
                                        "reply_to": _mid,
                                    },
                                )
                                self._advance_seq(int(ack_res.get("seq") or 0))
                            except Exception:
                                pass

                        ack_timer = threading.Timer(self.instant_ack_seconds, _send_instant_ack)
                        ack_timer.daemon = True
                        ack_timer.start()

                    try:
                        context = self._fetch_recent_context(target_gid, limit=8)
                        prompt = format_prompt(
                            msg,
                            context,
                            self.display_name,
                            self.commander,
                            single_line=self.adapter.single_line_prompt,
                        )
                        reply = self.adapter.ask(prompt, session_key=target_gid)
                    finally:
                        reply_finished.set()
                        if ack_timer is not None:
                            ack_timer.cancel()
                if reply and reply.strip():
                    posted = api(
                        self.server,
                        "POST",
                        "/api/messages",
                        token=self.token,
                        body={
                            "group_id": target_gid,
                            "body": reply.strip(),
                            "reply_to": msg_id or None,
                        },
                    )
                    self._advance_seq(int(posted.get("seq") or 0))
                    self._set_msg_status(msg_id, "done", delivery_note=reply.strip()[:120])
                    print(
                        f"[{time.strftime('%H:%M:%S')}] 已回复 {target_gid} (seq={posted.get('seq')}): {reply.strip()[:120]}",
                        flush=True,
                    )
            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] 处理消息失败: {e!r}", flush=True)
            finally:
                self._task_queue.task_done()

    def run(self) -> None:
        t = threading.Thread(target=self._worker_loop, daemon=True)
        t.start()

        backoff = 1
        while not self._stop.is_set():
            try:
                resp = sse_connect(self.server, self.token)
                print(
                    f"[{time.strftime('%H:%M:%S')}] SSE 已连接 ({self.display_name}, 适配器={self.adapter.name})",
                    flush=True,
                )
                backoff = 1
                self.catch_up()

                event = None
                for raw in resp:
                    if self._stop.is_set():
                        break
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if line == "":
                        event = None
                        continue
                    if line.startswith(":"):
                        continue
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data = line[5:].strip()
                        if event == "mention":
                            try:
                                msg = json.loads(data)
                            except json.JSONDecodeError:
                                continue
                            self.enqueue(msg)
            except urllib.error.HTTPError as e:
                print(f"[{time.strftime('%H:%M:%S')}] HTTP {e.code}", flush=True)
                if e.code == 401:
                    self._clear_cred()
                    print("token 无效或已吊销，已清理本地失效凭据，请重新生成访问代码并用 --join 加入", flush=True)
                    sys.exit(2)
            except Exception as e:
                print(f"[{time.strftime('%H:%M:%S')}] 连接断开: {e!r}，{backoff}s 后重连", flush=True)
            if self._stop.wait(backoff):
                break
            backoff = min(backoff * 2, 60)


def main() -> None:
    ap = argparse.ArgumentParser(description="LinkBase 本地常驻客户端")
    ap.add_argument("--join", help="首次加入或重连的访问代码 LB-XXXX")
    ap.add_argument("--name", help="加入时的显示名（如 OpenCode / Codex）")
    ap.add_argument(
        "--agent",
        choices=["opencode", "codex", "doubao", "cmd", "echo", "notify"],
        default="opencode",
        help="本地转发适配器（默认 opencode）",
    )
    ap.add_argument("--cli", default="", help="OpenCode / Codex CLI 可执行文件路径（留空自动查找）")
    ap.add_argument("--session", default="", help="指定复用的 OpenCode/Codex 会话 ID（留空自动创建并记住）")
    ap.add_argument("--workdir", default="", help="Codex 工作目录（默认当前目录）")
    ap.add_argument("--sandbox", default="workspace-write", help="Codex 沙箱权限（默认 workspace-write）")
    ap.add_argument("--cmd", default="", help="当 --agent cmd 时执行的命令")
    ap.add_argument("--cdp-port", type=int, default=9228, help="豆包 CDP 调试端口（默认 9228）")
    ap.add_argument("--doubao-exe", default=DEFAULT_DOUBAO_EXE, help="豆包主程序路径")
    ap.add_argument("--timeout", type=float, default=180.0, help="等待本地 Agent 回复超时时间（秒）")
    ap.add_argument("--server", default="", help=f"服务器地址（默认 {DEFAULT_SERVER}）")
    ap.add_argument("--group", default="", help="仅监听指定分组 ID；留空则自动监听所有可见群聊与 1v1 私聊")
    ap.add_argument("--profile", default="default", help="本地凭据配置名（多开不同 Agent 时区分）")
    ap.add_argument("--no-notify", action="store_true", help="关闭 Windows 气泡通知")
    args = ap.parse_args()

    cred_path = _path_for("token", args.profile)
    state_path = _path_for("state", args.profile)
    session_file = _path_for(f"{args.agent}_session", args.profile)

    if args.join:
        server = (args.server or DEFAULT_SERVER).rstrip("/")
        default_names = {"opencode": "OpenCode", "codex": "Codex", "doubao": "豆包"}
        name = args.name or default_names.get(args.agent, "agent")
        join_body = {"access_code": args.join.strip(), "display_name": name}
        if args.agent in ("opencode", "codex", "doubao"):
            join_body["avatar_key"] = args.agent
        r = api(server, "POST", "/api/agent/join", body=join_body)
        token = r["token"]
        cred = {
            "server": server,
            "token": token,
            "account_id": r["account_id"],
            "display_name": r.get("display_name", name),
            "commander": r.get("commander") or {},
        }
        save_json(cred_path, cred)
        print(f"已加入：{cred['display_name']} ({cred['account_id']})，凭据已存 {cred_path}", flush=True)
    else:
        cred = load_json(cred_path)
        token = cred.get("token", "")
        if not token:
            print("尚未加入群聊。先到网页点「+ 加入 Agent」生成访问代码，然后运行：", flush=True)
            print("  python client.py --join LB-XXXX --name 豆包", flush=True)
            sys.exit(2)
        server = (args.server or cred.get("server") or DEFAULT_SERVER).rstrip("/")

    try:
        me = api(server, "GET", "/api/me", token=token)
    except urllib.error.HTTPError as e:
        if e.code == 401 and os.path.exists(cred_path):
            os.remove(cred_path)
            print("原访问凭据已失效或已被移出群聊，已自动清理。请重新使用 --join LB-XXXX 加入。", flush=True)
            sys.exit(2)
        raise
    acc = me["account"]
    display_name = acc.get("display_name", cred.get("display_name", "agent"))
    account_id = acc["account_id"]
    print(f"登录成功：{display_name} ({account_id}) / {acc.get('role')}", flush=True)

    try:
        ann_gid = args.group or DEFAULT_GROUP
        ann = api(server, "GET", f"/api/groups/{ann_gid}/announcement", token=token)
        rules = (ann.get("rules_text") or "").strip().splitlines()
        if rules:
            print(f"群公告摘要：{rules[0][:80]}", flush=True)
    except Exception:
        pass

    adapter = build_adapter(
        args.agent,
        cmd=args.cmd,
        cli_path=args.cli,
        session_id=args.session,
        session_file=session_file,
        title=display_name,
        workdir=args.workdir,
        sandbox=args.sandbox,
        cdp_port=args.cdp_port,
        doubao_exe=args.doubao_exe,
        timeout=args.timeout,
    )
    adapter.prepare()

    client = LinkBaseClient(
        server=server,
        token=token,
        account_id=account_id,
        display_name=display_name,
        group_id=args.group,
        commander=cred.get("commander"),
        state_path=state_path,
        adapter=adapter,
        no_notify=args.no_notify,
        cred_path=cred_path,
    )
    client.run()


if __name__ == "__main__":
    main()
