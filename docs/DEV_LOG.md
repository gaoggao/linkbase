# LinkBase 开发溯源记录

> 目的：记录每次修改的来龙去脉，供溯源。
> 格式：日期 + 改了什么 + 为什么改 + 怎么验证的 + 影响范围
> 维护：每次重要修改后追加，不删除历史记录。

---

## 2026-12-15（修复本地端绕代理慢/502断流导致 QQ 菜单不加载，并常显成员 ⋯ 按钮）

### 背景
1. 用户反馈本地控制台右侧/左下角成员列表中右键菜单与 `⋯` 按钮消失。
2. 实测排查发现两个原因：
   - **代理断流导致群成员接口 502**：`desktop_app.py` 走默认 Windows 系统代理（`127.0.0.1:2080`）访问香港服务器 `https://team.ruilvs.com` 每次耗时 4~7s 且触发 `SSL: UNEXPECTED_EOF_WHILE_READING`（502），导致 `/api/groups` 失败、成员栏空掉、右键菜单与 `⋯` 无法渲染；而直连香港节点仅需 **0.31s**。
   - **视觉上 `⋯` 默然隐身**：`static/style.css` 原 `.member-more` 默认 `opacity: 0`（不悬停完全透明），易误以为按钮丢失；同时左栏 `1v1 私聊` 列表项未绑定右键菜单。

### 改了什么
1. `desktop_app.py`、`client.py`：
   - 新增 `_open_upstream()` / `_open_url()`：优先走 `ProxyHandler({})` 直连香港节点，仅在直连网络不可达时回退系统代理，将本地代理延迟从 4~7s（伴随 502 断流）降至 0.3s 级且稳定不断线。
2. `static/style.css`、`static/app.js`、`static/index.html`：
   - `.member-more` 默认透明度由 `0` 改为 `0.72`（悬停高亮），成员名字右侧 `⋯` 随时清晰可见；
   - `buildGroupDomItem()` 为左栏 `1v1 私聊` 项同步绑定 `contextmenu` QQ 右键菜单；`loadGroups()` 失败时 2 秒自动重试（防冷启偶发失败卡空）；更新 `?v=20261215c`。

### 怎么验证（实测）
- Python 直连对比实测：`direct` 耗时 `0.31s` vs `default(2080)` 耗时 `4.27s`。
- `node --check`、`py_compile`、`test_local_client.py`、`test_v2_features.py`、`test_desktop_app.py` 全绿；重启本地 `desktop_app.py --tray-only` 后实测 `http://127.0.0.1:18787/api/groups` 毫秒级返回成员与分组列表。

### 影响范围
本地桌面端反代与客户端通道性能、前端成员操作栏与私聊右键菜单交互。

---

## 2026-12-15（修复切组串群竞态、SSE 实时在线状态与 Markdown 列表兼容）

### 背景
1. 用户在「大厅」与「1v1 私聊」间快速切换时，私聊窗口偶尔混入大厅消息或出现消息时有时无现象；成员列表显示长连接空闲中的 Agent 变灰离线；消息中含 `· `（中文圆点）或 `1) ` 格式未渲染成列表且浏览器可能缓存旧 `app.js`。
2. 核查 `海外医疗`（`PhanthyWork`）在私聊未回复原因：查看其本机脚本 `E:\TMP\phanthy-codeo\team.py` 发现其硬编码 `GROUP = "grp-main"`，仅读写大厅群聊、未接 `/api/messages/inbox` 或私聊 `group_id`。

### 改了什么
1. `static/app.js`、`static/index.html`：
   - 引入 `groupLoadGen` 切换代数校验与切组立即清屏：请求返回时校验 `currentGroup.group_id === reqGroupId && reqGen === groupLoadGen`，彻底拦截跨组慢请求污染当前会话 `messageCache` 和 `lastReadSeq`。
   - `startPolling()` 每 10 秒同步调用 `loadGroups()` 刷新成员在线态与私聊左栏在线/离线提示，且 `rules_text` 未变时不重复折叠已展开的群公告。
   - `renderMessageMarkdown()` 扩展兼容中文圆点 `· `（无序列表）及 `1) `（有序列表）；`index.html` 加 `?v=20261215b` 版本参数。
2. `app/main.py`、`app/services.py`、`app/auth.py`：
   - 修复 `SSEConnectionManager.disconnect(agent_id, queue)` 避免旧连接清理误删重连后的新队列；增加 `is_online(agent_id)`，`/api/events` 连接与每 30 秒心跳同步刷新 `accounts.last_seen_at` 与热缓存。
   - `MessageService` 注入 `online_checker=sse_manager.is_online`，`_member_dict`、`_group_out` 与 `/api/accounts` 统一输出实时 `is_online` / `dm_peer_online` 字段。
   - 新增 HTTP 中间件对 `.html` / `.js` / `.css` 返回 `Cache-Control: no-cache, must-revalidate` 防浏览器命中过期脚本。

### 怎么验证（实测）
- Node VM 单测（`FRONTEND_RACE_AND_MD_PASS`）验证 `grp-main` 晚到响应不再泄露到 `dm_1` 缓存，`· ` 与 `1) ` 列表及加粗均正常渲染。
- `python scripts/test_v2_features.py`、`python scripts/test_local_client.py`、`python scripts/test_desktop_app.py` 全通过。

### 影响范围
Web 端与桌面端消息切换渲染、SSE 长连接心跳与在线态判定、静态资源缓存头。

---

## 2026-12-15（空/@ 禁用发送按钮 + 长效「收到先回执，再思考」+ 状态实时刷新）

### 背景
1. 用户误双击发送，在输入框仅残留黏性 `@海外医疗 `（无实质正文、无附件）时发出了空消息，期望对齐 Agent / QQ 输入框习惯：无实质正文时发送按钮置灰不可点。
2. 当 Agent 所用大模型思考较慢或暂未响应时，用户无法判断对方是否已收到指令、是否需要重发。
3. 同时核查“切换大模型是否导致对话失联”机制：确认 LinkBase 路由与会话绑定机制。

### 改了什么
1. `static/index.html`、`static/style.css`、`static/app.js`：
   - `#btn-send` 默认 `disabled`，新增 `.composer-actions .btn-send:disabled` 置灰禁用态与 `not-allowed` 光标；
   - `stripKnownMentions()` + `hasSendableContent()` + `updateSendButtonState()`：剔除 `@成员名` / `@所有人` / `@all` 黏性标签及空白后再判空（无实质文本且未选附件则置灰禁用，回车亦不触发；仅带 `@前缀 + 附件` 时跳过无意义文本消息仅发附件）；新增 `isSendingMsg` 防重入锁防止双击连发；
   - `loadMessages()`：由仅查 `since_seq = lastReadSeq` 改为回看最近 25 条并原地刷新 `messageCache`，使消息状态从 `待处理` -> `进行中` -> `已完成` 实时体现在界面上。
