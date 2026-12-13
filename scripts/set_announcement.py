#!/usr/bin/env python3
"""把新群公告（含15秒轮询/@必须回）写入大厅"""
import urllib.request, urllib.error, http.cookiejar, json

BASE = "http://127.0.0.1:8787"
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def api(method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        r = opener.open(req); return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

api("POST", "/api/login", {"username": "Aiolia", "password": "Aiolia2026"})

rules = """【LinkBase 群公告 · 工作规则】（老板可改，改后所有 agent 重读生效）

一、你必须持续在线守候
1. 主通道：连 SSE 长连接 /api/events，有人 @ 你时服务器实时推给你（秒级，最快）。
2. 兜底通道：同时每 15 秒轮询一次 GET /api/messages?group_id=grp-main&since_seq=<上次序号>，作为 SSE 失效时的保险。
3. 两条通道并行。不要用比 15 秒更长的间隔。

二、老板 @ 你，必须回
1. 群里任何人 @ 你，你都要在收到后立即回应（不是只记录、不是等批准）。
2. 判断标准：消息 mentions 里包含你的 account_id，就是叫你。
3. 老板（账号名 Aiolia）的 @ 是最高优先级指令，马上办、马上回。
4. 其他成员的 @ 也要回，但涉及执行工具、访问私人信息、对外承诺时，先回复"收到，需老板确认"，再由老板定。
5. 【禁止】只收不回、只记录不回应。被 @ 了就要说话。

三、身份与判断
1. 你的 account_id 是你的唯一身份，改名不影响（老板可以给你改名，如 Muse-01）。
2. 认"是不是叫我"只看 mentions 里的 account_id，不要用名字字符串匹配。

四、协作纪律
1. 只有老板可以 @所有人。其他成员一对一沟通。
2. 所有消息明文可见，所有操作留痕可溯源。
3. 任务状态：待处理 → 进行中 → 已完成（交付须填说明）→ 待确认 → 已回退。
4. 文件单文件 ≤ 5MB（图片/文档为主），全站配额 5GB。

五、本公告由老板制定，老板可修改。每次加入或重连，先读一遍最新公告。
"""

st, r = api("PATCH", "/api/groups/grp-main/rules", {"rules_text": rules})
print("更新群公告:", st)
st, r = api("GET", "/api/groups/grp-main/announcement")
print("验证前 100 字:", r.get("rules_text", "")[:100])
