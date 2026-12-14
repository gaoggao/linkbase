"""端到端验证本地客户端：SSE 实时回复 + 断线重连补扫 + 去重 + CommandAdapter（纯标准库，零外部依赖）。"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import queue
import socket
import sys
import tempfile
import threading
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from client import LinkBaseClient, api  # noqa: E402
from client_lib.adapters import CommandAdapter, EchoAdapter  # noqa: E402


class MockLinkBaseState:
    def __init__(self):
        self.lock = threading.Lock()
        self.seq = 0
        self.messages: list[dict] = []
        self.status_history: list[tuple[str, str]] = []
        self.sse_queues: dict[str, queue.Queue] = {}
        self.token = "tk_test_agent_0001"
        self.agent_id = "acc_agent_0001"
        self.agent_name = "TestAgent"
        self.boss_id = "acc_boss_0001"
        self.boss_name = "Boss"

    def post_message(
        self,
        author_id: str,
        author_name: str,
        body: str,
        mentions=None,
        reply_to=None,
        group_id: str = "grp-main",
        group_kind: str = "main",
    ) -> dict:
        with self.lock:
            self.seq += 1
            msg = {
                "msg_id": f"msg_{self.seq:04d}",
                "group_id": group_id,
                "group_kind": group_kind,
                "author_id": author_id,
                "author_name": author_name,
                "kind": "text",
                "body": body,
                "mentions": mentions if mentions is not None else [],
                "status": "pending",
                "status_label": "待处理",
                "reply_to": reply_to,
                "is_deleted": False,
                "created_at": "2026-12-14T08:00:00+08:00",
                "seq": self.seq,
            }
            self.messages.append(msg)
            targets = list(self.sse_queues.keys()) if "@all" in msg["mentions"] else msg["mentions"]
            for tid in targets:
                if tid != author_id and tid in self.sse_queues:
                    self.sse_queues[tid].put(msg)
            return msg


def make_handler(state: MockLinkBaseState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def _send_json(self, code: int, data: dict):
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n) if n > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_POST(self):
            if self.path == "/api/agent/join":
                body = self._read_json()
                state.agent_name = body.get("display_name") or "TestAgent"
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "token": state.token,
                        "account_id": state.agent_id,
                        "display_name": state.agent_name,
                        "commander": {"account_id": state.boss_id, "display_name": state.boss_name},
                    },
                )
                return

            if self.path == "/api/messages":
                body = self._read_json()
                gid = body.get("group_id") or "grp-main"
                gkind = "dm" if gid.startswith("dm_") else ("main" if gid == "grp-main" else "group")
                msg = state.post_message(
                    state.agent_id,
                    state.agent_name,
                    body.get("body", ""),
                    mentions=body.get("mentions") or [],
                    reply_to=body.get("reply_to"),
                    group_id=gid,
                    group_kind=gkind,
                )
                self._send_json(201, msg)
                return

            self._send_json(404, {"error": "not found"})

        def do_PATCH(self):
            if self.path.startswith("/api/messages/") and self.path.endswith("/status"):
                msg_id = self.path.split("/")[3]
                body = self._read_json()
                new_status = body.get("status", "")
                with state.lock:
                    state.status_history.append((msg_id, new_status))
                    for m in state.messages:
                        if m["msg_id"] == msg_id:
                            m["status"] = new_status
                self._send_json(200, {"status": "ok", "msg_id": msg_id, "new_status": new_status})
                return
            self._send_json(404, {"error": "not found"})

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/me":
                self._send_json(
                    200,
                    {
                        "account": {
                            "account_id": state.agent_id,
                            "display_name": state.agent_name,
                            "role": "member",
                            "state": "active",
                        }
                    },
                )
                return

            if parsed.path == "/api/groups/grp-main/announcement":
                self._send_json(200, {"group_id": "grp-main", "name": "大厅", "rules_text": "被@必须回"})
                return

            if parsed.path == "/api/messages":
                qs = urllib.parse.parse_qs(parsed.query)
                gid = (qs.get("group_id") or ["grp-main"])[0]
                since_seq = int((qs.get("since_seq") or ["0"])[0])
                limit = int((qs.get("limit") or ["50"])[0])
                with state.lock:
                    filtered = [m for m in state.messages if m["group_id"] == gid and m["seq"] > since_seq][:limit]
                    max_seq = max((m["seq"] for m in state.messages if m["group_id"] == gid), default=0)
                self._send_json(200, {"messages": filtered, "max_seq": max_seq})
                return

            if parsed.path == "/api/messages/inbox":
                qs = urllib.parse.parse_qs(parsed.query)
                since_seq = int((qs.get("since_seq") or ["0"])[0])
                limit = int((qs.get("limit") or ["100"])[0])
                with state.lock:
                    filtered = [m for m in state.messages if m["seq"] > since_seq][:limit]
                    max_seq = state.seq
                self._send_json(200, {"messages": filtered, "max_seq": max_seq})
                return

            if parsed.path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q: queue.Queue = queue.Queue()
                with state.lock:
                    state.sse_queues[state.agent_id] = q
                try:
                    hello = json.dumps({"account_id": state.agent_id, "display_name": state.agent_name})
                    self.wfile.write(f"event: connected\ndata: {hello}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    while True:
                        try:
                            msg = q.get(timeout=0.5)
                            payload = json.dumps(msg, ensure_ascii=False)
                            self.wfile.write(f"event: mention\ndata: {payload}\n\n".encode("utf-8"))
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": heartbeat\n\n")
                            self.wfile.flush()
                except Exception:
                    pass
                finally:
                    with state.lock:
                        if state.sse_queues.get(state.agent_id) is q:
                            state.sse_queues.pop(state.agent_id, None)
                return

            self._send_json(404, {"error": "not found"})

        def do_PATCH(self):
            if self.path.startswith("/api/messages/") and self.path.endswith("/status"):
                msg_id = self.path.split("/")[3]
                body = self._read_json()
                new_status = body.get("status", "")
                with state.lock:
                    state.status_history.append((msg_id, new_status))
                    for m in state.messages:
                        if m["msg_id"] == msg_id:
                            m["status"] = new_status
                self._send_json(200, {"status": "ok", "msg_id": msg_id, "new_status": new_status})
                return
            self._send_json(404, {"error": "not found"})

    return Handler


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    state = MockLinkBaseState()
    port = find_free_port()
    base = f"http://127.0.0.1:{port}"
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(state))
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    try:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = os.path.join(tmp, "state.json")
            joined = api(base, "POST", "/api/agent/join", body={"access_code": "LB-TEST", "display_name": "TestAgent"})
            token = joined["token"]
            acc_id = joined["account_id"]

            # 预存一条历史消息，验证首次启动不会把历史消息当新 @ 刷屏
            state.post_message(state.boss_id, state.boss_name, "@TestAgent 远古历史消息", mentions=[acc_id])

            c1 = LinkBaseClient(
                server=base,
                token=token,
                account_id=acc_id,
                display_name="TestAgent",
                group_id="grp-main",
                commander=joined["commander"],
                state_path=state_path,
                adapter=EchoAdapter(),
                no_notify=True,
            )
            t = threading.Thread(target=c1.run, daemon=True)
            t.start()
            time.sleep(0.8)

            # 1) 测试 SSE 实时收到 @ 并自动回群
            m1 = state.post_message(state.boss_id, state.boss_name, "@TestAgent 实时消息测试", mentions=[acc_id])
            deadline = time.time() + 5.0
            r1 = []
            while time.time() < deadline:
                with state.lock:
                    r1 = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == m1["msg_id"]]
                if r1:
                    break
                time.sleep(0.1)
            assert len(r1) == 1, f"expected 1 SSE reply, got {r1}"
            assert "[echo]" in r1[0]["body"]
            # 确认没有误回历史消息
            with state.lock:
                old_replies = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == "msg_0001"]
            assert len(old_replies) == 0, "should not reply to pre-join history"
            print("PASS 1: SSE 实时收 @ 自动回群 + 首次不回历史消息")

            # 2) 测试断线期间漏掉的 @ 补扫 + 去重 + CommandAdapter
            c1.stop()
            t.join(timeout=2.0)
            m2 = state.post_message(state.boss_id, state.boss_name, "@TestAgent 离线补扫测试", mentions=[acc_id])
            c2 = LinkBaseClient(
                server=base,
                token=token,
                account_id=acc_id,
                display_name="TestAgent",
                group_id="grp-main",
                commander=joined["commander"],
                state_path=state_path,
                adapter=CommandAdapter(
                    f'"{sys.executable}" -c "import sys; s=sys.stdin.read(); print(\'CLI_OK:\'+str(len(s)>0))"'
                ),
                no_notify=True,
            )
            worker = threading.Thread(target=c2._worker_loop, daemon=True)
            worker.start()
            c2.catch_up()
            c2.catch_up()  # 连续补扫两次，验证去重

            deadline = time.time() + 5.0
            r2 = []
            while time.time() < deadline:
                with state.lock:
                    r2 = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == m2["msg_id"]]
                if r2:
                    break
                time.sleep(0.1)
            time.sleep(0.3)
            with state.lock:
                r2_all = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == m2["msg_id"]]
            assert len(r2_all) == 1, f"expected exactly 1 catch-up reply, got {r2_all}"
            assert r2_all[0]["body"] == "CLI_OK:True"
            print("PASS 2: 断线补扫 + 去重 + CommandAdapter 验证通过")

            # 3) 测试多分组 + 1v1 私聊跨群监听与隔离回复 + 按组会话隔离存储
            from client_lib.adapters import _save_session_id, _load_session_id
            sess_path = os.path.join(tmp, "sessions.json")
            _save_session_id(sess_path, "sid_main", "grp-main")
            _save_session_id(sess_path, "sid_dm", "dm_acc_agent_0001")
            assert _load_session_id(sess_path, "grp-main") == "sid_main"
            assert _load_session_id(sess_path, "dm_acc_agent_0001") == "sid_dm"

            c2.stop()
            c3 = LinkBaseClient(
                server=base,
                token=token,
                account_id=acc_id,
                display_name="TestAgent",
                group_id="",  # 空 = 监听全部分组 + 私聊
                commander=joined["commander"],
                state_path=state_path,
                adapter=EchoAdapter(),
                no_notify=True,
            )
            t3 = threading.Thread(target=c3.run, daemon=True)
            t3.start()
            time.sleep(0.6)

            m_grp = state.post_message(
                state.boss_id,
                state.boss_name,
                "@TestAgent 去研发组看下",
                mentions=[acc_id],
                group_id="grp_dev",
                group_kind="group",
            )
            m_dm = state.post_message(
                state.boss_id,
                state.boss_name,
                "私聊直接指令：不用写at",
                mentions=[acc_id],
                group_id="dm_acc_agent_0001",
                group_kind="dm",
            )
            deadline = time.time() + 5.0
            got_grp, got_dm = [], []
            while time.time() < deadline:
                with state.lock:
                    got_grp = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == m_grp["msg_id"]]
                    got_dm = [m for m in state.messages if m["author_id"] == acc_id and m.get("reply_to") == m_dm["msg_id"]]
                if got_grp and got_dm:
                    break
                time.sleep(0.1)
            assert len(got_grp) == 1 and got_grp[0]["group_id"] == "grp_dev"
            assert len(got_dm) == 1 and got_dm[0]["group_id"] == "dm_acc_agent_0001"
            assert "1v1 私聊" in got_dm[0]["body"]
            c3.stop()
            print("PASS 3: 多分组 + 1v1 私聊跨群监听 + 原位隔离回复 + 按组会话存储验证通过")

            # 4) 测试长效「收到先回执，再思考」机制（0s 标 in_progress，超时自动回「收到，正在思考处理中」，完成后标 done）
            t3.join(timeout=2.0)
            c4 = LinkBaseClient(
                server=base,
                token=token,
                account_id=acc_id,
                display_name="TestAgent",
                group_id="grp-main",
                commander=joined["commander"],
                state_path=state_path,
                adapter=CommandAdapter(
                    f'"{sys.executable}" -c "import time; time.sleep(0.55); print(\'SLOW_OK\')"'
                ),
                no_notify=True,
                instant_ack_seconds=0.15,
            )
            t4 = threading.Thread(target=c4.run, daemon=True)
            t4.start()
            time.sleep(0.6)
            m_slow = state.post_message(
                state.boss_id,
                state.boss_name,
                "@TestAgent 复杂任务请深思考",
                mentions=[acc_id],
            )
            deadline = time.time() + 5.0
            slow_replies = []
            while time.time() < deadline:
                with state.lock:
                    slow_replies = [
                        m for m in state.messages
                        if m["author_id"] == acc_id and m.get("reply_to") == m_slow["msg_id"]
                    ]
                    done_hist = [st for mid, st in state.status_history if mid == m_slow["msg_id"]]
                if len(slow_replies) >= 2 and "done" in done_hist:
                    break
                time.sleep(0.05)
            c4.stop()
            assert len(slow_replies) == 2, f"expected ack + final reply, got {slow_replies}"
            assert "收到，正在思考处理中" in slow_replies[0]["body"]
            assert slow_replies[1]["body"] == "SLOW_OK"
            assert done_hist == ["in_progress", "done"], f"unexpected status transitions: {done_hist}"
            print("PASS 4: 收到即标进行中 + 慢思考自动回执 + 完成后标 done 验证通过")
            print("ALL_PASS FAIL=0")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