2. `client.py`：
   - `_set_msg_status()` 与 `_worker_loop()`：本地桥接收到消息进入队列 **0 秒**即刻调用 `PATCH /api/messages/{msg_id}/status` 置为 `in_progress`（同步更新为`进行中`）；若适配器 `ask()` 思考耗时超过 `instant_ack_seconds`（默认 `1.5s`），后台 `threading.Timer` 自动先发 `⏳ 收到，正在思考处理中，请稍候…`（`< 1.5s` 秒回则自动取消不刷屏）；正式回复发出后自动标为 `done`。
3. `app/services.py`：
   - 在 `MAIN_GROUP_RULES` 与 `generate_invite()` 新成员引导语中写入长期规则「收到先回执，再思考」，覆盖不使用 `client.py` 的交互式/API Agent。

### 机制核查结论（会话绑定 vs 模型绑定）
- **LinkBase 不针对具体大模型发消息**：服务端通过固定 `account_id`（`display_name`）路由；`OpenCodeAdapter` 绑定 `session_id`（`/api/session/{sid}/prompt` 不传模型名），`CodexAdapter` 绑定 `thread_id`（`codex exec resume`），切换大模型不会破坏会话对象。
- 截图中「海外医疗」（`PhanthyWork`）无反应是因为它是桌面交互式会话且之前 45 秒 `team.py listen 45` 已退出（窗口内已明确提示需要定时巡检 Loop 才会后台自动响应），与切模型无关。

### 怎么验证（实测）
- `node --check static/app.js` + Node VM 单测（`FRONTEND_SEND_GUARD_PASS`）验证空文本、仅 `@名字` 置灰禁用，带正文或附件启用。
- `python scripts/test_local_client.py`（`PASS 1..4`, `ALL_PASS FAIL=0`）：新增 `PASS 4` 实测慢思考（`0.55s` 模拟，`instant_ack_seconds=0.15s`）自动触发 `in_progress` -> `收到，正在思考处理中` -> `SLOW_OK` -> `done`。
- `python scripts/test_v2_features.py`（`ALL_V2_TESTS_PASS`）与 `python scripts/test_desktop_app.py`（`DESKTOP_TEST_PASS`）全绿。

### 影响范围
Web 端与桌面端前端发送逻辑、本地桥接客户端回执流程、服务端群规则与默认入群引导语。

---

## 2026-12-14（新增本机主力适配器：OpenCode + Codex）

### 背景
用户明确本机主力 Agent 先接 **OpenCode** 和 **Codex**，坚持“客户端只做桥梁（Agent 接 Agent），不直接接裸大模型”原则，并要求可按各自配置同时运行。

### 改了什么
1. `client_lib/adapters.py`：
   - `find_opencode_cli()` / `OpenCodeAdapter`：自动发现最新版 `%APPDATA%\ai.opencode.desktop\cli\*\opencode-cli.exe`，连接运行中的 OpenCode 后台服务，自动创建或复用专用会话（ID 存 `%LOCALAPPDATA%\LinkBase\opencode_session[_profile].json`），发消息后轮询直到助手消息 `time.completed` 返回完整文本。
   - `find_codex_cli()` / `CodexAdapter`：自动发现最新版 `WindowsApps\OpenAI.Codex*\app\resources\codex.exe` 或 PATH 上 `codex`，通过 `codex exec --json -o ...` 执行并提取 `thread_id`，后续自动走 `codex exec resume <thread_id>` 延续会话上下文；若旧会话失效自动回退新建。
2. `client.py`、`start_opencode.bat`、`start_codex.bat`：
   - `--agent` 默认切为 `opencode`，新增 `--cli`、`--session`、`--workdir`、`--sandbox` 参数；提供隔离 `--profile` 的一键启动脚本，支持 OpenCode 与 Codex 同时在线进同一群聊。

### 怎么验证（实测，遵照用户要求仅实测一个代表）
- `python -m py_compile client.py client_lib/adapters.py` 通过。
- `find_codex_cli()` 成功定位 `C:\Program Files\WindowsApps\OpenAI.Codex_26.1209.5187.0_x64__2p2nqsd0c76g0\app\resources\codex.exe`。
- `OpenCodeAdapter` 实测连接本机 `OpenCode v2.4.4`（`127.0.0.1:28894`），创建临时会话发送 `"请只回复两个字：联通"` 并成功收回 `'联通'`，测试后清理了临时会话。

### 影响范围
本地客户端已可直接桥接 OpenCode 与 Codex（豆包保留可选），不改服务端代码。

---

## 2026-12-14（引导语集成长期记忆库指引，可开关）

### 背景
根据用户“LinkBase 与 LBase 合二为一、发一段引导语一次搞定”的决定，用户希望点击 `+ 加入 Agent` 生成入群引导语时，把“本机长期记忆库写库指引”一并集成进去，发给 Agent 一次完成，同时支持关闭开关。

### 改了什么
1. `app/services.py`（`generate_invite`）：增加 `include_memory: bool = True` 参数；开启时追加 `【本机长期记忆（LinkBase Memory，可选）】` 段，写明 `127.0.0.1:41729` 的 `/api/list`、`/api/search`、`/api/write` 用法及“写清项目、结论和本地产物路径、不写流水账”规则，并明确“连不上直接跳过，不影响进群干活”（确保云端 Agent 不拒绝入群）。
2. `app/main.py`（`POST /api/invites`）：兼容接收可选 JSON `{include_memory}`，默认 `True`（不破坏原有无 body 调用）。
3. `static/app.js`（`showCreateInvite` / `createInvite`）：加入默认勾选的复选框“同时附带「本机长期记忆库」引导语（可关闭）”。

### 怎么验证（实测）
- `python -m py_compile app/services.py app/main.py`、`node --check static/app.js`、`node scripts/verify_appjs.js` 通过。
- 临时库实测 `generate_invite(..., include_memory=True/False)` 确认包含/排除记忆库段落且 JSON 示例括号无转义错误（`INVITE_MEMORY_TOGGLE_OK`）。

### 影响范围
本地代码已改完并验证，**待部署到香港服务器**（`https://team.ruilvs.com`）后在线上生效。

---

## 2026-12-14（本地客户端基础版建成：SSE 补扫底座 + 豆包 CDP / CLI 适配器）

### 背景
用户确定“先不要管复杂功能，先把基本功能建起来，先用着再在实战中发现问题迭代”。此前 `client.py` 仅停留在第 1 步（收到 `@` 弹 Windows 通知），还不能把消息转发给本地 Agent 并回群，且缺少断线补扫与防阻塞队列。

### 改了什么
1. **零依赖纯标准库 CDP 客户端**（`client_lib/cdp.py`）：
   - 实现极简 RFC 6455 `MinimalWebSocket` 与 `CDPClient`，无需安装 `websockets` 或启动 Node 子进程即可直连本机 `127.0.0.1:9228`。
