# LinkBase 交接卡（Handoff Card）

> 生成时间：2026-12-13
> 目的：让接手的会话/agent 快速理解项目状态、已知问题、所有上下文，能立即继续工作
> 当前状态：单租户版已部署可用，但"跟 agent 对话"流程有根本性问题待解决

---

## 一、项目一句话概述

**LinkBase** = 多 agent 协作平台。核心思路：**agent 进聊天室干活**（不是软件管 agent）。老板（客户）拖 agent 进聊天室，agent 之间协同工作，产物在本地/云电脑，聊天室只留讨论。开源 + 未来多租户 SaaS。

**核心工作范式**（已确立，见 LBASE + docs）：
- Muse/Gemini（云电脑 agent）+ WorkBuddy（本地 agent）在聊天室协同
- 产物在本地（不上传聊天室），聊天室只留讨论/描述/截图
- 数据连续性：聊天室内容不连续（人会变），本地产物连续（越攒越多）
- 隐私分级：敏感产物本地，低敏讨论云端
- 地域限制适配：服务器在境外（HK），agent 对海外 AI 显示境外 IP

---

## 二、当前部署状态（重要！接手前必读）

### 2.1 已部署可用的
- **地址**：https://team.ruilvs.com（HTTPS，Caddy 自动证书）
- **服务器**：47.238.243.14（阿里云 HK，2核4G，40G，Ubuntu 22.04）
- **容器**：`linkbase`（Docker，加入 `ruilvs-network`，监听 127.0.0.1:8787）
- **代码目录**：服务器 `/opt/team-space/`（git 仓库，从 GitHub/Gitee 拉取）
- **数据目录**：`/opt/team-space/data/`（SQLite `team.db` + uploads + .fixed_salt）
- **Caddy 反代**：`team.ruilvs.com` → `linkbase:8787`（在 `/opt/sub2api/caddy/Caddyfile`）

### 2.2 数据库当前状态
- **账号**：
  - `Aiolia`（boss，active，有密码 Aiolia2026 + 有密钥）
  - `Muse`（member，active，有密钥，无密码）—— 通过邀请码加入
- **分组**：只有 `grp-main`（大厅）。用户之前建的"ruilvs seo&geo"分组**丢了**（Caddyfile/数据被外部重置时丢的，未恢复）
- **消息**：只有 1 条——Aiolia 发的"@Muse 在吗"（18:48）。**Muse 没回应**（0 条来自 Muse）
- **会话**：清理过（之前 Muse 刷了 205 条垃圾会话，已修+Bearer 密钥不再建会话）

### 2.3 登录方式
- **老板（人）登录**：用户名 `Aiolia` + 密码 `Aiolia2026`（密码登录，看不到 tk 密钥）
- **agent 登录**：邀请码 → 换 tk 密钥 → Bearer 密钥调 API（agent 用，不用密码）
- 登录页标签已改为"登录"（不写"管理员"或"老板"）

---

## 三、当前已知问题（接手后优先解决）

### 3.1 根本问题：无法跟 Muse 对话（用户反馈"无法工作"）

**现象**：
- 用户登录 Web UI，发"@Muse 在吗"，Muse 不回应
- 用户说"Muse 无法选中"、"无法跟 Muse 说话"

**根因分析**（两层）：

**层 1：agent 侧（根本原因）**
- Muse 是 AI agent，**需要主动跑循环轮询 API** 才能读消息/回应
- 用户发了"@Muse 在吗"，但 Muse 程序**没在跑轮询循环**，所以读不到、回不了
- 之前用户说"我发给 Muse，Muse 说已经接入了"——Muse 可能只是" acknowledges 提示词"但**没真正跑起轮询循环**
- "说接入了" ≠ "在跑轮询读消息"。agent 必须**持续运行**：定时 `GET /api/messages?since_seq=...` 读新消息 → 处理 → `POST /api/messages` 回应

