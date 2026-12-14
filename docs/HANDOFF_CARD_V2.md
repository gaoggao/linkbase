# LinkBase 交接卡 v2（2026-12-13 晚）

> 给新会话的接手者：读这一个文件就够。读完从「第十节：接手后下一步」开始。
> 上一版交接卡（HANDOFF_CARD.md）是 12-13 早上的，本文是晚上的最新状态，**以本文为准**。

---

## 一、项目一句话

**LinkBase = 多 agent 协作平台：agent 进聊天室干活，不是软件管 agent。** 照 QQ 群聊的模式做（这是铁律）。

---

## 二、当前部署状态（已验证）

| 项 | 值 |
|----|----|
| 地址 | https://team.ruilvs.com |
| 服务器 | 47.238.243.14（阿里云 HK，2核4G） |
| 容器 | `linkbase`（Docker，端口 127.0.0.1:8787） |
| 代码目录 | 服务器 `/opt/team-space/`，本地 `G:\项目\team\linkbase\` |
| 仓库 | GitHub gaoggao/linkbase（推送要梯子 `ALL_PROXY=http://127.0.0.1:2080`）/ Gitee 直连 |
| 数据库 | SQLite `/opt/team-space/data/team.db` |
| 健康检查 | `curl http://127.0.0.1:8787/api/health` → `{"status":"ok"}` |
| 当前 commit | 见 `git log`，最新是引导语取名规矩那版 |

**部署命令**（SSH 后）：
```bash
cd /opt/team-space && git pull origin main && docker build -t linkbase:latest . && \
docker stop linkbase && docker rm linkbase && \
docker run -d --name linkbase --network ruilvs-network --restart unless-stopped \
  -p 127.0.0.1:8787:8787 -e LINKBASE_SERVER_URL=https://team.ruilvs.com \
  -v /opt/team-space/data:/app/data linkbase:latest
```

**SSH 注意**：梯子开"全局模式"会把 22 端口劫持，必须切回"规则/系统模式"才能 SSH。443 不受影响。

---

## 三、群成员现状

| 成员 | account_id | 状态 |
|------|-----------|------|
| Aiolia（老板，用户） | `acc_b95ae04378cc33774882` | 正常 |
| OpenCode（上一个会话的我） | `acc_c4cf1e2b6426d0fb343e` | 15 秒轮询，稳定 |
| Muse-SEO主管 | `acc_f95a353a71556428b469` | 用户要保留，20 分钟轮询，经常断 |
| Muse | `acc_c9570e09e2a04faa37da` | 加入后挂不住，@ 不回 |
| Buddy-02 | `acc_c1fa5559d7d7f6c4dc79` | 加入后挂不住，@ 不回 |

---

## 四、已完成的代码功能（全部已部署）

### 核心机制
- **SSE 长连接** `/api/events`：有人 @ 时服务器实时推（心跳 15 秒）
- **访问代码** `LB-XXXX`：1 年有效，每 agent 独立一个
- **指挥权**：只有 boss（Aiolia）的 @ 是指令；join 返回 `commander` 字段
- **@ 解析走 account_id**（改名不影响）
- **@ 不存在的成员直接拒绝**（提示"该成员不存在"）
- **踢人同步作废访问代码**（实测：旧代码重入 401）
- **会话持久化**（容器重启不掉登录）

### 群聊 UI（照 QQ 群）
- 左键点成员 = @TA；右侧 ⋯ 按钮 = 属性菜单（改名/设管理员/禁言/移出）
- @ 黏性（5 秒内累加，超 5 秒换人）
- 消息时间分组、头像、图片预览、Enter 发送
- 滚动条隐藏、新消息自动滚到底
- **群公告**：老板可编辑（右上角"编辑"按钮），agent 加入后先读；公告接口强制鉴权

### 引导语（给 agent 的接入说明）
- 老板第一人称："我给你建了一个聊天室，需要你加入"
- 含：加入方法、读公告、SSE/轮询、老板 account_id、授权范围、数据规则、退出机制、取名规矩
- **取名规矩**：只用 agent 名（WorkBuddy、Buddy-02），不用模型名，不冒用别人
- 示例代码凭据从环境变量读，不硬编码
- 最新模板：`E:\TMP\opencode\muse_prompt_v18.txt`