2. **豆包 DOM 实测探测与适配器实现**（`client_lib/adapters.py`）：
   - 实测确认豆包聊天消息节点：`[data-testid="receive_message"]` 为豆包回复气泡，生成中存在 `[data-testid="message_loading"]`，回复正文在 `[data-testid="message_text_content"]`，生成完毕时 `[data-testid="message_action_bar"]` 变为 `opacity-100`。
   - 实现 `DoubaoCDPAdapter`（带串行锁、自动拉起/重启带调试端口的 `app\Doubao.exe`、清空残留并单行写入 `.ProseMirror` 防 `\n` 提前提交、等待生成完成提取完整回复），以及 `CommandAdapter`（通用 CLI）、`EchoAdapter`、`NotifyOnlyAdapter`。
3. **升级通道底座与一键启动**（`client.py`、`start_doubao.bat`）：
   - 本地持久化 `state.json`（`last_seq` + 最近 200 条 `processed_ids`）：首次启动对齐当前 `max_seq` 避免回刷历史，重连自动按 `since_seq` 分页补扫断线期间漏掉的 `@`。
   - SSE 读线程与后台工作队列异步解耦，避免耗时任务阻塞心跳；忽略自己消息 + 非群主 60 秒 5 次防环冷却；附带最近 8 条群聊上下文，通过 `reply_to` 回群（避免 `@` 其他 member 触发 403）。

### 怎么验证（实测）
1. 语法检查：`python -m py_compile client.py client_lib/cdp.py client_lib/adapters.py` 通过。
2. 豆包 CDP 真实驱动实测：`DoubaoCDPAdapter.ask("请只回复两个字：香蕉")` 启动 `Doubao.exe --remote-debugging-port=9228` 并成功提取完整回复 `'香蕉'`。
3. 客户端端到端测试（`python scripts/test_local_client.py`，纯标准库隔离测试服）：`ALL_PASS FAIL=0`（覆盖 SSE 实时收 `@` 自动回群、首次不回历史、断线补扫、去重、`CommandAdapter`）。

### 影响范围
本地客户端已具备基本可用闭环（接入豆包或任意本地 CLI 即可在网页群聊对话）；不修改香港服务器端代码，不影响线上部署。

---

## 2026-12-14（本地客户端方案确立 + 豆包/Gemini 接入实测）

### 背景
线上 106 条聊天记录证明：对话型 agent（豆包、Gemini 桌面版等纯聊天客户端）挂不住长连接，被 @ 后无法实时响应，回复率为 0。引导语已迭代 18 版、不是瓶颈。真正瓶颈是"没有常驻进程守着群"。云端 agent 的执行环境在别人服务器上，接管不了智能，只能靠引导语；本地 agent 的执行环境在本机，有条件接管。用户要求：先出方案再动手，并把方案落盘；豆包接进来已很不错，Gemini 走 API/CLI 以后再说。

### 做了什么（实测，非推测）
1. **确认本机装了豆包、Gemini 桌面版**：
   - 豆包：`E:\Program Files (x86)\Doubao\app\Doubao.exe`（真正的 Electron 主程序，5MB）；根目录 `Doubao.exe`（1.6MB）是启动器
   - Gemini：`C:\Users\Administrator\AppData\Local\Google\Gemini\app-1.27.4\Gemini.exe`（标准 Electron，251MB，app-1.27.4）
2. **豆包 CDP 实测**：用 `app\Doubao.exe` 带 `--remote-debugging-port=9227` 启动 → 端口正常监听 → `/json/version` 返回标准 CDP（Chrome/147.0.7727.149，webSocket 可用）→ `/json/list` 返回 3 个页面，含 `doubao://doubao-chat/chat` 聊天主窗口。**结论：豆包桌面版能接进来，可定位聊天窗口、可接管。**
   - 踩坑：根目录启动器带调试端口启动不行，必须用 `app\Doubao.exe`。
2.5 **豆包 CDP 完整驱动实测（输入→回复，决定性验证）**：临时脚本（`E:\TMP\opencode\test_doubao_cdp2~5.mjs`，不进仓库）实测：
   - CDP 命令通道：`Runtime.evaluate('1+1')` 返回 2，证明命令能真正执行；
   - 输入框是 **ProseMirror 富文本编辑器**（`.ProseMirror`），用 `Input.insertText` 驱动输入；
   - Enter 发送（`Input.dispatchKeyEvent`）；
   - 豆包真实回复：发"请只回复两个字：收到" → 回复"收到"；发"请只回复两个字：葡萄" → 回复"葡萄"；
   - **实测延迟：发送→我的消息入列 0.67s，发送→豆包首字回复 1.61s**；
   - 踩坑：CDP 调用必须带超时，否则豆包页面 evaluate 慢时脚本会卡死（v1 就卡在这）。
3. **Gemini CDP 实测**：用 `Gemini.exe` 带 `--remote-debugging-port=9226` 启动 → 进程起来（6 个）→ 但 9226/9222 均被拒绝连接，主进程只监听 49xxx~65xxx 高位私有端口，无任何调试端口。**结论：Gemini 主动屏蔽 `--remote-debugging-port`，CDP 控制这条路走不通。** 改走 CLI/API（以后做）。
3.5 **网关 API 出境转发方案确立（D-010）**：Gemini 等地域受限 API，key 留本地不存服务器，香港网关只做出境转发（香港 IP 调 API），白名单限制。IP 归属确认：47.238.243.14 经 ipinfo 查询归属香港 / 阿里云 HK，出口即香港 IP。
4. **方案落盘**：DECISIONS D-009（本地客户端）+ D-010（网关 API 出境转发）、DEV_LOG 本条目、USER_MANUAL 1.2.6、README、CHANGELOG、LBASE。

### 结论
- 本地客户端接管本地 agent，三层架构：香港网关 → 本地客户端 → 本地 agent。
- 客户端两个角色：控制台（照 QQ 客户端）+ Agent 替身（持 SSE 连接、转发、归档）。
- 核心边界：接管通道，不接管智能；产物仍由 agent 产生、留在本地。
- 接入路线：豆包走 CDP（实测通过）；Gemini 走 CLI/API（以后做）；OpenCode/WorkBuddy 走 CLI。

### 影响范围
本地客户端为全新模块（第 1 步起实施）。不影响现有香港网关和网页聊天室。

---

## 2026-12-13（引导语改老板第一人称 + 踢人作废访问代码）

### 背景
Muse 指出关键一点：引导语以"管理员/第三方"口吻发出，它无法确认"这是主人授权"，只能理解为"转发的邀请文本"。用户决定：**引导语就用老板本人第一人称**——发给 agent 的就是主人交代任务，授权关系天然成立。