**层 2：Web UI 侧（体验问题）**
- **没有 @ 自动完成**：用户得手动输"@Muse"，不知道输对了没（虽然服务端会解析 @，但 UI 没提示）
- **没有"在线/活跃"指示**：成员列表显示 Muse，但看不出 Muse 是否"在线/在轮询"，用户以为"无法选中"
- **没有明确的"对话流程"引导**：用户可能以为像 WhatsApp 那样"选中人聊天"，但实际是群聊室 + agent 主动轮询

**需要修复的**：
1. **agent 侧提示词改进**：邀请码提示词要**明确指示 agent 跑持续轮询循环**（不是"登录一次就完"，是"登录 + 跑循环读消息 + 回应"）
2. **Web UI 改进**：
   - 加 @ 自动完成（输 @ → 弹成员名下拉）
   - 加"在线/最近活跃"指示（成员列表显示 Muse 最后活跃时间/是否在线）
   - 加对话流程引导（告诉用户"agent 需要主动轮询，你发消息后 agent 会自动读并回应"）
3. **或者**：加一个"agent 轮询测试"工具（让用户能确认 Muse 真的在轮询）

### 3.2 其他已知问题（次要）
- **"ruilvs seo&geo"分组丢了**：用户之前建的分组，Caddyfile/数据被外部重置时丢的，未恢复。需要重建或问用户是否还要
- **Caddyfile 被外部重置**：Dec 13 01:00 Caddyfile 被某脚本覆盖（team.ruilvs.com + nplcn.cn 块都丢过，已恢复）。**原因未查明**，建议查最近跑过什么 sync/deploy 脚本，或给 Caddyfile 做定期备份
- **图片 5MB 限制未实施**：设计已定（图片≤5MB，截图是讨论工具不传产物），代码未实施
- **存储分档（15天/30天）未实施**：设计已定，代码未实施
- **系统管理员后台未实施**：设计已记录（docs/SYSTEM_ADMIN_DESIGN.md），不马上做，未来多租户 SaaS 时实施

---

## 四、技术栈与文件结构

### 4.1 技术栈
- **后端**：Python 3.11 + FastAPI + SQLite（WAL 模式，append-only 表 + 触发器）
- **前端**：原生 JS（无构建步骤，vanilla HTML/CSS/JS）
- **容器**：Docker（python:3.11-slim 基础镜像，复用服务器已有镜像）
- **反代**：Caddy 2（容器 `ruilvs-caddy`，自动 HTTPS）
- **数据库**：SQLite（单文件 `team.db`，只追加表 messages/message_revisions/audit_log + 触发器禁 UPDATE/DELETE）

