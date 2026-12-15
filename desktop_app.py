"""LinkBase 本地 QQ 风格桌面控制台与多 Agent 桥接管理器（单端口本地应用）"""

from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import base64
import json
import mimetypes
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(ROOT_DIR, "static")
CRED_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "LinkBase")
DEFAULT_SERVER = os.environ.get("LINKBASE_SERVER", "https://team.ruilvs.com")
DEFAULT_LBASE_URL = os.environ.get("LBASE_URL", "http://127.0.0.1:41729")
DEFAULT_PORT = 18787
SESSION_FILE = os.path.join(CRED_DIR, "boss_session.json")
STARTUP_BAT = os.path.join(
    os.environ.get("APPDATA", ""),
    "Microsoft",
    "Windows",
    "Start Menu",
    "Programs",
    "Startup",
    "LinkBaseDesktop.bat",
)

AGENT_CATALOG = [
    {"id": "opencode", "label": "OpenCode", "avatar": "/icons/agents/opencode.svg", "default_name": "OpenCode"},
    {"id": "codex", "label": "Codex", "avatar": "/icons/agents/codex.svg", "default_name": "Codex"},
    {"id": "doubao", "label": "豆包桌面版", "avatar": "/icons/agents/doubao.svg", "default_name": "豆包"},
]


def _pick_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _detect_local_tools() -> dict[str, bool]:
    """探测本地是否安装了 OpenCode / Codex / 豆包。"""
    status = {"opencode": False, "codex": False, "doubao": False}
    try:
        from client_lib.adapters import find_opencode_cli, find_codex_cli, DEFAULT_DOUBAO_EXE
        try:
            find_opencode_cli()
            status["opencode"] = True
        except Exception:
            pass
        try:
            find_codex_cli()
            status["codex"] = True
        except Exception:
            pass
        status["doubao"] = os.path.exists(DEFAULT_DOUBAO_EXE)
    except Exception:
        pass
    return status


class BridgeManager:
    """管理本地 client.py 子进程与输出日志。"""

    def __init__(self, server_url: str):
        self.server_url = server_url.rstrip("/")
        self._lock = threading.Lock()
        self._procs: dict[str, dict] = {}

    def _has_cred(self, profile: str) -> dict | None:
        path = os.path.join(CRED_DIR, f"token_{profile}.json" if profile != "default" else "token.json")
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    def _read_stream(self, agent_id: str, proc: subprocess.Popen) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            text = line.rstrip("\r\n")
            with self._lock:
                entry = self._procs.get(agent_id)
                if entry is not None:
                    entry["logs"].append(text)
        rc = proc.wait()
        with self._lock:
            entry = self._procs.get(agent_id)
            if entry is not None and entry.get("proc") is proc:
                entry["logs"].append(f"[已退出 code={rc}]")

    def start(self, agent_id: str, access_code: str = "", display_name: str = "") -> dict:
        item = next((a for a in AGENT_CATALOG if a["id"] == agent_id), None)
        if not item:
            raise ValueError(f"不支持的本地桥接类型：{agent_id}")
        profile = agent_id

        with self._lock:
            existing = self._procs.get(agent_id)
            if existing and existing["proc"].poll() is None:
                return {"ok": True, "already_running": True, "pid": existing["proc"].pid}

        cred = self._has_cred(profile)
        if not cred and not access_code.strip():
            raise ValueError(f"{item['label']} 尚未绑定访问代码，请先填入 LB-XXXX 访问代码")

        cmd = [
            sys.executable,
            "-u",
            os.path.join(ROOT_DIR, "client.py"),
            "--agent",
            agent_id,
            "--profile",
            profile,
            "--server",
            self.server_url,
        ]
        if access_code.strip():
            cmd += ["--join", access_code.strip(), "--name", (display_name or item["default_name"]).strip()]

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            cmd,
            cwd=ROOT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        logs: deque[str] = deque(maxlen=80)
        logs.append(f"[{time.strftime('%H:%M:%S')}] 启动 {item['label']} 桥接进程 (PID={proc.pid})...")
        with self._lock:
            self._procs[agent_id] = {"proc": proc, "logs": logs, "started_at": time.time()}
        threading.Thread(target=self._read_stream, args=(agent_id, proc), daemon=True).start()
        return {"ok": True, "pid": proc.pid}

    def stop(self, agent_id: str) -> dict:
        with self._lock:
            entry = self._procs.get(agent_id)
            if not entry:
                return {"ok": True, "was_running": False}
            proc = entry["proc"]
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        with self._lock:
            if agent_id in self._procs:
                self._procs[agent_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] 已手动停止")
        return {"ok": True, "was_running": True}

    def stop_all(self) -> None:
        for a in list(self._procs.keys()):
            try:
                self.stop(a)
            except Exception:
                pass

    def status_list(self) -> list[dict]:
        detected = _detect_local_tools()
        out = []
        with self._lock:
            for item in AGENT_CATALOG:
                aid = item["id"]
                entry = self._procs.get(aid)
                running = bool(entry and entry["proc"].poll() is None)
                cred = self._has_cred(aid)
                out.append({
                    "id": aid,
                    "label": item["label"],
                    "avatar": item["avatar"],
                    "default_name": item["default_name"],
                    "tool_installed": bool(detected.get(aid)),
                    "joined": bool(cred and cred.get("token")),
                    "bound_name": (cred or {}).get("display_name", ""),
                    "account_id": (cred or {}).get("account_id", ""),
                    "running": running,
                    "pid": entry["proc"].pid if running else None,
                    "logs": list(entry["logs"])[-15:] if entry else [],
                })
        return out