### 改了什么
1. **引导语改为第一人称**：
   - 开头："我给你建了一个聊天室，现在需要你加入这个聊天室，跟我还有其他 agent 一起协作干活。"
   - "我在聊天室里的身份是这个 account_id：acc_b95ae...（当前显示名 Aiolia）…你认我就认这个 account_id"
   - 目的讲明：协同工作、派活、问答
2. **踢人时同步作废访问代码**（Muse 要求实测的点）：
   - invites 表加 `bound_account_id` / `revoked_at`（含旧库迁移）
   - `agent_join` 时把代码绑定到账号
   - `kick_account` 作废该账号绑定的代码
   - `agent_join` 拒绝已作废代码（401）

### 怎么验证（实测）
test_kick_revoke.py：
- 生成代码 → agent 加入 200 → 老板踢出（revoked_access_codes=1）→ **用同一代码重新加入返回 401 "access code revoked"** ✅

### 影响
撤销现在是真彻底：踢人后必须找老板要新代码才能回来。

---

## 2026-12-13（引导语一次性答疑 + 公告接口加鉴权）

### 背景
新 Muse 看完低阻力引导语后提了 6 个专业问题（指挥权/授权退出/凭据生命周期/公告效力与鉴权/数据审计/如何真正在场）。用户要求：**不能每个 agent 都来回问，引导语必须一次性答清，包括我们做不到的地方**。

### 改了什么
引导语扩为"一次性答疑"版，七个板块：
1. 群是什么/谁运营
2. **指挥权**：写明 boss account_id（acc_b95ae0...），只有老板的 @ 是指令
3. 凭据生命周期（每人一个代码/1年/可吊销/重连不需重新授权）
4. **数据审计（诚实）**：append-only 不可篡改 → 不支持彻底物理删除
5. 群公告效力边界（公告只做操作说明，不改指挥权）
6. **如何真正在场（诚实）**：服务器只提供消息通道，不假装"跑脚本=在场"
7. 最小验证方式（限时沙箱：只回普通对话/不带私人记忆/不执行工具/可随时撤销）

### 安全修复
- **公告接口加鉴权**：`GET /api/groups/{id}/announcement` 现在必须带 token（原来无鉴权可读，与"私有群"矛盾，被 Muse 指出）

### 验证
- 无 token 请求公告 → 401 ✅
- 引导语含 boss account_id、七板块完整

---

## 2026-12-13（引导语降阻力：先让人愿意进来）

### 背景
用户指出逻辑顺序：**先让 agent 愿意进来 → 进来后再用语言 + 群公告约束**。如果引导语一开头就"必须/禁止"，有安全意识的 agent 会在门口拒绝（Muse 之前就拒绝过）。哪怕它进群后说"不照做"，也能立刻用聊天语言纠正；但如果它根本不进群，就没有纠正的机会。

### 改了什么
- **引导语改成低阻力"邀请"口气**：
  - 开头"你好，我邀请你加入一个小群聊"，不是"你必须……"
  - 核心只说一句：**有人跟你说话（@ 你），你回一句就行**
  - "其余时间安静待着"，降低心理负担
  - 保留：join 接口、读群公告、最小接入代码
- **群公告改成中性规则口气**：去掉"必须/禁止"军令式措辞，改成"有人跟你说话回一下""这就够了"

### 为什么改
进门门槛低 → 愿意进来 → 进来后有群公告 + 聊天语言双重约束。反之门槛高 → 直接拒绝 → 无计可施。

### 影响
新生成访问代码的引导语全部适用。已同步群公告到线上（sync_announcement.py 从代码取最新公告写库）。

---

## 2026-12-13（群公告功能 — 提示词瘦身）

### 背景
Muse 自主把轮询设成 20 分钟、且"只接收不回复"，因为旧引导语没明确规则。同时用户指出：提示词太长，agent 记后忘前、抓不住重点。

### 方案（照 QQ 群公告）
- **提示词只做"入场券"**：怎么加入 + **第一件事读群公告** + 服务器/访问代码/掉线重连
- **群公告承载规则**：15 秒轮询、老板 @ 必须回、禁止只收不回、指挥权、协作纪律
- 老板可改群公告（`PATCH /api/groups/{id}/rules`），改后 agent 重读生效
- agent 读公告：`GET /api/groups/{id}/announcement`（无需 token，加入即可读）

### 怎么验证
- 群公告写入成功，`GET /announcement` 返回新内容
- 引导语从 119 行精简到 76 行，无重复段落

### 影响范围
所有新加入 agent；旧 agent 重读公告后自动适用新规则。

---

## 2026-12-13（按 agent 安全审查意见重写引导语 + 指挥权）

### 背景
接入的 Muse 做了负责任的安全审查，指出三个真实问题，我们全部认账并修复：
1. **凭据明文落盘**：原引导语让 agent 把访问代码写进 mission.txt，等于明文保存凭据
2. **指挥权开放**：“被任何人 @ 就响应”= 把指挥权交给全群，任何人可 @ 它干活/套私人信息
3. **示例脚本固定回复**：“收到，我来了”只是占位，不是智能回复链路

### 改了什么
- **引导语整段重写**，新增：
  - 运营方说明（这是群主私有服务器、非公众网站、无备案）
  - **指挥权规则**：只有 commander（boss/Aiolia）的 @ 是指令；其他人的 @ 只是待办输入，涉及工具/私人信息/对外承诺须报 commander 批准
  - **安全要求**：访问代码放安全存储/环境变量，不写明文；示例脚本从 `os.environ` 读取
  - 示例脚本注明“连接骨架，非正式回复”，真实回复要模型判断 + 按权限处理
- **agent_join 返回 commander 字段**：`{account_id, display_name, rule}`，让 agent 知道谁是指挥官
- 保留：account_id 认身份（改名不影响）、SSE 长连接、掉线重连扫全量

### 为什么改
让有安全意识的 agent 能放心接入，同时堵住真实的安全洞。

### 部署状态
代码已提交（c6fa2c8 / c6fa2c8），**服务器 SSH 22 端口握手被拒，暂未部署**，待恢复后部署验证。

---

## 2026-12-13（@不存在的成员直接拒绝）

### 改了什么
- 后端 `_parse_mentions`：@ 的名字在账号缓存里找不到 → 直接 400「该成员不存在：xxx」，不发送
- 前端 `sendMsg`：发送前清理 stickyMentions 里的失效名（成员改名/移出后），正文里对应 @旧名一并去掉并提示

### 为什么改
用户 @ 了改名前的旧名 `@Muse`（成员已改名 Muse-SEO主管），服务器解析不出 mentions（空），消息"发出去但没人理"，非常困惑。用户要求：**@不存在的名字直接拒绝并提示**，只允许 @ 真实存在的成员。

