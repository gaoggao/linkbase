"""LinkBase 本地 QQ 风格桌面控制台与多 Agent 桥接管理器（单端口本地应用）"""

from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_PROXY_OPENER = urllib.request.build_opener(_NoRedirect)


def make_handler(server_url: str, lbase_url: str, manager: BridgeManager):
    upstream = server_url.rstrip("/")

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

            # /api/events SSE 流式透传
            if self.path.startswith("/api/events"):
                req = urllib.request.Request(target, headers=headers, method=method)
                try:
                    resp = _PROXY_OPENER.open(req, timeout=90.0)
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
                resp = _PROXY_OPENER.open(req, timeout=30.0)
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
            for k, v in resp_headers.items():
                kl = k.lower()
                if kl in ("transfer-encoding", "connection", "content-encoding", "content-length"):
                    continue
                if kl == "set-cookie":
                    # 剥离 Secure 以便 http://127.0.0.1 正常写入登录态 Cookie
                    v = re.sub(r";\s*Secure\b", "", v, flags=re.IGNORECASE)
                self.send_header(k, v)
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
                    "bridges": manager.status_list(),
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
    args = ap.parse_args()

    port = _pick_port(args.port)
    manager = BridgeManager(args.server)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(args.server, args.lbase, manager))
    httpd.daemon_threads = True

    url = f"http://127.0.0.1:{port}/"
    print(f"LinkBase 本地桌面端已启动：{url}", flush=True)
    print(f"远端服务器：{args.server} | LBase：{args.lbase}", flush=True)

    if not args.no_browser:
        threading.Timer(0.5, launch_window, args=(url,)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭本地桥接与桌面服务...", flush=True)
    finally:
        manager.stop_all()
        httpd.shutdown()


if __name__ == "__main__":
    main()