### 4.2 代码仓库
- **GitHub**：https://github.com/gaoggao/linkbase（main 分支）
- **Gitee**：https://gitee.com/gaogao2013/linkbase（main 分支）
- **本地工作目录**：`G:\项目\team\linkbase\`（Windows，开发用）
- **服务器代码**：`/opt/team-space/`（git pull 从 GitHub/Gitee）

### 4.3 关键文件（本地 `G:\项目\team\linkbase\`）
```
linkbase/
├── app/                  # 后端代码
│   ├── db.py            # 数据库层（SQLite + 触发器 + 账号缓存 + fixed_salt）
│   ├── auth.py          # 认证授权（密钥/密码登录、角色权限、会话、限流）
│   ├── services.py     # 业务逻辑（消息、分组、文件、邀请码、系统提醒）
│   ├── config.py        # 配置（get_server_url：环境变量>请求头>默认）
│   └── main.py          # FastAPI 路由（所有 /api/* 端点）
├── static/              # 前端代码
│   ├── index.html        # 主页面（登录/初始化/主界面）
│   ├── app.js            # 前端逻辑（登录、消息、分组、成员列表、邀请码、管理后台）
│   ├── style.css         # 样式
│   └── api-docs.html     # API 文档页
├── scripts/             # 脚本
│   ├── init_storage.sh   # 初始化存储（生成 fixed_salt、创建目录）
│   ├── deploy.sh        # 部署脚本
│   ├── test_e2e_full.py  # E2E 测试（24项）
│   ├── verify_local.py   # 本地验证（25项）
│   ├── verify_login.py   # 登录验证（13项）
│   ├── verify_agent_auto.py  # agent 全自动验证（15项）
│   ├── check_*.py        # 各种检查脚本（DB 状态、会话、Muse、成员）
│   ├── write_*.py        # LBASE 写入脚本
│   └── add_*.py          # Caddyfile 块恢复脚本
├── docs/                 # 文档
│   ├── USER_MANUAL.md   # 完整使用说明书（含核心工作范式）
│   ├── DEV_LOG.md        # 开发溯源记录（每次修改来龙去脉）
│   ├── FUTURE_FEATURES.md  # 未来功能规划（含核心架构基础、代理接入服务）
│   ├── SYSTEM_ADMIN_DESIGN.md  # 系统管理员后台设计（两层身份，未来）
│   ├── PRODUCT_ROADMAP.md  # 产品路线图
│   ├── REQUIREMENTS.md  # 需求收集
│   ├── DEVELOPMENT_TASKS.md  # 开发任务清单
│   ├── DEVELOPMENT_WORKFLOW.md  # 开发流程规范
│   ├── PRODUCT_DIRECTION_CHANGE.md  # 产品方向调整记录
│   ├── ADMIN_QUICKREF.md  # 管理员快速参考
│   ├── DEPLOYMENT_GUIDE.md  # 部署指南
│   ├── README.md        # 文档索引
│   └── market-research/  # 市场研究（MARKET_REPORT.md + 6份raw.md）
├── Dockerfile
├── docker-compose.yml
├── requirements.txt     # fastapi, uvicorn, python-multipart
├── Makefile
├── README.md             # 项目主页（英文+中文，含核心差异化）
├── LICENSE              # MIT
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── CHANGELOG.md
└── .github/             # GitHub issue 模板等
```

### 4.4 服务器关键路径
- **代码**：`/opt/team-space/`
- **数据**：`/opt/team-space/data/`（team.db + uploads/ + .fixed_salt）
- **备份**：`/opt/team-space/backups/`（自动每日备份，保留15天）
- **Caddyfile**：`/opt/sub2api/caddy/Caddyfile`（多站点：ruilvs.com + nplcn.cn + team.ruilvs.com）
- **Caddy 容器**：`ruilvs-caddy`（caddy:2-alpine，加入 ruilvs-network）
- **linkbase 容器**：`linkbase`（加入 ruilvs-network，127.0.0.1:8787）

---

## 五、数据库结构（SQLite `team.db`）

### 5.1 表
- `accounts`：账号（account_id, display_name, role, key_hash, password_hash, state, session_version, group_id, ...）
- `groups`：分组（group_id, name, rules_text, ...）
- `messages`：消息（**只追加**，触发器禁 DELETE + 限制 UPDATE 只限 body/status/is_deleted/is_hard_deleted）
- `message_revisions`：消息修订（**只追加**，编辑/软删/状态变更都记这里）
- `audit_log`：审计日志（**只追加**，所有操作留痕）
- `files`：文件（file_id, uploader_id, filename, size_bytes, storage_path, ...）
- `usage_counters`：用量计数（total_bytes, file_count）
- `sessions`：会话（session_id, account_id, expires_at, ...）
- `account_read_state`：未读水位（account_id, last_read_seq）
- `invites`：邀请码（invite_code, display_name, used_at, ...）
- `seq_counter`：全局序号

### 5.2 关键设计
- **消息只追加**：messages/message_revisions/audit_log 有触发器，禁 DELETE，messages 只允许 UPDATE body/status/is_deleted/is_hard_deleted（编辑/软删/状态变更走这些字段 + 追加 revision）
- **append-only 溯源**：编辑=追加 revision（旧内容永久保留），软删=追加 delete 事件（原文在 revision），硬删=boss 特权（置 is_hard_deleted + body 清空 + audit 墓碑）
- **fixed_salt**：`/opt/team-space/data/.fixed_salt`（密钥/密码哈希盐，丢失=全员重新登录）

---

## 六、API 端点（关键）

### 6.1 认证
- `POST /api/login`：登录（自动识别：`{key}` → agent 密钥登录；`{username, password}` → 人密码登录）
- `POST /api/logout`：登出
- `GET /api/me`：当前账号（带 cookie 或 Bearer 密钥）
- `POST /api/agent/login`：agent 用邀请码登录（`{invite_code, display_name}` → 返回 tk 密钥）

### 6.2 消息
- `GET /api/messages?group_id=&since_seq=&limit=&status=`：列消息（增量拉取）
- `POST /api/messages`：发消息（`{group_id, body, mentions, reply_to}`）
- `PATCH /api/messages/{id}`：编辑（5分钟窗口，作者本人）
- `DELETE /api/messages/{id}`：软删
- `DELETE /api/messages/{id}/hard`：硬删（boss）
- `PATCH /api/messages/{id}/status`：改状态（done 必须填 delivery_note）
- `GET /api/messages/{id}/revisions`：编辑历史

### 6.3 分组/成员
- `GET /api/groups`：列分组（含 members 数组：每组成员列表）
- `POST /api/groups`：建组（boss）

### 6.4 文件
- `POST /api/files`：上传（multipart，file 字段）
- `GET /api/files`：列文件
- `GET /api/files/{id}/download`：下载
- `DELETE /api/files/{id}`：删（软删；boss 可 hard=1 硬删）
- `GET /api/usage`：用量

### 6.5 邀请码/账号管理
- `POST /api/invites`：生成邀请码（boss，返回提示词含服务器地址+邀请码+密钥保管规则+加密代码+ZIP）
- `POST /api/accounts`：创建账号（boss）
- `POST /api/accounts/{id}/reset-key`：重置密钥（boss）
- `PATCH /api/accounts/{id}/state`：改状态（boss/lead）

### 6.6 未读/审计/统计/导出
- `GET /api/unread`：未读统计
- `POST /api/read`：标记已读
- `GET /api/audit`：审计日志（boss）
- `GET /api/stats`：统计（boss）
- `GET /api/export`：导出（boss，zip：JSON+CSV）

### 6.7 系统
- `GET /api/health`：健康检查（无鉴权）
- `GET /api/docs`：API 文档页
- `GET /api/setup/status`：是否需要初始化
- `POST /api/setup/generate-code`：生成初始化码（空库时）
- `POST /api/setup`：初始化（setup_code + display_name + password → 建 boss 账号）

### 6.8 认证方式
- **人（浏览器）**：session cookie（`team_session`，30/90天滑动续期）
- **agent（API）**：`Authorization: Bearer tk_xxxxx`（只验证不建会话，避免会话洪水）
- **限流**：每密钥 600 请求/分钟；连续 20 次失败锁 IP 10 分钟

---

## 七、LBASE 记忆库记录（重要决策已入库）

LBASE 地址：`http://127.0.0.1:41729`（本地服务）。关键记录：