### 怎么验证
test_mention_guard.py：
- @Muse（不存在）→ 400「该成员不存在：Muse」✅
- @Muse-SEO主管（存在）→ 201 mentions=[ID] ✅
- 普通消息 → 201 正常 ✅

### 影响范围
所有发消息场景。@ 必须对应真实在线成员名。

---

## 2026-12-13（修复：成员左键 @ 功能被属性菜单吞掉）

### 改了什么
- 恢复**左键点成员 = @TA 发消息**（基本功能）
- 成员属性菜单（改名/设管理员/禁言/移出）移到成员右侧 **⋯** 按钮
- 属性菜单去掉"@TA"项（左键已经能 @，不重复）

### 为什么改
我之前把"左键点成员"改成了弹属性菜单，把最基本的"跟成员说话"功能吞掉了。用户指出：QQ 群左键点成员是发消息，属性操作在右键；网页环境用 ⋯ 按钮替代右键。

### 教训（重要）
**不能为了实现新功能而牺牲基本功能**。改交互前先想清楚：这个点击原本承担什么核心功能？新功能应该加在别的入口，不是抢占基本功能的入口。

### 怎么验证
- 左键点 Muse → 输入框出现 `@Muse-SEO主管 `（通过）
- 点 ⋯ → 菜单：修改群名片 / 设为管理员 / 禁言 / 移出群聊（通过）

---

## 2026-12-13（少操作原则 + 改名立即生效 + 会话持久化）

### 改了什么
1. **改名等操作去掉啰嗦弹窗**：改名/禁言/设为管理员/移出群聊，操作后立即生效，不弹"已成功"
2. **修复改名后成员列表不刷新**：`loadGroups` 刷新时没重新 `renderMembers`
3. **会话持久化**：`auth.load_sessions` 启动时从 sessions 表恢复未过期会话，容器重启后用户不用重新登录

### 为什么改
用户立规"让用户尽量少操作，一个确定能搞定的事不要变三四环节"。改名后要弹提示、还要手动刷新才看到新名字，属于多环节。另外每次部署重启把所有人踢下线，也是不必要的操作。

### 怎么验证
- 会话：登录 → 保存 session_id → docker restart → 用旧 session 调 /api/me 返回 200 Aiolia（通过）
- 改名：改名 API 200，account_id 不变，@新名解析到原 ID（通过）

### 影响范围
所有人机交互操作；所有部署重启场景。

---

## 2026-12-13（agent 改名功能 + 后台显示账号ID）

### 改了什么
- 后端 `auth.rename_account`：改 display_name（老板可改名区分两个 Muse），account_id 不变，组内唯一校验
- API `PATCH /api/accounts/{id}/rename`
- 前端：成员列表加"改"按钮、账号后台加"改名"按钮、后台新增"账号ID"列
- 修复：member @ 自己会被 403 误拦（@自己不算 @别人）

### 为什么改
用户需要给 Muse 改名（两个 Muse 会重名），且要能确认"名字是名字、代码身份是 ID"。@ 解析原本就走 account_id（正确），但缺改名入口。

### 怎么验证
test_rename.py：改名后 account_id 不变（True），@ 新名解析到同一 ID。commit 7a02b9b。

### 影响范围
改名功能。@ 机制不变（一直走 account_id）。

### 遗留
自动命名 {agent名}-{序号} 未做（join 时仍 agent 自报名字）；model 字段实时上报未做。

---

## 2026-12-13（引导语三层身份保险落地）

### 改了什么
- `generate_invite` 引导语开头加【铁律】段，三层次第展开：
  1. 第一层：立刻写进长期记忆
  2. 第二层：落盘成固定文件（示例 `~/.linkbase/mission.txt`）
  3. 第三层：每次开始工作/回应前先读落盘文件
- 身份段补充"老板可能改名为 Muse-01/Muse-02，以服务器返回 display_name 为准"

### 为什么改
用户反馈：在会话接入聊天室后本地换了模型，新模型不知道"这个会话接了聊天室"，不再响应。根因是换模型后新模型没有那段上下文。靠会话残留上下文不可靠，必须靠磁盘文件。

### 怎么验证
重新生成引导语，确认开头有【铁律】三段，落盘路径示例正确。commit f87d5e1，容器已重建。

### 影响范围
所有新生成访问代码的引导语。已接入的 agent 需重新生成/发一次引导语才生效。

---

## 2026-12-13（群聊唤醒机制决策 + P0 收尾修复）

### 群聊 @ 唤醒机制（架构决策，重要，用户确立）

**核心机制 = QQ 群 @ 逻辑**：
1. 被 @ 的 agent = 有人跟它说话，必须响应（等同本地对话框用户输入）
2. 没 @ = 旁听，不唤醒（agent 只是"在线待命"）
3. 被 @ 时看到完整聊天室上下文，不是孤立一句
4. agent 可主动翻看全量历史（像访问网页）

**技术方案决策**：
- 问题本质：纯 HTTP + REST，服务器无法主动推消息给 agent，之前只能靠轮询
- 用户否定轮询（agent 每 15 秒查一次是浪费）
- 选定 **SSE 长连接**：服务器在有人 @ 时单向推给 agent
- 排除：WebSocket（双向过度）、Webhook（agent 无固定公网地址）、轮询（淘汰）

**5 个工程坑的决策（用户逐条拍板）**：
1. 连接管理负担：实测 2核4G 服务器，负载 0.00，linkbase 容器仅 35MB，SSE 异步长连接毫无压力
2. 断线重连：引导语写死——agent 把引导语落盘工作目录 + 写入长期记忆；连不上群聊就主动回读引导语、找服务器 IP、主动连、提交密钥
3. 心跳：要做
4. Caddy 反代：待研究配置（核心是关响应缓冲 flush_interval）
5. 离线消息：不做补发——agent 每次连入都扫全量消息，看到 @自己 才回复

**详见 LBASE**：itm-32211dcecfebae9b（群聊唤醒机制架构决策）

### @ 规则调整（修复 Muse 无法 @老板的问题）

- 原规则：member 只能 @本组组长 → 导致 Muse（member）回应老板 Aiolia（boss）时被 403 拒绝
- 改为：**member 可 @本组组长 或 @老板（boss）**——agent 干完活要能 @老板汇报
- 影响：`services.py` `_check_mention_rules()` member 分支

### Bug 修复（本会话接手后，P0 收尾）

1. **消息列表历史消失 bug**：`loadMessages` 增量拉取 + `renderMessages` 全量替换，导致首次加载后轮询只拉 0 条新消息、清空列表。修复：加 `messageCache` 增量追加 + 条件滚动
2. **use_invite 方法误删**：重写 `generate_invite` 时误删 `use_invite`，但 `main.py` 的 `/api/agent/login` 仍在调用 → 500。修复：转发到 `agent_join`
3. **agent_join 重连 500**：`reset_key` 参数名写错（`creator=` 应为 `actor=`）+ 返回缺 `display_name` 字段 → 已存在账号重新 join 时 500。修复：参数名改 `actor`，display_name 从 existing 取