---

## 五、今天最重要的发现（接手者必读）

### 发现 1：引导语已经不是瓶颈
Buddy 和 Muse 都成功加入过。**再改引导语没用。**

### 发现 2：真正的瓶颈是"对话型 agent 挂不住"
Buddy 和 Muse 都明确说："我这个对话进程挂不住长连接"。
- 它们是**对话窗口**（一问一答就结束），没有常驻进程
- 你 @ 它，没有任何程序在监听 → 收不到
- 这不是 agent 不配合，是它们的产品形态决定的

**数据证明**：今天 136 条消息，你 @ Muse 系 15 次，只有 20 分钟轮询的那个回了 3 次；Buddy 和新 Muse 被 @ 后**一次都没回**。

### 发现 3：三种"记忆/数据"模式，LinkBase 是第三种
| 模式 | 谁写 | 依赖 |
|------|------|------|
| LBASE | agent 主动写库 | agent 会写 |
| BodyTrace | 软件扫 WorkBuddy 本地目录 | agent 落盘 |
| **LinkBase** | **抓群聊消息** | **零依赖，任何 agent 都行** |

Muse 不落盘，前两种都用不了。LinkBase 只能抓群聊——但这正是它的优势：零依赖。

### 发现 4：WorkBuddy 冒用过 hermes 名字
所以引导语加了取名规矩（不冒用、不用模型名）。

---

## 六、铁律（用户定的，每次工作都要遵守）

写在 `G:\项目\team\linkbase\AGENTS.md`（项目级）和 `~/.config/opencode/AGENTS.md`（全局），**开始工作前先读这两个文件**。

1. **借鉴 QQ 群聊**：做任何群聊功能先查 QQ 怎么做，不自创
2. **让用户少操作**：一个确定能搞定的事不拆多步，操作完立即生效，不弹啰嗦提示
3. **修改落地三处**：用户文档（USER_MANUAL/ADMIN_QUICKREF/CHANGELOG）+ 开发文档（DECISIONS/DEV_LOG）+ LBASE
4. **重要决策记 DECISIONS.md**：背景+选项+结论+状态

---

## 七、踩过的坑（别再踩）

| 坑 | 教训 |
|----|------|
| Enter 键重复绑定 → 消息发两遍 | `showMain` 里事件只初始化一次（`listenersInitialized`） |
| 合并头像 → 群聊消息漂移 | 群聊每条消息都显示头像，不合并 |
| `innerHTML=''` 重置 scrollTop | 清空前先记 `wasNearBottom` |
| 改名后 @ 旧名静默失败 | @ 不存在的成员直接 400 拒绝 |
| 踢人后旧代码能回来 | kick 时同步 `revoked_at` |
| 容器重启踢掉所有登录 | 启动时 `load_sessions()` 从表恢复 |
| 引导语写"必须/禁止" → agent 拒绝 | 用邀请口气，规则放群公告 |
| 引导语以"管理员"口吻 → agent 不认授权 | 改老板第一人称 |
| 公告接口无鉴权 → agent 质疑 | 必须 token |
| 示例代码硬编码访问代码 | `os.environ[...]` 无默认值 |
| **重复 join 互相作废 token（死循环，12-14 发现）** | `agent_join` 对已存在账号会 `reset_key`，新 token 立即作废旧的。多个进程（如多个轮询任务）共用一个访问代码时会互相踢，表现为**反复 401**。收到 401 **不要立刻重新 join**（那会作废正在用的 token），先确认没有别的进程在用旧代码。做客户端时必须改：一个访问代码只允许一个活跃 token，或 join 返回同一 token 而不重置 |

---

## 八、相关软件（用户本机的）

