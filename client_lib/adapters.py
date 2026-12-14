"""Agent adapters for LinkBase local client."""

import glob
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error

from .cdp import CDPClient, get_json

DEFAULT_DOUBAO_EXE = r"E:\Program Files (x86)\Doubao\app\Doubao.exe"


def _flatten(text: str) -> str:
    return " ".join((text or "").replace("\r", " ").replace("\n", " ").split())


def format_prompt(
    trigger_msg: dict,
    context_messages: list[dict],
    my_name: str,
    commander_info: dict | None = None,
    single_line: bool = False,
) -> str:
    """Format group chat context and trigger message into a concise agent prompt."""
    author = trigger_msg.get("author_name") or trigger_msg.get("author_id") or "成员"
    author_id = trigger_msg.get("author_id", "")
    commander_id = (commander_info or {}).get("account_id", "")
    is_boss = bool(commander_id and author_id == commander_id)
    role_hint = "群主/老板指令" if is_boss else "群成员消息（若涉敏感操作需先请示群主）"
    is_dm = trigger_msg.get("group_kind") == "dm"

    history_lines = []
    for m in context_messages[-8:]:
        if m.get("msg_id") == trigger_msg.get("msg_id") or m.get("is_deleted"):
            continue
        who = m.get("author_name") or m.get("author_id") or "?"
        body = _flatten(m.get("body", ""))
        if body:
            history_lines.append(f"{who}: {body[:160]}")

    body = _flatten(trigger_msg.get("body", "")) if single_line else (trigger_msg.get("body", "") or "").strip()

    if single_line:
        ctx = " | ".join(history_lines) if history_lines else "无"
        scene = "在 1v1 私聊中对你说" if is_dm else "@你说"
        return (
            f"你在 LinkBase 协作空间里名字叫「{my_name}」。"
            f"最近对话背景：[{ctx}]。"
            f"现在「{author}」（{role_hint}）{scene}：{body}。"
            f"请直接给出回复正文（不要带多余前缀）。"
        )

    scene_label = "1v1 私聊发给你的消息" if is_dm else "当前 @ 你的群聊消息"
    parts = [
        f"你在 LinkBase 协作空间里的名字是「{my_name}」。",
        f"说话人：{author}（{role_hint}）",
    ]
    if history_lines:
        parts.append("最近对话上下文：\n" + "\n".join(f"- {line}" for line in history_lines))
    parts.append(f"{scene_label}：\n{body}")
    parts.append("请直接输出你要发回的回复内容。")
    return "\n\n".join(parts)


class BaseAdapter:
    name = "base"
    single_line_prompt = False

    def prepare(self) -> None:
        """Optional startup preparation."""

    def on_rename(self, new_name: str) -> None:
        """Optional callback when member display_name changes in LinkBase."""

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        raise NotImplementedError


class NotifyOnlyAdapter(BaseAdapter):
    name = "notify"

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        return None


class EchoAdapter(BaseAdapter):
    name = "echo"

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        line = _flatten(prompt)
        return f"[echo] 已收到：{line[:200]}"


class CommandAdapter(BaseAdapter):
    """Run an arbitrary local CLI command (e.g. OpenCode / WorkBuddy / custom script)."""

    name = "cmd"

    def __init__(self, command: str, timeout: float = 120.0):
        if not command or not command.strip():
            raise ValueError("cmd adapter requires --cmd")
        self.command = command
        self.timeout = timeout
        self._lock = threading.Lock()

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        with self._lock:
            proc = subprocess.run(
                self.command,
                input=prompt,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                shell=True,
                timeout=self.timeout,
            )
            if proc.returncode != 0:
                err = (proc.stderr or "").strip()
                raise RuntimeError(f"CLI exited with {proc.returncode}: {err[:200]}")
            reply = (proc.stdout or "").strip()
            return reply or None