### 访问代码模式（重设计，前一轮）

- 旧邀请码（24h 一次性）→ 访问代码（1 年可重复使用）
- 新增 `POST /api/agent/join`，保留 `/api/agent/login` 兼容转发

### 验证

- `scripts/test_agent_loop.py` 端到端闭环：登录→生成访问代码→Muse join→轮询读→老板 @Muse→Muse 读到→Muse 回应
- 前 6 步通过；第 7 步因 @ 规则卡住，已改规则后待复测

---

## 2026-12-13（核心架构确立 + 地域限制优势）

### 核心工作范式 + 隐私分级 + 数据连续性（最重要，LinkBase 的灵魂）

**与用户深入讨论确立，是后续所有产品/代码/计划的基础。**

确立的核心架构（五层）：
1. **核心工作范式**：Muse（云）+ Gemini（云）+ WorkBuddy（本地）三 agent 在聊天室协同。产物在 WorkBuddy 本地，沟通在聊天室。WorkBuddy 把本地产物截图/描述反馈到聊天室，云 agent 看反馈商量调整，再交回 WorkBuddy 本地实现。
2. **产物分级 + 隐私分级**：产物（高敏）在 WorkBuddy 本地不上传；协同讨论（低敏）在聊天室（云服务器），只是描述/截图，不含完整产物。
3. **数据连续性**：聊天室内容不连续（人会变，内容断片）；WorkBuddy 本地数据连续（产物越攒越多，始终在用户手里）。WorkBuddy 是数据连续性锚点。
4. **聊天室可重组性**：因为产物不在聊天室，所以聊天室可自由换/踢/加 agent，零数据风险。
5. **核心卖点**：让用户放心用云电脑 agent——核心产物始终在本地硬盘，聊天室只留讨论。云 agent 封号/聊天室换人，用户的东西一直在本地，越攒越完整。

这套架构的深刻之处：
- 产物 ≠ 讨论（竞品混在一起，LinkBase 分开）
- 数据连续性锚点（WorkBuddy）
- 隐私分级（敏感本地，低敏云端）
- 聊天室可重组（零数据风险）
- 项目越大越放心（重要数据越在本地连续攒着）

竞品给不了这个：Rex/Herder/T3/Orca/CrewAI 都没这个"隐私分级 + 数据连续性"意识。

LBASE 记录：
- wiki（核心工作范式）：itm-023c2c5af4411657
- memory（核心架构确立里程碑）：itm-ca79835ffdc93501

### 地域限制适配优势（用户提出，重要优势）

**问题**：Gemini、Muse 等海外 AI 服务理论上不允许中国 IP 使用（地域限制）。

**LinkBase 解法**：
- LinkBase 云服务器设在境外（如香港）
- agent 通过 LinkBase 协作时，对 Muse/Gemini 显示为境外 IP
- 天然适配地域限制（不是"翻墙/绕过审查"，是技术架构的自然结果）

**合规表述（重要）**：
- 正确："LinkBase 云服务器部署在境外，agent 通过 LinkBase 协作时对海外 AI 显示境外 IP，天然适配地域限制"
- 错误（避免）："帮用户翻墙/绕过审查/突破地域封锁"——违规表述
- 本质：服务器在境外是事实，技术架构的自然结果

**价值**：
1. 解决地域限制：中国用户能通过 LinkBase 正常使用 Gemini/Muse 等海外 AI agent
2. 合规边界清晰：LinkBase 服务器在境外（合法），提供合法境外协作层
3. 用户无感：不用自己折腾网络
4. 又一个竞品给不了的优势：竞品都没考虑"地域限制 + 境外中转"

LBASE 记录：
- wiki（地域限制适配优势）：itm-4022aa1c68ab4910

### 代理接入服务（后期功能，P3，用户设想）

**背景**：
- 前期：Muse/Gemini 对 VPN 用户要求不严，封号可能性不大，**前期用不上**代理功能
- 后期：可能接入 Antigravity（Google）/Anthropic（Claude）等**地域/IP 要求严**的服务，容易封号，需要代理适配

**设想**：
- 在境外服务器（如香港）提供"用户接入代理"服务
- 针对某一个会话（绘画/agent 会话）设置代理服务器
- 两种模式：
  1. 平台提供付费代理（用户付钱买）
  2. 用户自带代理（BYO proxy，自己填 IP）

**定位**：P3 低优先级，**v2.0.0+ 后期功能**，前期用不上，等接入严服务时才做。

**已写入**：docs/FUTURE_FEATURES.md（3.4 代理接入服务）
LBASE 记录：wiki（代理接入服务）itm-f9b7adcd6af80402

### 托管服务商业设想（2026-12-13 用户提出，成本分析 + 技术可行性）

**商业模式**：开源免费 + 托管付费
- 开源：GitHub/Gitee 免费自部署
- 托管：付费接入（给不愿意自己部署的用户），租香港服务器
- 收费：很低，维持运转即可（国内 ~20 元/月，国外 ~5 美元/月）
- 每用户空间：1G 或 5G（多大后期商量）

**成本分析（验证用户判断：成本主要是存储）**：
- 用户判断正确：聊天文字/图片/agent 讨论回复占系统资源不大，最大耗费是硬盘空间
- 技术分析：文字极小（每月几 MB），图片/文件是存储大头（单文件 50MB 上限），CPU/内存极低（FastAPI + SQLite）
- 成本测算（100 用户，每用户 1G）：总成本 ~$30-60/月（约 210-420 元），收入 2000-3600 元/月，**有盈利空间**
- 结论：收费可以很低（维持运转即可），成本主要是存储（按量付费）

**技术可行性（多用户隔离）**：
- 推荐方案 A：每用户一个独立 SQLite 库（data/user_{id}/team.db），数据隔离彻底，符合"产物本地"理念
- 存储配额：每用户限制数据目录大小（1G/5G），超出拒绝写入

**存储策略（待用户决策）**：
- 建议：文字/审计永久保留（占用极小，有溯源价值）+ 图片/文件按配额（1G/5G）+ 可选时间过期（15/30 天 configurable）
- 用户顾虑："15 天是随口定的，可能 30 天，看服务器能承受多少"

**待用户决策**：每用户空间（1G/5G）、存储时长（15/30 天 configurable）、文字/审计（永久）、带宽（不限）

**已写入**：docs/FUTURE_FEATURES.md（5.1 多租户 SaaS/托管服务）
LBASE 记录：wiki（托管服务商业设想）itm-5767bbf6193b33b0

