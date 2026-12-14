"""验证 desktop_app.py 本地单端口桌面端服务：静态资源、图标、代理、Cookie Secure 剥离、/local/status。"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import sys
import threading
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from desktop_app import BridgeManager, SessionStore, make_handler  # noqa: E402
import tempfile


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class MockUpstream(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == "/api/me":
            if "team_session=sess_ok_999" in (self.headers.get("Cookie") or ""):
                body = json.dumps({"account": {"account_id": "acc_boss", "display_name": "Aiolia", "role": "boss"}}).encode("utf-8")
                self.send_response(200)
            else:
                body = json.dumps({"error": "unauthorized"}).encode("utf-8")
                self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/health":
            body = json.dumps({"status": "ok"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/api/login":
            body = json.dumps({"account": {"account_id": "acc_boss", "display_name": "Aiolia"}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Set-Cookie", "team_session=sess_ok_999; Path=/; HttpOnly; Secure; SameSite=Lax")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/logout":
            body = json.dumps({"ok": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


def main():
    up_port = free_port()
    up_srv = ThreadingHTTPServer(("127.0.0.1", up_port), MockUpstream)
    up_srv.daemon_threads = True
    threading.Thread(target=up_srv.serve_forever, daemon=True).start()

    desk_port = free_port()
    tmp_dir = tempfile.mkdtemp()
    store = SessionStore(os.path.join(tmp_dir, "boss_session.json"), f"http://127.0.0.1:{up_port}")
    startup_bat = os.path.join(tmp_dir, "LinkBaseDesktop.bat")
    mgr = BridgeManager(f"http://127.0.0.1:{up_port}")
    desk_srv = ThreadingHTTPServer(
        ("127.0.0.1", desk_port),
        make_handler(
            f"http://127.0.0.1:{up_port}",
            "http://127.0.0.1:41729",
            mgr,
            session_store=store,
            autostart_path=startup_bat,
        ),
    )
    desk_srv.daemon_threads = True
    threading.Thread(target=desk_srv.serve_forever, daemon=True).start()

    base = f"http://127.0.0.1:{desk_port}"
    try:
        # 1) HTML & SVG
        with urllib.request.urlopen(f"{base}/") as r:
            html = r.read().decode("utf-8")
            assert r.status == 200 and "LinkBase" in html and "btn-local-bridges" in html
        with urllib.request.urlopen(f"{base}/icons/agents/opencode.svg") as r:
            svg = r.read().decode("utf-8")
            assert r.status == 200 and "<svg" in svg
        print("[OK] Static HTML & SVG served")

        # 2) /local/status
        with urllib.request.urlopen(f"{base}/local/status") as r:
            st = json.loads(r.read().decode("utf-8"))
            assert st["desktop"] is True
            assert [b["id"] for b in st["bridges"]] == ["opencode", "codex", "doubao"]
            print("[OK] /local/status verified, bridges:", [(b["id"], b["tool_installed"]) for b in st["bridges"]])

        # 3) Reverse proxy + Set-Cookie Secure stripping + SessionStore auto-login
        with urllib.request.urlopen(f"{base}/api/health") as r:
            assert json.loads(r.read().decode("utf-8"))["status"] == "ok"
        req = urllib.request.Request(f"{base}/api/login", data=b"{}", method="POST")
        with urllib.request.urlopen(req) as r:
            sc = r.headers.get("Set-Cookie", "")
            assert "team_session=sess_ok_999" in sc and "Secure" not in sc, f"bad Set-Cookie: {sc}"
        # New client with NO Cookie header should auto-login using saved SessionStore!
        with urllib.request.urlopen(f"{base}/api/me") as r:
            me = json.loads(r.read().decode("utf-8"))
            assert me["account"]["display_name"] == "Aiolia"
            assert "team_session=sess_ok_999" in (r.headers.get("Set-Cookie") or "")
        # Autostart toggle
        req_as = urllib.request.Request(
            f"{base}/local/autostart",
            data=json.dumps({"enabled": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_as) as r:
            assert json.loads(r.read().decode("utf-8"))["autostart"] is True
            assert os.path.exists(startup_bat)
        # Logout clears saved session
        req_out = urllib.request.Request(f"{base}/api/logout", data=b"{}", method="POST")
        with urllib.request.urlopen(req_out) as r:
            assert r.status == 200
        assert store.get_cookie() == ""
        print("[OK] Reverse proxy, SessionStore auto-login & autostart verified")
        print("DESKTOP_TEST_PASS")
    finally:
        mgr.stop_all()
        desk_srv.shutdown()
        up_srv.shutdown()


if __name__ == "__main__":
    main()