class DoubaoCDPAdapter(BaseAdapter):
    """Drive Doubao Desktop via Chrome DevTools Protocol."""

    name = "doubao"
    single_line_prompt = True

    def __init__(
        self,
        port: int = 9228,
        exe_path: str = DEFAULT_DOUBAO_EXE,
        timeout: float = 90.0,
    ):
        self.port = port
        self.exe_path = exe_path
        self.timeout = timeout
        self._lock = threading.Lock()

    def _cdp_alive(self) -> bool:
        try:
            get_json(f"http://127.0.0.1:{self.port}/json/version", timeout=2.0)
            return True
        except Exception:
            return False

    def _doubao_running(self) -> bool:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Doubao.exe", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "Doubao.exe" in (res.stdout or "")

    def ensure_ready(self) -> None:
        if self._cdp_alive():
            return
        if not os.path.exists(self.exe_path):
            raise FileNotFoundError(f"找不到豆包主程序：{self.exe_path}")
        if self._doubao_running():
            print(f"[doubao] 检测到豆包未开启调试端口 {self.port}，正在重启豆包...", flush=True)
            subprocess.run(
                ["taskkill", "/F", "/IM", "Doubao.exe", "/T"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            time.sleep(2.5)
        else:
            print(f"[doubao] 正在启动豆包桌面版（CDP 端口 {self.port}）...", flush=True)

        subprocess.Popen(
            [self.exe_path, f"--remote-debugging-port={self.port}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 45.0
        while time.time() < deadline:
            if self._cdp_alive():
                print("[doubao] CDP 调试端口已就绪", flush=True)
                return
            time.sleep(1.5)
        raise TimeoutError(f"豆包 CDP 端口 {self.port} 启动超时")

    def prepare(self) -> None:
        self.ensure_ready()

    def _find_chat_ws(self) -> str:
        pages = get_json(f"http://127.0.0.1:{self.port}/json/list", timeout=5.0)
        for p in pages:
            url = p.get("url", "")
            if "doubao-chat/chat" in url and p.get("webSocketDebuggerUrl"):
                return p["webSocketDebuggerUrl"]
        raise RuntimeError("未找到豆包聊天主窗口 (doubao-chat/chat)")

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        with self._lock:
            self.ensure_ready()
            ws_url = self._find_chat_ws()
            cdp = CDPClient(ws_url, timeout=12.0)
            try:
                # 等待输入框就绪
                deadline = time.time() + 15.0
                while time.time() < deadline:
                    if cdp.eval_js("!!document.querySelector('.ProseMirror')", timeout=6.0):
                        break
                    time.sleep(0.8)
                else:
                    raise TimeoutError("豆包聊天输入框未加载")

                # 记录发送前回复气泡数量
                prev_count = int(
                    cdp.eval_js(
                        "document.querySelectorAll('[data-testid=\"receive_message\"]').length",
                        timeout=6.0,
                    )
                    or 0
                )

                # 聚焦并清空残留输入
                cdp.eval_js(
                    "(() => { const el = document.querySelector('.ProseMirror'); el.focus(); return true; })()",
                    timeout=6.0,
                )
                cdp.eval_js(
                    "(() => { const el = document.querySelector('.ProseMirror'); "
                    "if (el && el.innerText.trim()) { document.execCommand('selectAll', false, null); "
                    "document.execCommand('delete', false, null); } return true; })()",
                    timeout=6.0,
                )

                # 输入单行文本并按 Enter 发送
                cdp.call("Input.insertText", {"text": _flatten(prompt)}, timeout=10.0)
                time.sleep(0.1)
                cdp.call(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "keyDown",
                        "key": "Enter",
                        "code": "Enter",
                        "windowsVirtualKeyCode": 13,
                        "nativeVirtualKeyCode": 13,
                    },
                    timeout=8.0,
                )
                cdp.call(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "keyUp",
                        "key": "Enter",
                        "code": "Enter",
                        "windowsVirtualKeyCode": 13,
                        "nativeVirtualKeyCode": 13,
                    },
                    timeout=8.0,
                )

                # 轮询等待新回复生成完毕
                poll_expr = """(() => {
                    const recs = Array.from(document.querySelectorAll('[data-testid="receive_message"]'));
                    const last = recs[recs.length - 1];
                    if (!last) return { count: 0, loading: false, text: '', barReady: false };
                    const loading = !!last.querySelector('[data-testid="message_loading"]');
                    const txtEl = last.querySelector('[data-testid="message_text_content"]');
                    const bar = last.querySelector('[data-testid="message_action_bar"]');
                    const barCls = bar ? (bar.className || '').toString() : '';
                    return {
                        count: recs.length,
                        loading,
                        text: txtEl ? txtEl.innerText.trim() : '',
                        barReady: barCls.includes('opacity-100')
                    };
                })()"""

                end_at = time.time() + self.timeout
                last_text = ""
                stable_since = None
                while time.time() < end_at:
                    time.sleep(0.4)
                    state = cdp.eval_js(poll_expr, timeout=8.0) or {}
                    count = int(state.get("count") or 0)
                    if count <= prev_count:
                        continue
                    loading = bool(state.get("loading"))
                    text = (state.get("text") or "").strip()
                    bar_ready = bool(state.get("barReady"))

                    if text != last_text:
                        last_text = text
                        stable_since = time.time() if text else None

                    if not loading and text:
                        if bar_ready:
                            return text
                        if stable_since and (time.time() - stable_since >= 2.0):
                            return text

                if last_text:
                    return last_text
                raise TimeoutError("等待豆包回复超时")
            finally:
                cdp.close()


def _load_session_map(path: str) -> dict[str, str]:
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                sessions = dict(data.get("sessions") or {})
                legacy = (data.get("session_id") or "").strip()
                if legacy and "grp-main" not in sessions:
                    sessions["grp-main"] = legacy
                return {str(k): str(v).strip() for k, v in sessions.items() if v}
        except Exception:
            return {}
    return {}


def _load_session_id(path: str, session_key: str = "grp-main") -> str:
    smap = _load_session_map(path)
    key = session_key or "grp-main"
    return smap.get(key) or ""


def _save_session_id(path: str, session_id: str, session_key: str = "grp-main") -> None:
    if not path:
        return
    smap = _load_session_map(path)
    key = session_key or "grp-main"
    if session_id:
        smap[key] = session_id
    else:
        smap.pop(key, None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    payload = {"session_id": smap.get("grp-main", ""), "sessions": smap}
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def find_opencode_cli(explicit: str = "") -> str:
    candidates = [explicit, os.environ.get("LINKBASE_OPENCODE_CLI", "")]
    for name in ("opencode-cli", "opencode"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        matches = sorted(
            glob.glob(os.path.join(appdata, "ai.opencode.desktop", "cli", "*", "opencode-cli.exe")),
            reverse=True,
        )
        candidates.extend(matches)
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError("找不到 opencode-cli.exe，请先启动 OpenCode 桌面版或通过 --cli 指定路径")


def find_codex_cli(explicit: str = "") -> str:
    candidates = [explicit, os.environ.get("LINKBASE_CODEX_CLI", ""), shutil.which("codex") or ""]
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    matches = sorted(
        glob.glob(os.path.join(pf, "WindowsApps", "OpenAI.Codex*", "app", "resources", "codex.exe")),
        reverse=True,
    )
    candidates.extend(matches)
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError("找不到 codex.exe，请安装 Codex 或通过 --cli 指定路径")


class OpenCodeAdapter(BaseAdapter):
    """Bridge to the local running OpenCode background service via opencode-cli api."""

    name = "opencode"

    def __init__(
        self,
        *,
        cli_path: str = "",
        session_id: str = "",
        session_file: str = "",
        title: str = "LinkBase",
        timeout: float = 180.0,
    ):
        self.cli_path = find_opencode_cli(cli_path)
        self.session_id = session_id.strip()
        self.session_file = session_file
        self.title = title
        self.timeout = timeout
        self._lock = threading.Lock()

    def _oc_api(self, method: str, path: str, data: dict | None = None, params: dict | None = None):
        cmd = [self.cli_path, "api", method.lower(), path]
        if data is not None:
            cmd += ["--data", json.dumps(data, ensure_ascii=False)]
        for k, v in (params or {}).items():
            cmd += ["--param", f"{k}={v}"]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode != 0:
            raise RuntimeError(f"opencode api failed ({method} {path}): {out[:200]} {(proc.stderr or '')[:200]}")
        if not out:
            return None
        for line in reversed(out.splitlines()):
            line = line.strip()
            if line.startswith("{") or line.startswith("["):
                parsed = json.loads(line)
                if isinstance(parsed, dict) and str(parsed.get("_tag", "")).endswith("Error"):
                    raise RuntimeError(f"opencode api error ({method} {path}): {parsed}")
                return parsed
        raise RuntimeError(f"opencode api returned no JSON ({method} {path}): {out[:200]}")

    @staticmethod
    def _session_title_for(base_title: str, key: str) -> str:
        base = (base_title or "LinkBase").strip()
        if key == "grp-main":
            return base
        if key.startswith("dm_"):
            return f"{base} · 私聊"
        return f"{base} · {key}"

    def rename_session(self, session_id: str, new_title: str) -> bool:
        if not session_id or not (new_title or "").strip():
            return False
        self._oc_api("patch", f"/api/session/{session_id}", {"title": new_title.strip()})
        return True

    def on_rename(self, new_name: str) -> None:
        new_base = (new_name or "").strip()
        if not new_base:
            return
        self.title = new_base
        smap = _load_session_map(self.session_file)
        if self.session_id and "grp-main" not in smap:
            smap["grp-main"] = self.session_id
        for key, sid in smap.items():
            try:
                self.rename_session(sid, self._session_title_for(new_base, key))
            except Exception:
                pass

    def _ensure_session(self, session_key: str = "grp-main") -> str:
        key = session_key or "grp-main"
        sid = self.session_id or _load_session_id(self.session_file, key)
        if sid:
            try:
                info = self._oc_api("get", f"/api/session/{sid}")
                if (info or {}).get("data", {}).get("id"):
                    return sid
            except Exception:
                sid = ""
                if self.session_id:
                    self.session_id = ""
        title = self._session_title_for(self.title, key)
        created = self._oc_api("post", "/api/session", {"title": title})
        sid = ((created or {}).get("data") or {}).get("id") or ""
        if not sid:
            raise RuntimeError(f"创建 OpenCode 会话失败：{created}")
        if key == "grp-main" and self.session_id:
            self.session_id = sid
        _save_session_id(self.session_file, sid, key)
        print(f"[opencode] 已绑定会话 {sid} ({key})", flush=True)
        return sid

    def prepare(self) -> None:
        info = self._oc_api("get", "/api/info")
        ver = (info or {}).get("version", "?")
        sid = self._ensure_session("grp-main")
        print(f"[opencode] 服务在线 (v{ver})，默认会话 {sid}", flush=True)

    def _latest_completed_reply(self, sid: str, user_msg_id: str) -> str:
        msgs = self._oc_api("get", f"/api/session/{sid}/message", params={"limit": 30, "order": "asc"}) or {}
        items = msgs.get("data") or []
        anchor = 0
        for m in items:
            if m.get("id") == user_msg_id:
                anchor = (m.get("time") or {}).get("created") or 0
                break
        for m in reversed(items):
            if m.get("type") != "assistant":
                continue
            created = (m.get("time") or {}).get("created") or 0
            if anchor and created < anchor:
                continue
            if not (m.get("time") or {}).get("completed"):
                continue
            parts = [
                c["text"].strip()
                for c in (m.get("content") or [])
                if c.get("type") == "text" and (c.get("text") or "").strip()
            ]
            if parts:
                return "\n".join(parts)
        return ""

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        key = session_key or "grp-main"
        with self._lock:
            sid = self._ensure_session(key)
            res = self._oc_api("post", f"/api/session/{sid}/prompt", {"text": prompt})
            user_msg_id = ((res or {}).get("data") or {}).get("id") or ""
            deadline = time.time() + self.timeout
            while time.time() < deadline:
                time.sleep(1.5)
                reply = self._latest_completed_reply(sid, user_msg_id)
                if reply:
                    return reply
            raise TimeoutError(f"等待 OpenCode 会话 {sid} 回复超时")


class CodexAdapter(BaseAdapter):
    """Bridge to local Codex CLI (`codex exec` / `codex exec resume`)."""

    name = "codex"

    def __init__(
        self,
        *,
        cli_path: str = "",
        workdir: str = "",
        sandbox: str = "workspace-write",
        session_id: str = "",
        session_file: str = "",
        timeout: float = 180.0,
    ):
        self.cli_path = find_codex_cli(cli_path)
        self.workdir = workdir or os.getcwd()
        self.sandbox = sandbox
        self.session_id = session_id.strip()
        self.session_file = session_file
        self.timeout = timeout
        self._lock = threading.Lock()

    def prepare(self) -> None:
        if not self.session_id and self.session_file:
            self.session_id = _load_session_id(self.session_file)
        print(f"[codex] CLI 就绪 ({os.path.basename(self.cli_path)})，工作目录 {self.workdir}", flush=True)

    def _run_codex(self, prompt: str, reply_file: str, resume_id: str = "") -> tuple[int, str, str]:
        if resume_id:
            cmd = [
                self.cli_path,
                "exec",
                "resume",
                resume_id,
                "--skip-git-repo-check",
                "--json",
                "-o",
                reply_file,
                "-",
            ]
            cwd = self.workdir
        else:
            cmd = [
                self.cli_path,
                "exec",
                "--skip-git-repo-check",
                "--json",
                "-s",
                self.sandbox,
                "-C",
                self.workdir,
                "-o",
                reply_file,
                "-",
            ]
            cwd = self.workdir
        proc = subprocess.run(
            cmd,
            input=prompt,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            cwd=cwd,
            timeout=self.timeout,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""

    @staticmethod
    def _extract_thread_id(jsonl_out: str) -> str:
        for line in jsonl_out.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            tid = ev.get("thread_id") or (ev.get("thread") or {}).get("id")
            if tid:
                return str(tid)
        return ""

    def ask(self, prompt: str, session_key: str = "") -> str | None:
        key = session_key or "grp-main"
        with self._lock:
            sid = self.session_id or _load_session_id(self.session_file, key)
            with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
                reply_file = tf.name
            try:
                rc, out, err = self._run_codex(prompt, reply_file, resume_id=sid)
                if rc != 0 and sid:
                    # Saved thread might be missing/invalid; retry fresh session once
                    sid = ""
                    if self.session_id:
                        self.session_id = ""
                    _save_session_id(self.session_file, "", key)
                    rc, out, err = self._run_codex(prompt, reply_file, resume_id="")
                if rc != 0:
                    raise RuntimeError(f"codex exec failed ({rc}): {(err or out)[:250]}")

                tid = self._extract_thread_id(out)
                if tid and tid != sid:
                    if key == "grp-main" and self.session_id:
                        self.session_id = tid
                    _save_session_id(self.session_file, tid, key)

                if os.path.exists(reply_file):
                    with open(reply_file, "r", encoding="utf-8", errors="replace") as rf:
                        reply = rf.read().strip()
                    if reply:
                        return reply
                return None
            finally:
                try:
                    os.remove(reply_file)
                except OSError:
                    pass


def build_adapter(
    agent_type: str,
    *,
    cmd: str = "",
    cli_path: str = "",
    session_id: str = "",
    session_file: str = "",
    title: str = "LinkBase",
    workdir: str = "",
    sandbox: str = "workspace-write",
    cdp_port: int = 9228,
    doubao_exe: str = DEFAULT_DOUBAO_EXE,
    timeout: float = 120.0,
) -> BaseAdapter:
    if agent_type == "opencode":
        return OpenCodeAdapter(
            cli_path=cli_path,
            session_id=session_id,
            session_file=session_file,
            title=title or "LinkBase",
            timeout=timeout,
        )
    if agent_type == "codex":
        return CodexAdapter(
            cli_path=cli_path,
            workdir=workdir,
            sandbox=sandbox,
            session_id=session_id,
            session_file=session_file,
            timeout=timeout,
        )
    if agent_type == "doubao":
        return DoubaoCDPAdapter(port=cdp_port, exe_path=doubao_exe, timeout=timeout)
    if agent_type == "cmd":
        return CommandAdapter(command=cmd, timeout=timeout)
    if agent_type == "echo":
        return EchoAdapter()
    if agent_type == "notify":
        return NotifyOnlyAdapter()
    raise ValueError(f"Unsupported agent type: {agent_type}")