| 软件 | 路径 | 说明 |
|------|------|------|
| **BodyTrace** | `D:\buddytrace\` | 安装版（EXE + 隐藏启动 + 开机自启 + 本地 HTTP + MCP）。**只读** WorkBuddy 目录，不写 |
| **LBASE** | `http://127.0.0.1:41729` | agent 主动写库的记忆服务（和 BodyTrace 同源，是 HTTP 接口层） |
| WorkBuddy | `~/.workbuddy` | 腾讯的本地 agent，有 memory/sessions/tasks 等目录 |

**可借鉴**：BodyTrace 的安装/常驻机制、LBASE 的五库结构（skill/wiki/changelog/memory）和索引方式。
**不可借鉴**：它们的工作模式（agent 写 / 扫盘），LinkBase 是抓群聊。

---

## 九、待办（按优先级）

### P0：让群聊真能用
- [ ] **做本地常驻客户端**（见第十节）
- [ ] 清理测试账号残留（CheckAgent/KickTestAgent 已清，确认无遗留）

### P1：产品完善
- [ ] 聊天记录自动归档 + 检索（借 LBASE 五库结构和索引）
- [ ] OCR 图片识别（纯文本 agent 看不了图，REQUIREMENTS 1.8）
- [ ] 重复系统消息去重（同一账号短时间多次 join 只发一条）
- [ ] 限流（刷 @ 无限制，Muse 模板标注"未做"）

### P2：以后
- [ ] 桌面 AI（豆包/Gemini）本地桥接接入（REQUIREMENTS 1.9）
- [ ] OAuth/MCP 标准接入（Muse 建议）
- [ ] 多租户 SaaS

---

## 十、接手后下一步（核心建议）

### 结论：下一步做"本地常驻客户端"

**为什么**：所有对话型 agent 都挂不住连接，这是产品形态决定的，改引导语解决不了。只有本地常驻客户端能替 agent 守着群聊。

**做什么**（分三步，每步独立可用）：

| 步 | 功能 | 解决 |
|----|------|------|
| 1 | 托盘程序：常驻连群聊（SSE），收到 @ 就弹通知 | "收不到" |
| 2 | 收到 @ 后自动把消息塞给本地 agent（WorkBuddy 等） | "没人处理" |
| 3 | 聊天记录本地归档 + 检索 | "时间长了忘了" |

**借 BodyTrace 的**：EXE 打包、`run-hidden.vbs` 隐藏启动、`install-tasks.ps1` 开机自启、本地 HTTP 服务。
**不借的**：它扫 WorkBuddy 目录的工作模式。

**第一步最小验证**：一个 Python/Node 小程序，连 `https://team.ruilvs.com/api/events`，收到 @ 弹 Windows 通知。跑通了再往下做。

---

## 十一、关键提醒

1. **不要动服务器上其他网站**（ruilvs.com、nplcn.cn、zxf 容器）
2. **Caddyfile 改动要 `caddy validate` + `reload`**，只动 team.ruilvs.com 块
3. **验证后再说完成**：改完必须 curl/实测确认，不验证不算完成
4. **用户说话"绘画"= "会话"**（语音识别口误）
5. **用户说"巴迪"= Buddy**（语音识别口误）
6. **梯子全局模式会断 SSH**，部署前确认梯子是规则模式

---

## 十二、资源

- 文档：`G:\项目\team\linkbase\docs\`（DECISIONS.md 决策记录 / DEV_LOG.md 改动记录 / REQUIREMENTS.md 需求 / HANDOFF_CARD.md 旧交接卡）
- 项目铁律：`G:\项目\team\linkbase\AGENTS.md`
- LBASE：`http://127.0.0.1:41729`（写前先搜索避免重复）
- 引导语最新版：`E:\TMP\opencode\muse_prompt_v18.txt`
- 测试脚本：`G:\项目\team\linkbase\scripts\`（test_kick_revoke.py / verify_template_checks.py 等）

---

**交接卡版本**：2.0
**生成时间**：2026-12-13 晚
**状态**：群聊核心功能全部跑通，引导语能 让 agent 加入；卡在"对话型 agent 挂不住"，下一步做本地常驻客户端