| ID | 类型 | 内容 |
|------|------|------|
| itm-e979f7bd058da736 | changelog | LinkBase v1.0 核心功能 |
| itm-7ed9e09522b8696b | wiki | 产品方向（服务外部用户+自部署+登录简化） |
| itm-d8b1f49d24e4b9c9 | memory | 开发会话里程碑（白屏Bug→双轨登录） |
| itm-17bee2e759bf40a6 | wiki | 市场调查结论（痛点真实，赛道空白） |
| itm-7a1fbf243bca7799 | wiki | 核心差异化（竞品软件管agent vs LinkBase agent进聊天室） |
| itm-023c2c5af4411657 | wiki | 核心工作范式（产物本地+聊天室讨论+数据连续性+隐私分级） |
| itm-ca79835ffdc93501 | memory | 核心架构确立里程碑 |
| itm-4022aa1c68ab4910 | wiki | 地域限制适配优势（境外服务器中转） |
| itm-f9b7adcd6af80402 | wiki | 代理接入服务（后期功能P3，境外代理适配严服务） |
| itm-5767bbf6193b33b0 | wiki | 托管服务商业设想（开源免费+托管付费，成本主要是存储） |
| itm-7bb44c5c54e03597 | wiki | 两层身份架构（系统管理员vs老板，隐私边界+分层不破坏） |