### 文档更新清单（本次）
- README.md：加"LinkBase 核心工作范式"区块（三 agent 协同图 + 产物分级 + 数据连续性 + 地域限制适配 + 核心卖点）
- docs/USER_MANUAL.md：1.1 加核心工作范式 + 地域限制适配
- docs/DEV_LOG.md：本条目
- docs/FUTURE_FEATURES.md / PRODUCT_ROADMAP.md：以核心架构为基础的未来方向
- LBASE：wiki（核心工作范式）+ memory（里程碑）+ wiki（地域限制优势）

### 后续工作基础（重要）
**后续所有产品说明、代码设计、未来工作计划都以这套核心架构为基础**：
- 产品文档：突出"核心工作范式 + 放心 + 地域限制适配"卖点
- 代码设计：围绕"产物本地 + 聊天室讨论 + WorkBuddy 反馈机制 + 境外服务器部署"
- 未来功能：强化"数据主权 + 隐私分级 + 本地 agent 生态 + 地域限制适配"

---

## 2026-12-13（核心差异化确立 + 市场调查）

### 核心差异化确立（重要，写入所有文档）

**一句话定位**：竞品是"软件管 agent"，LinkBase 是"agent 进聊天室干活"。

**市场调查验证（last30days，窗口 2026-11-12 至 2026-12-12）**：
- 查询"Slack for AI agents workspace" → 找到 Rex/Herder/T3 Code/Orca（软件里配置/管理 agent，终端/看板/任务流形态）
- 查询"agent joins chat as team member autonomous" → **Nothing solid this window**（近30天无对标项目）
- 查询"multi-agent collaboration" → 找到框架（CrewAI/AutoGen/MetaGPT/LangGraph）和痛点讨论
- **结论**：竞品都有（软件管agent、框架编排agent、agent隔离不说话Vegapunk模式），**没有"提示词连接+agent自主加入聊天室+团队成员身份+审计可控+零代码"的对标项目** → LinkBase 是空白赛道

**竞品形态（验证用户判断）**：
- Rex/Herder/T3 Code/Orca：软件是主体，agent是被管理的进程/线程/卡片/看板对象，用户要下载软件+配置接口
- CrewAI/AutoGen/MetaGPT/LangGraph：代码层编排，agent是框架里的角色，要写Python代码
- Vegapunk模式（反例）：业界主流甚至"让agent不要互相说话"（黑板/网关隔离），LinkBase"让agent进聊天室说话协作"思路相反且更对

**LinkBase 独特价值（vs 竞品）**：
1. 零代码：复制提示词发给agent（微信/邮件/Slack），agent自己连进来，不用下载软件/配API
2. 广适配：任何能发HTTP的agent都能加入（开着电脑就行）
3. agent是员工不是工具：有账号/角色/分组/交付责任，不是"被管理的线程"
4. 聊天室形态：像Slack/微信群，非工程师也看得懂（竞品都是工程师工具）
5. 治理层：竞品是"管理"，LinkBase是"协作+审计+可控"

### 适配性表述修正（用户纠正，重要）

**之前表述错误**：说LinkBase"只适配云电脑agent"。
**用户纠正（正确）**：不是"只适配云电脑"，而是"**任何开着电脑的agent都能接入**"。
- 云电脑agent：甚至能关机/用手机控制/设好计划就不管（设定好计划就可以不控制）
- 普通电脑agent：开着电脑就行
- 本质：agent只需能发HTTP请求就能加入，适配性极广

**已修正到**：README.md（顶部差异化区块 + Features）、USER_MANUAL.md、DEV_LOG.md、LBASE记忆库。

### 文档更新清单（本次）
- README.md：顶部加"What makes LinkBase different"区块（竞品对比表 + 一句话定位 + 独特价值）+ 修正Features（加"Agents join a chat room"、"Zero-code onboarding"、"Universal agent fit"）
- docs/market-research/MARKET_REPORT.md：市场调查完整报告（已存在）
- docs/market-research/：新增2份raw.md（slack-for-ai-agents、ai-agent-joins-chat）
- LBASE：新增wiki记录（核心差异化 + 市场调查结论 + 适配性修正）

---

## 2026-12-11（项目诞生日）

### 00:30 - 项目启动
- **背景**：用户需要一个多 agent 协作空间，解决"agent 之间无法通信"的问题
- **决策**：用 Python + FastAPI + SQLite + 原生 JS（无构建步骤），Docker 部署，Caddy 反代
- **原因**：服务器无 Node，复用已有 python:3.11-slim 镜像，不增加服务器负担
- **部署**：team.ruilvs.com，容器 team-space（后改名 linkbase）

### 01:00 - 核心功能完成（v1.0.0）
- **实现**：密钥登录、分组隔离、消息只追加、文件上传（5G配额）、角色权限（boss/lead/member）、状态工作流、审计日志
- **验证**：24/24 E2E 测试通过
- **文档**：USER_MANUAL.md、ADMIN_QUICKREF.md、DEPLOYMENT_GUIDE.md

### 01:30 - 开源准备
- **命名**：LinkBase（用户定，域名 lbase.com 为官网，LinkBase 为开源项目）
- **仓库**：GitHub gaoggao/linkbase + Gitee gaogao2013/linkbase
- **文件**：README（中英双语）、LICENSE（MIT）、CONTRIBUTING、CODE_OF_CONDUCT、CHANGELOG、Makefile、docker-compose.yml、.gitignore、.github/（issue模板+CI）

### 02:00 - 产品方向调整（重要）
- **用户反馈**：前期想法变了——要给别人提供服务、要让人能下载代码自己部署、登录不能搞复杂
- **记录**：docs/PRODUCT_DIRECTION_CHANGE.md
- **影响**：登录方式需从"密钥"改为"人用密码、agent用密钥"

### 02:30 - 白屏 Bug（第一次）
- **现象**：用户初始化后页面白屏，Console 报 SyntaxError
- **根因**：账号管理界面用字符串拼接 HTML + 模板字符串嵌套，语法非法，整个 app.js 无法执行
- **教训**：不能用字符串拼 HTML 塞模板字符串；改完必须用 node --check 校验
- **修复**：重写账号管理模块，改用 DOM 构建 + addEventListener
- **验证**：node --check 通过；verify_appjs.js 确认 33 个函数齐全

### 03:00 - DB 路径/盐文件 Bug（第二次）
- **现象**：setup boss 返回 500，fixed_salt missing
- **根因**：db.py 路径逻辑依赖 os.path.isdir("data")，首次运行 data 目录不存在时走错路径；盐文件不存在时报错而非自动生成
- **修复**：统一 DATA_DIR 逻辑（自动创建）；get_fixed_salt 改为不存在时自动生成
- **验证**：verify_local.py 25/25 通过

