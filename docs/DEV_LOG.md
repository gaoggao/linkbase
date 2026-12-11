# LinkBase 开发溯源记录

> 目的：记录每次修改的来龙去脉，供溯源。
> 格式：日期 + 改了什么 + 为什么改 + 怎么验证的 + 影响范围
> 维护：每次重要修改后追加，不删除历史记录。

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