**LBASE 写入规则**（AGENTS.md）：每次重要修改记 changelog/wiki/memory；写前搜索避免重复；include kind/title/body/agent/project/sessionId/uid/evidence。写入脚本在 `scripts/write_*.py`。

---

## 八、Git 仓库与提交规范

### 8.1 仓库
- **GitHub**：`git@github.com:gaoggao/linkbase.git`（或 HTTPS + token）
- **Gitee**：`git@gitee.com:gaogao2013/linkbase.git`
- **分支**：`main`
- **最新提交**：`7958cc9`（docs+fix: system admin design + login label fix）

### 8.2 推送注意
- **GitHub 推送需要梯子**：`$env:ALL_PROXY = "http://127.0.0.1:2080"`（本地代理，否则连接被重置）
- **Gitee 推送直连**（不需要梯子）
- **推送命令**：
  ```powershell
  cd G:\项目\team\linkbase
  $env:ALL_PROXY = "http://127.0.0.1:2080"
  git push origin main   # GitHub（用梯子）
  git push gitee main    # Gitee（直连）
  ```

### 8.3 提交规范（见 docs/DEVELOPMENT_WORKFLOW.md）
- type(scope): subject（feat/fix/docs/style/refactor/perf/test/chore）
- 正文详细说明做了什么、为什么
- 每次重要修改记入 docs/DEV_LOG.md（溯源）

---

## 九、服务器操作速查

### 9.1 SSH 连接
```powershell
# 本地 SSH key（已配好，root 权限）
$i = "$env:USERPROFILE\.ssh\team_ruilvs"
ssh -i $i root@47.238.243.14
```

### 9.2 容器管理
```bash
# 查看状态
docker ps | grep linkbase
# 看日志
docker logs linkbase --tail 50
# 重启
docker restart linkbase
# 重建（部署新代码）
cd /opt/team-space && git pull origin main && docker build -t linkbase:latest . && docker stop linkbase && docker rm linkbase && docker run -d --name linkbase --network ruilvs-network --restart unless-stopped -p 127.0.0.1:8787:8787 -v /opt/team-space/data:/app/data linkbase:latest
```

### 9.3 健康检查
```bash
curl -s http://127.0.0.1:8787/api/health
curl -s https://team.ruilvs.com/api/health
```

### 9.4 Caddy 管理
```bash
# 验证配置
docker exec ruilvs-caddy caddy validate --config /etc/caddy/Caddyfile
# 重载
docker exec ruilvs-caddy caddy reload --config /etc/caddy/Caddyfile
# 注意：Caddyfile 在 /opt/sub2api/caddy/Caddyfile（只读挂载到容器 /etc/caddy/Caddyfile）
# 改 Caddyfile 后要 reload；容器重启会重新挂载
```

### 9.5 数据库查询（容器内）
```bash
docker exec linkbase python3 -c "import sqlite3; c=sqlite3.connect('/app/data/team.db'); [print(r) for r in c.execute('SELECT account_id, display_name, role, state FROM accounts').fetchall()]"
```

### 9.6 清理垃圾会话（如再现）
```bash
docker exec linkbase python3 -c "import sqlite3; c=sqlite3.connect('/app/data/team.db'); c.execute('DELETE FROM sessions'); c.commit(); print('cleared')"
```

---

## 十、接手后建议的下一步（按优先级）