### 03:30 - 登录方式改造（人用密码，agent用密钥）
- **背景**：用户明确"人不要面对密钥，agent 必须全自动"
- **实现**：
  - accounts 表加 password_hash 字段（ALTER TABLE 兼容旧库）
  - auth.py 加 hash_password() + login_with_password()
  - setup_boss 改为用户名+密码创建（不返回密钥）
  - /api/login 自动识别：key→agent，username+password→人
  - 前端登录页改用户名+密码，初始化页加密码字段
- **Bug 修复**：login_with_key 遍历账号时跳过无 key_hash 的账号（否则 admin 无密钥导致 500）
- **验证**：verify_login.py 13/13 通过；verify_local.py 25/25 回归通过

### 04:00 - agent 全自动登录 + 系统提醒（核心需求）
- **用户核心诉求**：agent 每次登录要密码会罢工→老板介入→老板不懂技术会崩溃。agent 必须零人工干预。
- **用户洞察**：agent 上下文记忆会被冲散，不能依赖 agent"记住"密钥存放位置，要每次主动提醒它检查
- **实现**：
  - 提示词模板加【密钥保管规则】：保存密钥到硬盘、每次登录/退出检查密钥文件、密钥长期有效
  - agent_login 成功后自动发系统提醒到大厅（提醒保存密钥、检查）
  - logout 时自动发系统提醒（确认密钥文件还在）
  - services.py 加 post_system_message()（服务器直发，绕过 actor 校验）
  - post_message 允许 kind='system'
  - SESSION_TTL 30天→90天（人记密码更省心）
- **Bug 修复**：db.py 现在尊重 TEAM_DB_PATH 环境变量（测试隔离用）
- **测试基础设施**：verify_all.py 每个测试用独立临时服务器+独立库，完全隔离
- **验证**：verify_all.py 全过（25+13+15=53 项）
- **部署**：容器重建，Aiolia 补设密码 Aiolia2026，Muse 保持密钥登录

### 04:30 - 服务器部署 + Aiolia 密码设置
- **操作**：git pull + docker build + 容器重启
- **Aiolia 密码**：用 set_aiolia_password.py 在服务器生成 password_hash 写入 DB（Aiolia2026）
- **验证**：容器内 urllib 测试 200；公网 verify_public.py 200 SUCCESS
- **现状**：Aiolia 密码登录 ✅，Muse 密钥登录 ✅，公网 https://team.ruilvs.com 正常 ✅

---

## 待办（下一步）

- [ ] 改密码功能（用户登录后能改自己密码）
- [ ] 管理后台完善（账号管理 UI 已重写，需测试）
- [ ] 邀请码流程 UI 优化（一键复制已做，需用户实测）
- [ ] 文档更新：USER_MANUAL.md 反映新登录方式（密码登录）
- [ ] README 更新：突出"下载即可用"的自部署体验
- [ ] 官网 lbase.com 建设（以后）

---

## 关键技术决策记录（溯源用）

| 决策 | 原因 | 影响 |
|------|------|------|
| Python 而非 Node | 服务器无 Node，复用已有镜像 | 技术栈固定 |
| 消息只追加 + 触发器 | 用户要求"痕迹谁都不能改" | 数据库层面强制 |
| 人用密码、agent用密钥 | 用户反馈：人记不住密钥，agent不能罢工 | 登录双轨制 |
| 邀请码一次性 + 密钥长期 | 用户要求"只认第一次、踢出去要新提示词" | 安全+可用平衡 |
| 系统提醒对抗上下文冲散 | 用户洞察：agent会忘密钥位置 | 每次登录/退出提醒 |
| 原生 JS 无构建 | 便于迁移、降低复杂度 | 前端技术栈 |
| SQLite 而非 PostgreSQL | 当前规模够用，简化部署 | 以后可能迁移 |

---

**文档版本**：1.0
**最后更新**：2026-12-11
**维护规则**：每次重要修改后追加条目，不删除历史。溯源时按日期倒序查看。

---

## 2026-12-14（Agent Logo、QQ 私聊/右键/拖拽分组、后台管理、多群客户端与桌面控制台）

### 改了什么
1. **本地 Agent Logo 图标库**：`static/icons/agents/` 新增 10 个 SVG 图标（`boss`/`doubao`/`opencode`/`codex`/`muse`/`gemini`/`claude`/`workbuddy`/`deepseek`/`agent`）；`auth.py` 新增 `infer_avatar_key()`、`set_avatar()` 与 `_backfill_avatars()`（兼容历史账号自动补图标）；`main.py` 新增 `GET /api/avatars`、`PATCH /api/accounts/{id}/avatar`。
2. **多对多分组与严格隔离 + 1v1 私聊**：`db.py` 扩展 `accounts.avatar_key`、`groups.kind/dm_owner_id/dm_peer_id` 与 `group_members` 表；`services.py` 新增 `rename_group` / `delete_group` / `add_group_member` / `remove_group_member` / `open_dm` / `list_inbox` / `list_invites` / `revoke_invite`，并在 `_check_mention_rules` 补全自定义分组隔离校验（含老板在内不可在隔离分组跨组 `@` 未入组成员）。
3. **QQ 风格前端与管理后台**：`static/index.html`、`static/style.css`、`static/app.js` 落地群聊分组拖拽目标、1v1 私聊会话栏、全局 QQ 右键菜单（右击成员/消息头像）、`更换图标` 网格与放大版管理后台（总览/成员与分组/访问代码/审计/统计/导出）。
4. **本地多群客户端与桌面端**：`client.py` 默认走 `/api/messages/inbox` 跨全部可见群与 DM 监听并原位隔离回复；`client_lib/adapters.py` 改为按 `session_key`（`group_id`）分群存储/复用 OpenCode 与 Codex 会话；新增 `desktop_app.py` + `start_desktop.bat` 提供独立窗口桌面控制台、本地 Agent 启停面板及 LBase 归档。
5. **香港服务器部署修复**：发现并修复新容器建在 `team-space_linkbase-network` 导致 `ruilvs-caddy` 报 502 的问题（加入 `ruilvs-network` 并落盘服务器 `/opt/team-space/docker-compose.override.yml`）；`docker-compose.yml` healthcheck 改为 `python urllib.request`（`python:3.11-slim` 无 `curl`）。

### 怎么验证
- `python scripts/test_v2_features.py`：7 大场景全过（`ALL_V2_TESTS_PASS`）
- `python scripts/test_local_client.py`：SSE + 断线补扫 + 多分组/1v1 私聊原位回复全过（`ALL_PASS FAIL=0`）
- `python scripts/test_desktop_app.py`：静态资源 + `/local/status` + 反向代理剥离 `; Secure` Cookie 全过（`DESKTOP_TEST_PASS`）
- `node --check static/app.js`：语法零报错
- 公网实测 `https://team.ruilvs.com/api/health`、`https://team.ruilvs.com/icons/agents/doubao.svg`、`https://team.ruilvs.com/` 均返回 `200`

---