def _check_lbase(lbase_url: str) -> bool:
    try:
        req = urllib.request.Request(f"{lbase_url.rstrip('/')}/api/health")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _list_opencode_sessions(limit: int = 30) -> list[dict]:
    """读取本机 OpenCode 桌面端顶层会话列表（对应左侧栏会话标题）。"""
    try:
        from client_lib.adapters import find_opencode_cli
        cli = find_opencode_cli()
        proc = subprocess.run(
            [cli, "api", "get", "/api/session", "--param", f"limit={limit}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0:
            return []
        for line in reversed((proc.stdout or "").splitlines()):
            line = line.strip()
            if line.startswith("{"):
                data = json.loads(line).get("data") or []
                top = [
                    {
                        "id": s["id"],
                        "title": s.get("title") or s["id"],
                        "updated": (s.get("time") or {}).get("updated") or 0,
                        "directory": ((s.get("location") or {}).get("directory") or ""),
                    }
                    for s in data
                    if not s.get("parentID") and s.get("id")
                ]
                top.sort(key=lambda x: x["updated"], reverse=True)
                return top
    except Exception:
        pass
    return []


def _opencode_session_path() -> str:
    return os.path.join(CRED_DIR, "opencode_session_opencode.json")


def _get_opencode_bindings() -> dict[str, str]:
    try:
        from client_lib.adapters import _load_session_map
        return _load_session_map(_opencode_session_path())
    except Exception:
        return {}


def _set_opencode_binding(group_key: str, session_id: str) -> dict[str, str]:
    from client_lib.adapters import _save_session_id, _load_session_map
    path = _opencode_session_path()
    _save_session_id(path, (session_id or "").strip(), (group_key or "grp-main").strip())
    return _load_session_map(path)


def _rename_opencode_session(session_id: str, title: str) -> dict:
    from client_lib.adapters import find_opencode_cli
    sid = (session_id or "").strip()
    new_title = (title or "").strip()
    if not sid or not new_title:
        raise ValueError("session_id 与 title 均不能为空")
    cli = find_opencode_cli()
    proc = subprocess.run(
        [cli, "api", "patch", f"/api/session/{sid}", "--data", json.dumps({"title": new_title}, ensure_ascii=False)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "rename failed")[:200])
    return {"session_id": sid, "title": new_title}


def _create_opencode_session(title: str, group_key: str = "grp-main") -> dict:
    from client_lib.adapters import find_opencode_cli
    new_title = (title or "").strip() or "LinkBase 1"
    cli = find_opencode_cli()
    proc = subprocess.run(
        [cli, "api", "post", "/api/session", "--data", json.dumps({"title": new_title}, ensure_ascii=False)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=8,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "create failed")[:200])
    sid = ""
    for line in reversed((proc.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            sid = ((json.loads(line).get("data") or {}).get("id")) or ""
            break
    if not sid:
        raise RuntimeError("OpenCode 未返回新会话 ID")
    _set_opencode_binding(group_key or "grp-main", sid)
    return {"session_id": sid, "title": new_title, "group_key": group_key or "grp-main"}


def _archive_to_lbase(lbase_url: str, title: str, body: str) -> dict:
    payload = json.dumps(
        {
            "project": "linkbase",
            "kind": "memory",
            "title": title.strip(),
            "body": body.strip(),
            "agent": "LinkBaseDesktop",
            "uid": os.environ.get("USERNAME", "Administrator"),
            "sessionId": f"lb-desktop-{int(time.time())}",
            "evidence": "tested",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{lbase_url.rstrip('/')}/api/write",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


class SessionStore:
    """持久化本机老板登录态，重启桌面端后免重复输入密码。"""

    def __init__(self, path: str = SESSION_FILE, server_url: str = DEFAULT_SERVER):
        self.path = path
        self.server_url = server_url.rstrip("/")
        self._lock = threading.Lock()
        self._data: dict = {}
        self._load()

    def _load(self) -> None:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                if isinstance(d, dict) and d.get("server") == self.server_url:
                    self._data = d
            except Exception:
                self._data = {}

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def get_cookie(self) -> str:
        with self._lock:
            return self._data.get("cookie") or ""

    def get_account_id(self) -> str:
        with self._lock:
            return self._data.get("account_id") or ""

    def save_login(self, cookie_pair: str, account_id: str = "", display_name: str = "") -> None:
        if not cookie_pair or "=" not in cookie_pair:
            return
        with self._lock:
            self._data = {
                "server": self.server_url,
                "cookie": cookie_pair,
                "account_id": account_id or self._data.get("account_id", ""),
                "display_name": display_name or self._data.get("display_name", ""),
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime()),
            }
            self._save()

    def update_account(self, account_id: str, display_name: str = "") -> None:
        with self._lock:
            if not self._data.get("cookie"):
                return
            self._data["account_id"] = account_id
            if display_name:
                self._data["display_name"] = display_name
            self._save()

    def clear(self) -> None:
        with self._lock:
            self._data = {}
            try:
                if os.path.exists(self.path):
                    os.remove(self.path)
            except OSError:
                pass


class TrayHost:
    """Windows 原生系统托盘图标 + 气泡弹窗 + 右键菜单（零第三方依赖）。"""

    def __init__(self, on_open, on_quit):
        self.on_open = on_open
        self.on_quit = on_quit
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._stopped = False

    def start(self) -> None:
        if os.name != "nt":
            return
        ps_script = r"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bmp = New-Object System.Drawing.Bitmap(32, 32)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = 'AntiAlias'
$g.Clear([System.Drawing.Color]::FromArgb(22, 119, 255))
$font = New-Object System.Drawing.Font('Segoe UI', 15, [System.Drawing.FontStyle]::Bold)
$brush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::White)
$g.DrawString('L', $font, $brush, 6, 3)
$g.Dispose()
$icon = [System.Drawing.Icon]::FromHandle($bmp.GetHicon())

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = $icon
$notify.Text = 'LinkBase 桌面控制台'
$notify.Visible = $true

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$itemOpen = $menu.Items.Add('打开 LinkBase 主窗口')
$itemOpen.Add_Click({ [Console]::Out.WriteLine('OPEN'); [Console]::Out.Flush() })
$itemExit = $menu.Items.Add('退出 LinkBase 桌面端')
$itemExit.Add_Click({
  [Console]::Out.WriteLine('EXIT'); [Console]::Out.Flush()
  $notify.Visible = $false
  [System.Windows.Forms.Application]::Exit()
})
$notify.ContextMenuStrip = $menu
$notify.Add_DoubleClick({ [Console]::Out.WriteLine('OPEN'); [Console]::Out.Flush() })

$reader = [System.Threading.ThreadStart]{
  while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line -or $line -eq 'QUIT') {
      $notify.Visible = $false
      [System.Windows.Forms.Application]::Exit()
      break
    }
    if ($line.StartsWith('BALLOON|')) {
      $parts = $line.Split('|', 3)
      if ($parts.Length -eq 3) {
        $t = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($parts[1]))
        $b = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($parts[2]))
        $notify.ShowBalloonTip(6000, $t, $b, [System.Windows.Forms.ToolTipIcon]::Info)
      }
    }
  }
}
$th = New-Object System.Threading.Thread($reader)
$th.IsBackground = $true
$th.Start()
[System.Windows.Forms.Application]::Run()
"""
        try:
            b64 = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
            self._proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-STA", "-WindowStyle", "Hidden", "-EncodedCommand", b64],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            threading.Thread(target=self._read_events, daemon=True).start()
        except Exception:
            self._proc = None

    def _read_events(self) -> None:
        proc = self._proc
        if not proc or not proc.stdout:
            return
        for line in proc.stdout:
            ev = line.strip()
            if ev == "OPEN":
                threading.Thread(target=self.on_open, daemon=True).start()
            elif ev == "EXIT":
                threading.Thread(target=self.on_quit, daemon=True).start()
                break

    def notify(self, title: str, body: str) -> None:
        with self._lock:
            proc = self._proc
            if self._stopped or not proc or proc.poll() is not None or not proc.stdin:
                return
            t_b64 = base64.b64encode((title or "LinkBase")[:60].encode("utf-8")).decode("ascii")
            b_b64 = base64.b64encode((body or "")[:180].encode("utf-8")).decode("ascii")
            try:
                proc.stdin.write(f"BALLOON|{t_b64}|{b_b64}\n")
                proc.stdin.flush()
            except Exception:
                pass

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            proc = self._proc
            if proc and proc.poll() is None:
                try:
                    if proc.stdin:
                        proc.stdin.write("QUIT\n")
                        proc.stdin.flush()
                except Exception:
                    pass
                try:
                    proc.terminate()
                except Exception:
                    pass


def _is_autostart_enabled(bat_path: str = STARTUP_BAT) -> bool:
    return bool(bat_path and os.path.exists(bat_path))


def _set_autostart(enabled: bool, bat_path: str = STARTUP_BAT) -> bool:
    if not bat_path:
        return False
    if enabled:
        os.makedirs(os.path.dirname(bat_path), exist_ok=True)
        content = (
            "@echo off\r\n"
            f'cd /d "{ROOT_DIR}"\r\n'
            f'start "" /min "{sys.executable}" desktop_app.py --tray-only\r\n'
        )
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    if os.path.exists(bat_path):
        os.remove(bat_path)
    return False


class InboxWatcher:
    """后台监听新回复并在桌面右下角弹系统气泡通知。"""

    def __init__(self, server_url: str, session_store: SessionStore, tray: TrayHost):
        self.server_url = server_url.rstrip("/")
        self.session_store = session_store
        self.tray = tray
        self._stop = threading.Event()
        self._last_seq = 0
        self._initialized = False

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(3.5):
            cookie = self.session_store.get_cookie()
            if not cookie:
                self._initialized = False
                continue
            try:
                url = f"{self.server_url}/api/messages/inbox?since_seq={self._last_seq}&limit=20"
                req = urllib.request.Request(url, headers={"Cookie": cookie})
                with _open_upstream(req, timeout=8.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                max_seq = int(data.get("max_seq") or 0)
                if not self._initialized:
                    self._last_seq = max_seq
                    self._initialized = True
                    continue
                my_id = self.session_store.get_account_id()
                for m in data.get("messages") or []:
                    seq = int(m.get("seq") or 0)
                    if seq > self._last_seq:
                        self._last_seq = seq
                    if m.get("is_deleted") or m.get("kind") == "system":
                        continue
                    if my_id and m.get("author_id") == my_id:
                        continue
                    who = m.get("author_name") or "成员"
                    prefix = "[私聊] " if m.get("group_kind") == "dm" else ""
                    preview = "[图片/文件]" if m.get("kind") == "file" else (m.get("body") or "")
                    self.tray.notify(f"{prefix}{who}", preview)
                if max_seq > self._last_seq:
                    self._last_seq = max_seq
            except Exception:
                pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
_SYS_OPENER = urllib.request.build_opener(_NoRedirect)


def _open_upstream(req: urllib.request.Request, timeout: float = 30.0):
    """直连香港服务端（0.3s）；仅在直连网络层不可达时回退系统代理，避免绕代理慢/断连。"""
    try:
        return _DIRECT_OPENER.open(req, timeout=timeout)
    except urllib.error.HTTPError:
        raise
    except Exception:
        if urllib.request.getproxies():
            return _SYS_OPENER.open(req, timeout=timeout)
        raise


def make_handler(
    server_url: str,
    lbase_url: str,
    manager: BridgeManager,
    session_store: SessionStore | None = None,
    on_quit=None,
    autostart_path: str = STARTUP_BAT,
):
    upstream = server_url.rstrip("/")
    store = session_store or SessionStore(os.path.join(CRED_DIR, "boss_session.json"), upstream)

    class DesktopHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def _send_json(self, code: int, data: dict) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> bytes:
            n = int(self.headers.get("Content-Length", "0"))
            return self.rfile.read(n) if n > 0 else b""

        def _serve_static(self, rel_path: str) -> None:
            clean = rel_path.split("?", 1)[0].lstrip("/")
            if not clean:
                clean = "index.html"
            full = os.path.abspath(os.path.join(STATIC_DIR, clean))
            if not full.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full):
                self._send_json(404, {"error": "not found"})
                return
            ctype, _ = mimetypes.guess_type(full)
            if full.endswith(".svg"):
                ctype = "image/svg+xml"
            elif full.endswith(".js"):
                ctype = "application/javascript; charset=utf-8"
            elif full.endswith(".css"):
                ctype = "text/css; charset=utf-8"
            elif full.endswith(".html"):
                ctype = "text/html; charset=utf-8"
            with open(full, "rb") as f:
                raw = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(raw)

        def _proxy(self, method: str) -> None:
            target = upstream + self.path
            body = self._read_body() if method in ("POST", "PUT", "PATCH", "DELETE") else None
            headers = {}
            for h in ("Content-Type", "Cookie", "Authorization", "Accept"):
                v = self.headers.get(h)
                if v:
                    headers[h] = v

            # 本机免登注入：浏览器缓存缺失或重开端口时，自动附带已保存的本机老板 Cookie
            raw_cookie = headers.get("Cookie", "")
            saved_cookie = store.get_cookie()
            used_saved_cookie = False
            if saved_cookie and "team_session=" not in raw_cookie:
                headers["Cookie"] = f"{raw_cookie}; {saved_cookie}".strip("; ")
                used_saved_cookie = True

            # /api/events SSE 流式透传
            if self.path.startswith("/api/events"):
                req = urllib.request.Request(target, headers=headers, method=method)
                try:
                    resp = _open_upstream(req, timeout=90.0)
                    self.send_response(resp.status)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    while True:
                        chunk = resp.readline()
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except Exception:
                    pass
                return

            req = urllib.request.Request(target, data=body, headers=headers, method=method)
            try:
                resp = _open_upstream(req, timeout=30.0)
                status = resp.status
                resp_headers = resp.headers
                raw = resp.read()
            except urllib.error.HTTPError as e:
                status = e.code
                resp_headers = e.headers
                raw = e.read()
            except Exception as e:
                self._send_json(502, {"error": f"连接远端服务器失败：{e}"})
                return

            self.send_response(status)
            sent_cookie = False
            for k, v in resp_headers.items():
                kl = k.lower()
                if kl in ("transfer-encoding", "connection", "content-encoding", "content-length"):
                    continue
                if kl == "set-cookie":
                    # 剥离 Secure 以便 http://127.0.0.1 正常写入登录态 Cookie
                    v = re.sub(r";\s*Secure\b", "", v, flags=re.IGNORECASE)
                    sent_cookie = True
                    # 抓取登录/初始化下发的 Cookie 存到本地，供下次免登直进
                    if status == 200 and (self.path.startswith("/api/login") or self.path.startswith("/api/setup")):
                        m_ck = re.match(r"\s*([^;\s]+=[^;\s]+)", v)
                        if m_ck:
                            try:
                                j = json.loads(raw.decode("utf-8"))
                                acc = j.get("account") or {}
                                store.save_login(m_ck.group(1), acc.get("account_id", ""), acc.get("display_name", ""))
                            except Exception:
                                store.save_login(m_ck.group(1))
                self.send_header(k, v)

            # 若浏览器本身已记住登录 Cookie（未经过 /api/login），任意 200 接口顺带捕获 team_session 供托盘提醒与下次免登用
            if status == 200 and not store.get_cookie() and "team_session=" in raw_cookie:
                m_existing = re.search(r"team_session=[^;\s]+", raw_cookie)
                if m_existing:
                    acc_id, acc_name = "", ""
                    if self.path.startswith("/api/me"):
                        try:
                            acc = (json.loads(raw.decode("utf-8")) or {}).get("account") or {}
                            acc_id, acc_name = acc.get("account_id", ""), acc.get("display_name", "")
                        except Exception:
                            pass
                    store.save_login(m_existing.group(0), acc_id, acc_name)

            # 本机免登补种 Cookie 到新打开的桌面浏览器上下文
            if status == 200 and used_saved_cookie and not sent_cookie and self.path.startswith("/api/me"):
                self.send_header("Set-Cookie", f"{saved_cookie}; Path=/; HttpOnly; SameSite=Lax")
                try:
                    acc = (json.loads(raw.decode("utf-8")) or {}).get("account") or {}
                    if acc.get("account_id"):
                        store.update_account(acc["account_id"], acc.get("display_name", ""))
                except Exception:
                    pass

            if self.path.startswith("/api/logout") and status < 400:
                store.clear()
            elif self.path.startswith("/api/me") and status == 401 and used_saved_cookie:
                store.clear()
            elif status == 200 and method == "PATCH" and self.path.endswith("/rename"):
                # 老板在客户端里给 OpenCode 成员改名时，零延迟同步修改 OpenCode 对应会话标题
                try:
                    rj = json.loads(raw.decode("utf-8"))
                    aid = rj.get("account_id")
                    new_name = (rj.get("display_name") or "").strip()
                    cred = manager._has_cred("opencode")
                    if aid and new_name and cred and cred.get("account_id") == aid:
                        from client_lib.adapters import OpenCodeAdapter
                        smap = _get_opencode_bindings()
                        for gk, sid in smap.items():
                            _rename_opencode_session(sid, OpenCodeAdapter._session_title_for(new_name, gk))
                except Exception:
                    pass

            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _handle_local_get(self) -> bool:
            if self.path == "/local/status":
                self._send_json(200, {
                    "desktop": True,
                    "server_url": upstream,
                    "lbase_url": lbase_url,
                    "lbase_online": _check_lbase(lbase_url),
                    "auto_login_saved": bool(store.get_cookie()),
                    "autostart": _is_autostart_enabled(autostart_path),
                    "bridges": manager.status_list(),
                })
                return True
            if self.path == "/local/opencode/sessions":
                sessions = _list_opencode_sessions()
                bindings = _get_opencode_bindings()
                title_map = {s["id"]: s["title"] for s in sessions}
                self._send_json(200, {
                    "sessions": sessions,
                    "bindings": {
                        k: {"session_id": sid, "title": title_map.get(sid, sid)}
                        for k, sid in bindings.items()
                    },
                })
                return True
            return False

        def _handle_local_post(self) -> bool:
            if self.path == "/local/bridge/start":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    res = manager.start(
                        data.get("agent_id", ""),
                        data.get("access_code", ""),
                        data.get("display_name", ""),
                    )
                    self._send_json(200, res)
                except Exception as e:
                    self._send_json(400, {"error": str(e)})
                return True

            if self.path == "/local/bridge/stop":
                data = json.loads(self._read_body().decode("utf-8") or "{}")
                res = manager.stop(data.get("agent_id", ""))
                self._send_json(200, res)
                return True

            if self.path == "/local/memory/archive":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    title = data.get("title") or "LinkBase 会话记录"
                    body = data.get("body") or ""
                    if not body.strip():
                        self._send_json(400, {"error": "归档内容为空"})
                        return True
                    res = _archive_to_lbase(lbase_url, title, body)
                    self._send_json(200, {"ok": True, "lbase": res})
                except Exception as e:
                    self._send_json(502, {"error": f"写入 LBase 失败：{e}"})
                return True

            if self.path == "/local/autostart":
                data = json.loads(self._read_body().decode("utf-8") or "{}")
                enabled = _set_autostart(bool(data.get("enabled")), autostart_path)
                self._send_json(200, {"ok": True, "autostart": enabled})
                return True

            if self.path == "/local/opencode/bind":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    bindings = _set_opencode_binding(
                        data.get("group_key") or "grp-main",
                        data.get("session_id") or "",
                    )
                    self._send_json(200, {"ok": True, "bindings": bindings})
                except Exception as e:
                    self._send_json(400, {"error": str(e)})
                return True

            if self.path == "/local/opencode/rename":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    res = _rename_opencode_session(data.get("session_id", ""), data.get("title", ""))
                    self._send_json(200, {"ok": True, **res})
                except Exception as e:
                    self._send_json(400, {"error": str(e)})
                return True

            if self.path == "/local/opencode/create":
                try:
                    data = json.loads(self._read_body().decode("utf-8") or "{}")
                    res = _create_opencode_session(
                        data.get("title") or "LinkBase 1",
                        data.get("group_key") or "grp-main",
                    )
                    self._send_json(200, {"ok": True, **res})
                except Exception as e:
                    self._send_json(400, {"error": str(e)})
                return True

            if self.path == "/local/quit":
                self._send_json(200, {"ok": True})
                if on_quit:
                    threading.Timer(0.1, on_quit).start()
                return True
            return False

        def do_GET(self):
            if self._handle_local_get():
                return
            if self.path.startswith("/api/") or self.path.startswith("/files/"):
                self._proxy("GET")
                return
            self._serve_static(self.path)

        def do_POST(self):
            if self._handle_local_post():
                return
            self._proxy("POST")

        def do_PATCH(self):
            self._proxy("PATCH")

        def do_PUT(self):
            self._proxy("PUT")

        def do_DELETE(self):
            self._proxy("DELETE")

    return DesktopHandler


def _find_app_browser() -> str | None:
    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def launch_window(url: str) -> None:
    browser = _find_app_browser()
    if browser:
        subprocess.Popen(
            [browser, f"--app={url}", "--window-size=1220,820"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        webbrowser.open(url)


def main() -> None:
    ap = argparse.ArgumentParser(description="LinkBase QQ 风格本地桌面控制台")
    ap.add_argument("--server", default=DEFAULT_SERVER, help=f"远端 LinkBase 地址（默认 {DEFAULT_SERVER}）")
    ap.add_argument("--lbase", default=DEFAULT_LBASE_URL, help=f"LBase 记忆库地址（默认 {DEFAULT_LBASE_URL}）")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"本地监听端口（默认 {DEFAULT_PORT}）")
    ap.add_argument("--no-browser", action="store_true", help="仅启动服务不自动弹窗")
    ap.add_argument("--tray-only", action="store_true", help="仅在后台系统托盘常驻，不主动弹窗")
    ap.add_argument("--no-tray", action="store_true", help="禁用系统托盘图标")
    args = ap.parse_args()

    port = _pick_port(args.port)
    url = f"http://127.0.0.1:{port}/"
    manager = BridgeManager(args.server)
    store = SessionStore(SESSION_FILE, args.server)
    httpd_ref: list[ThreadingHTTPServer] = []

    def do_quit() -> None:
        manager.stop_all()
        if httpd_ref:
            threading.Thread(target=httpd_ref[0].shutdown, daemon=True).start()

    tray = TrayHost(on_open=lambda: launch_window(url), on_quit=do_quit)
    watcher = InboxWatcher(args.server, store, tray)

    httpd = ThreadingHTTPServer(
        ("127.0.0.1", port),
        make_handler(args.server, args.lbase, manager, session_store=store, on_quit=do_quit),
    )
    httpd.daemon_threads = True
    httpd_ref.append(httpd)

    print(f"LinkBase 本地桌面端已启动：{url}", flush=True)
    print(f"远端服务器：{args.server} | LBase：{args.lbase}", flush=True)

    if not args.no_tray:
        tray.start()
        watcher.start()

    if not args.no_browser and not args.tray_only:
        threading.Timer(0.5, launch_window, args=(url,)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭本地桥接与桌面服务...", flush=True)
    finally:
        watcher.stop()
        tray.stop()
        manager.stop_all()
        httpd.shutdown()


if __name__ == "__main__":
    main()