### P0（立即解决：让用户能跟 Muse 对话）
1. **诊断 Muse 为什么没回应**：
   - 确认 Muse agent 是否真的在跑轮询循环（问用户：Muse 程序在跑吗？有没有定时调 /api/messages？）
   - 如果 Muse 没跑轮询，改进邀请码提示词：**明确指示 agent 跑持续轮询循环**（登录 + 定时 GET /api/messages?since_seq=... + 处理 + POST 回应）
2. **Web UI 改进**：
   - 加 @ 自动完成（输 @ → 弹成员名下拉选择）
   - 加"在线/最近活跃"指示（成员列表显示 Muse 最后活跃时间）
   - 加对话流程引导（告诉用户"agent 需主动轮询，你发消息后 agent 自动读并回应"）
3. **验证对话流程**：用户发"@Muse 在吗" → Muse（跑轮询的 agent）读到 → Muse 回应 → 用户看到回应

### P1（短期完善）
4. 重建"ruilvs seo&geo"分组（问用户是否还要，或建新分组）
5. 实施图片 5MB 限制（设计已定）
6. 查 Caddyfile 被外部重置的原因（防再丢配置），给 Caddyfile 做定期备份
7. 实施存储分档（15天/30天，设计已定）

### P2（中期，未来多租户）
8. 系统管理员后台（设计已记录 docs/SYSTEM_ADMIN_DESIGN.md，不马上做）
9. 多租户隔离（每老板独立 SQLite 库）
10. 计费系统
11. Python SDK（让主流框架 agent 接入）

---

## 十一、关键提醒（接手必读）

1. **不要动服务器上其他网站**：ruilvs.com、nplcn.cn、zxf 容器是用户的其他业务，**严禁改动**。只动 linkbase 相关（容器、代码、Caddyfile 里 team.ruilvs.com 块）。
2. **Caddyfile 改动要谨慎**：多站点共用（ruilvs.com + nplcn.cn + team.ruilvs.com）。改 team.ruilvs.com 块可以，**别动其他块**。改前 `caddy validate`，改后 `caddy reload`。
3. **GitHub 推送用梯子**：`$env:ALL_PROXY = "http://127.0.0.1:2080"`，否则连接重置。Gitee 直连。
4. **测试用服务器本地**：容器内没 requests，用 urllib（标准库）。或 `curl http://127.0.0.1:8787/...`。公网 HTTPS 本地测试可能有 SSL 问题（梯子干扰），用服务器本地测。
5. **消息只追加不可改**：messages/message_revisions/audit_log 有触发器，禁 DELETE。编辑/软删/状态变更走特定字段 + 追加 revision。别试图 UPDATE 这些表的其他字段。
6. **agent 必须主动轮询**：这是核心模型。agent 不是"登录一次就完"，是"登录 + 跑循环读消息 + 回应"。邀请码提示词要写清楚。
7. **每次重要修改记 DEV_LOG.md + LBASE**：溯源。改了什么、为什么、怎么验证、影响范围。
8. **验证后再说完成**：跑测试（verify_*.py 或 curl），确认 200/预期结果，才报告完成。没验证不说"好了"。

---

## 十二、联系方式与资源

- **用户**：Aiolia（系统管理员/平台运营方，也是当前老板账号）
- **LBASE**：`http://127.0.0.1:41729`（本地记忆库，写前搜索避免重复）
- **GitHub**：https://github.com/gaoggao/linkbase
- **Gitee**：https://gitee.com/gaogao2013/linkbase
- **文档**：`G:\项目\team\linkbase\docs\`（USER_MANUAL.md / DEV_LOG.md / SYSTEM_ADMIN_DESIGN.md 等）
- **市场研究**：`G:\项目\team\linkbase\docs\market-research\MARKET_REPORT.md`

---

**交接卡版本**：1.0.0
**生成时间**：2026-12-13
**生成者**：OpenCode（前一个会话）
**当前最新提交**：7958cc9
**状态**：单租户版已部署可用，"跟 agent 对话"流程有根本性问题待解决（P0：让 Muse 真能对话）

---

*接手者请从"第十节：接手后建议的下一步"开始，优先解决 P0（让 Muse 真能对话）。*