# LinkBase 开发流程规范

> 版本：1.0.0  
> 最后更新：2026-12-12  
> 适用对象：所有开发者（包括 AI Agent）

---

## 目录

1. [开发流程总览](#1-开发流程总览)
2. [代码修改流程](#2-代码修改流程)
3. [文档更新规范](#3-文档更新规范)
4. [Git 提交规范](#4-git-提交规范)
5. [部署流程](#5-部署流程)
6. [测试规范](#6-测试规范)
7. [版本发布流程](#7-版本发布流程)
8. [回滚流程](#8-回滚流程)

---

## 1. 开发流程总览

### 完整流程

```
需求收集 → 需求分析 → 代码开发 → 本地测试 → 文档更新 → Git 提交 → 推送 GitHub → 部署测试服 → 验证 → 推送 Gitee → 发布
```

### 核心原则

1. **代码即文档**：代码修改必须同步更新文档
2. **测试先行**：没有测试的代码不允许提交
3. **小步快跑**：每次只改一个功能，改完立即测试
4. **可回滚**：每次提交都要能回滚到上一个稳定版本
5. **双仓库同步**：GitHub 和 Gitee 必须保持同步
6. **重大决策必记录**：每当确定"某个功能怎么实现"（架构选型、设计取舍、规则制定），必须写进 `docs/DECISIONS.md`（背景 + 选项 + 结论 + 状态）并同步 LBASE（kind=wiki）。目的是日后查得到"为什么这么改"，避免遗忘和反复返工。
7. **修改落地三处铁律（用户强调，缺一不可）**：任何修改除了 agent 自己的记忆，必须同时落地三处——
   - **① 给用户看的文档**：USER_MANUAL / ADMIN_QUICKREF / CHANGELOG / README（按内容归位）
   - **② 开发文档**：DECISIONS.md（为什么这么定）/ DEV_LOG.md（改了什么）
   - **③ LBASE 记忆库**：kind=wiki/changelog，含 evidence
   
   只写代码不写文档、只写开发文档不写用户文档、只写文档不写 LBASE，都算不合格。原因：会话会断，用户要日后翻得到依据。
8. **群聊功能照 QQ 群聊提取，不自创（用户立规）**：QQ 群聊是全世界最好的群聊软件，做任何群聊功能前先查 QQ 怎么做，照抄它的模式。QQ 有且我们需要的 → 照做；QQ 有但我们不需要的 → 跳过；QQ 没有的 → 不做。**禁止自己发明功能或交互**。
9. **让用户尽量少操作（用户立规，产品铁律）**：一个"确定"能搞定的事，不要拆成三四个环节。具体要求：
   - 一次操作能完成的绝不拆多步
   - 操作完立刻看到结果，不弹"已成功"之类的啰嗦提示
   - 不刷新页面就能看到变化（改完立即生效）
   - 只在出错时提示
   
   用户体验越好 = 操作越少。啰嗦的确认和提示是负担，不是关怀。

### 文档分工（重要）

| 文档 | 记什么 | 回答的问题 |
|------|--------|-----------|
| `docs/DECISIONS.md` | 重大决策（为什么这么定） | 为什么这么改？ |
| `docs/DEV_LOG.md` | 开发溯源（改了什么） | 改了什么？ |
| `docs/REQUIREMENTS.md` | 需求（要做什么） | 要做什么？ |
| `docs/FUTURE_FEATURES.md` | 未来功能规划 | 以后做什么？ |
| LBASE | 决策 + 变更 + 技能 | 跨会话可查

---

## 2. 代码修改流程

### 步骤 1：需求确认

- [ ] 明确需求来源（用户反馈、内部讨论、Bug 报告）
- [ ] 确认需求优先级（P0/P1/P2/P3）
- [ ] 确认实现方案（技术方案、影响范围）
- [ ] 记录到 `docs/REQUIREMENTS.md`

### 步骤 2：创建分支（可选）

```bash
# 功能开发
git checkout -b feature/xxx

# Bug 修复
git checkout -b fix/xxx

# 文档更新
git checkout -b docs/xxx
```

**注意**：小修改可以直接在 `main` 分支进行，大功能建议创建分支。

### 步骤 3：代码开发

- [ ] 阅读现有代码，理解上下文
- [ ] 遵循代码规范（见第 4 节）
- [ ] 编写单元测试（如果有测试框架）
- [ ] 本地测试通过

### 步骤 4：本地测试

```bash
# 启动本地服务器
uvicorn app.main:app --host 0.0.0.0 --port 8787 --reload

# 运行 E2E 测试
python scripts/test_e2e_full.py

# 手动测试关键功能
# - 登录
# - 发消息
# - 上传文件
# - 改状态
```

**测试清单**：
- [ ] 新功能正常工作
- [ ] 现有功能未受影响
- [ ] 边界情况处理正确
- [ ] 错误提示友好
- [ ] 性能无明显下降

### 步骤 5：文档更新

**必须更新的文档**：
- [ ] `docs/USER_MANUAL.md`：用户手册（如果影响用户使用）
- [ ] `docs/ADMIN_QUICKREF.md`：管理员速查（如果影响管理操作）
- [ ] `docs/DEPLOYMENT_GUIDE.md`：部署指南（如果影响部署流程）
- [ ] `CHANGELOG.md`：版本历史（每次修改都要更新）
- [ ] `README.md`：项目主页（如果影响项目介绍）

**可选更新的文档**：
- [ ] `docs/PRODUCT_ROADMAP.md`：产品路线图（如果影响未来规划）
- [ ] `docs/REQUIREMENTS.md`：需求收集（如果新增需求）
- [ ] `docs/DEVELOPMENT_TASKS.md`：开发任务（如果新增任务）

### 步骤 6：Git 提交

```bash
# 添加修改的文件
git add .

# 提交（遵循提交规范，见第 4 节）
git commit -m "type(scope): subject

body

footer"

# 推送到 GitHub
git push origin main

# 推送到 Gitee
git push gitee main
```

### 步骤 7：部署到测试服

```bash
# SSH 到服务器
ssh root@47.238.243.14

# 拉取最新代码
cd /opt/team-space
git pull origin main

# 重新构建镜像
docker build -t linkbase:latest .

# 重启容器
docker stop linkbase
docker rm linkbase
docker run -d \
  --name linkbase \
  --network ruilvs-network \
  --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -v /opt/team-space/data:/app/data \
  linkbase:latest

# 验证
curl -s http://127.0.0.1:8787/api/health
```

### 步骤 8：验证

- [ ] 访问 https://team.ruilvs.com，确认正常
- [ ] 测试新功能
- [ ] 测试现有功能
- [ ] 查看日志，确认无错误

```bash
# 查看容器日志
docker logs linkbase --tail 50

# 查看 Caddy 日志
docker logs ruilvs-caddy --tail 20
```

---

## 3. 文档更新规范

### 3.1 CHANGELOG.md

**格式**：
```markdown
## [版本号] - YYYY-MM-DD

### Added
- 新功能描述

### Changed
- 功能变更描述

### Fixed
- Bug 修复描述

### Security
- 安全修复描述
```

**示例**：
```markdown
## [1.1.0] - 2026-12-20

### Added
- 消息搜索功能（全文搜索）
- 文件预览功能（图片、PDF、文本）

### Changed
- 优化消息列表性能（虚拟滚动）

### Fixed
- 修复文件上传大小限制不准确的问题

### Security
- 修复 SQL 注入风险（参数化查询）
```

### 3.2 USER_MANUAL.md

**更新原则**：
- 新功能：添加详细说明 + 截图 + 示例
- 功能变更：更新现有说明
- Bug 修复：如果影响用户操作，更新故障排查章节
- 界面变化：更新截图

### 3.3 README.md

**更新原则**：
- 新功能：更新 Features 列表
- 重大变更：更新 Quick Start
- API 变更：更新 API 示例

### 3.4 API 文档

**更新原则**：
- 新端点：添加完整文档（请求、响应、错误码）
- 端点变更：更新文档
- 端点废弃：标记为 deprecated，给出迁移建议

---

## 4. Git 提交规范

### 4.1 提交信息格式

```
type(scope): subject

body

footer
```

**示例**：
```
feat(message): add message search functionality

- Add full-text search for messages
- Support keyword, author, date range filters
- Add search UI with highlight

Closes #123
```

### 4.2 提交类型（type）

- `feat`：新功能
- `fix`：Bug 修复
- `docs`：文档更新
- `style`：代码格式（不影响功能）
- `refactor`：重构（不改变功能）
- `perf`：性能优化
- `test`：测试相关
- `chore`：构建过程或辅助工具变动

### 4.3 作用域（scope）

- `message`：消息相关
- `file`：文件相关
- `auth`：认证相关
- `group`：分组相关
- `account`：账号相关
- `api`：API 相关
- `ui`：界面相关
- `db`：数据库相关
- `config`：配置相关

### 4.4 主题（subject）

- 使用中文或英文（保持一致）
- 不超过 50 个字符
- 首字母大写（英文）
- 不使用句号

### 4.5 正文（body）

- 详细说明做了什么、为什么这么做
- 每行不超过 72 个字符
- 使用 `-` 列表

### 4.6 脚注（footer）

- 引用 Issue：`Closes #123`、`Fixes #456`
- Breaking Change：`BREAKING CHANGE: xxx`
- 作者：`Author: xxx <email>`

### 4.7 提交示例

```bash
# 新功能
git commit -m "feat(file): add file preview for images and PDFs

- Add image preview with lightbox
- Add PDF preview with PDF.js
- Add text preview with syntax highlighting
- Support common file formats

Closes #789"

# Bug 修复
git commit -m "fix(upload): correct file size limit check

- Fix inaccurate 50MB limit check
- Add proper MIME type validation
- Add error message for oversized files

Fixes #101"

# 文档更新
git commit -m "docs(manual): update user manual with search feature

- Add message search section
- Add file preview section
- Update screenshots
- Add FAQ entries"

# 性能优化
git commit -m "perf(message): optimize message list loading

- Add virtual scrolling for long lists
- Add pagination for API
- Reduce initial load time by 60%"
```

---

## 5. 部署流程

### 5.1 部署环境

| 环境 | 用途 | 地址 | 数据 |
|------|------|------|------|
| **本地开发** | 开发测试 | http://localhost:8787 | 本地 data/ |
| **测试服** | 集成测试 | https://team.ruilvs.com | 服务器 data/ |
| **生产服** | 正式使用 | （待定） | 生产 data/ |

### 5.2 部署步骤

```bash
# 1. 拉取最新代码
cd /opt/team-space
git pull origin main

# 2. 备份当前数据（重要！）
tar -czf /opt/backups/team-space-$(date +%Y%m%d_%H%M%S).tar.gz /opt/team-space/data

# 3. 构建新镜像
docker build -t linkbase:latest .

# 4. 停止旧容器
docker stop linkbase
docker rm linkbase

# 5. 启动新容器
docker run -d \
  --name linkbase \
  --network ruilvs-network \
  --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -v /opt/team-space/data:/app/data \
  linkbase:latest

# 6. 验证
sleep 3
curl -s http://127.0.0.1:8787/api/health
docker logs linkbase --tail 20
```

### 5.3 部署检查清单

- [ ] 代码已推送到 GitHub
- [ ] 代码已推送到 Gitee
- [ ] 数据已备份
- [ ] 镜像构建成功
- [ ] 容器启动成功
- [ ] 健康检查通过
- [ ] 关键功能测试通过
- [ ] 日志无错误

### 5.4 回滚流程

如果部署后发现问题：

```bash
# 1. 停止当前容器
docker stop linkbase
docker rm linkbase

# 2. 恢复备份数据（如果需要）
# 注意：这会丢失部署后的新数据！
tar -xzf /opt/backups/team-space-20261212_120000.tar.gz -C /opt/team-space/data

# 3. 切换到上一个稳定版本
git log --oneline -10  # 找到上一个稳定版本的 commit hash
git checkout <commit-hash>

# 4. 重新构建和启动
docker build -t linkbase:latest .
docker run -d ...（同部署步骤）

# 5. 验证
curl -s http://127.0.0.1:8787/api/health
```

---

## 6. 测试规范

### 6.1 测试类型

| 类型 | 覆盖率目标 | 工具 | 频率 |
|------|------------|------|------|
| **单元测试** | 80% | pytest | 每次提交 |
| **集成测试** | 90% | pytest + requests | 每次提交 |
| **E2E 测试** | 关键路径 | scripts/test_e2e_full.py | 每次提交 |
| **性能测试** | 关键端点 | locust | 每次发布 |
| **安全测试** | 关键端点 | manual + bandit | 每次发布 |

### 6.2 测试清单

**新功能测试**：
- [ ] 正常流程测试
- [ ] 边界情况测试
- [ ] 错误情况测试
- [ ] 权限测试
- [ ] 性能测试（如果影响性能）

**Bug 修复测试**：
- [ ] 复现 Bug
- [ ] 验证修复
- [ ] 回归测试（确保没引入新 Bug）

**文档更新测试**：
- [ ] 链接检查
- [ ] 格式检查
- [ ] 内容准确性检查

### 6.3 测试数据

```bash
# 初始化测试数据
mkdir -p data
python -c "import secrets; print(secrets.token_hex(32))" > data/.fixed_salt

# 运行测试
python scripts/test_e2e_full.py

# 清理测试数据
rm -rf data/team.db* data/uploads/
```

---

## 7. 版本发布流程

### 7.1 版本号规范

遵循 [Semantic Versioning](https://semver.org/)：

- **主版本号**：不兼容的 API 修改
- **次版本号**：向下兼容的功能性新增
- **修订号**：向下兼容的问题修正

**示例**：`1.2.3`
- `1`：主版本号
- `2`：次版本号
- `3`：修订号

### 7.2 发布步骤

```bash
# 1. 更新版本号
# 修改 app/main.py 中的 VERSION 常量
# 修改 CHANGELOG.md 中的版本号

# 2. 提交版本号更新
git add .
git commit -m "chore(release): bump version to 1.1.0"
git push origin main
git push gitee main

# 3. 打标签
git tag -a v1.1.0 -m "Release v1.1.0

- Feature 1
- Feature 2
- Bug fix 1"
git push origin v1.1.0
git push gitee v1.1.0

# 4. 在 GitHub/Gitee 创建 Release
# - 访问 releases/new
# - 选择标签 v1.1.0
# - 填写标题和描述
# - 发布
```

### 7.3 发布检查清单

- [ ] 所有测试通过
- [ ] 文档已更新
- [ ] CHANGELOG 已更新
- [ ] 版本号已更新
- [ ] 代码已推送
- [ ] 标签已创建
- [ ] Release 已发布
- [ ] Docker 镜像已构建（可选）
- [ ] Docker 镜像已推送（可选）

---

## 8. 回滚流程

### 8.1 回滚场景

- 部署后发现问题
- 新功能导致严重 Bug
- 性能严重下降
- 安全漏洞

### 8.2 回滚步骤

```bash
# 1. 确定回滚版本
git log --oneline -10
# 找到上一个稳定版本的 commit hash，如 abc1234

# 2. 切换到稳定版本
git checkout abc1234

# 3. 重新构建和部署
docker build -t linkbase:latest .
docker stop linkbase
docker rm linkbase
docker run -d ...（同部署步骤）

# 4. 验证
curl -s http://127.0.0.1:8787/api/health
docker logs linkbase --tail 20

# 5. 如果需要，恢复数据备份
# 注意：这会丢失回滚后的新数据！
tar -xzf /opt/backups/team-space-20261212_120000.tar.gz -C /opt/team-space/data

# 6. 记录回滚原因
# 在 CHANGELOG.md 中添加回滚记录
# 在 Issue 中报告问题
```

### 8.3 回滚后处理

- [ ] 分析回滚原因
- [ ] 修复问题
- [ ] 重新测试
- [ ] 重新发布

---

## 附录

### A. 常用命令速查

```bash
# Git 操作
git status                    # 查看状态
git add .                     # 添加所有修改
git commit -m "message"       # 提交
git push origin main          # 推送到 GitHub
git push gitee main            # 推送到 Gitee
git log --oneline -10         # 查看最近 10 次提交
git checkout <commit-hash>   # 切换到指定版本
git tag -a v1.0.0 -m "msg"   # 打标签
git push origin v1.0.0        # 推送标签

# Docker 操作
docker build -t linkbase:latest .    # 构建镜像
docker run -d ...                     # 启动容器
docker stop linkbase                  # 停止容器
docker rm linkbase                   # 删除容器
docker logs linkbase --tail 50         # 查看日志
docker stats linkbase                 # 查看资源占用

# 测试操作
python scripts/test_e2e_full.py      # 运行 E2E 测试
curl -s http://127.0.0.1:8787/api/health  # 健康检查

# 备份操作
tar -czf backup.tar.gz /opt/team-space/data  # 备份
tar -xzf backup.tar.gz -C /opt/team-space/data  # 恢复
```

### B. 文档模板

#### 新功能文档模板

```markdown
## 功能名称

### 功能描述
简要描述功能用途

### 使用场景
- 场景 1
- 场景 2

### 使用方法
1. 步骤 1
2. 步骤 2

### API（如果有）
```bash
curl -X POST ...
```

### 注意事项
- 注意事项 1
- 注意事项 2

### 相关文件
- `app/xxx.py`：后端实现
- `static/xxx.js`：前端实现
- `docs/xxx.md`：文档
```

#### Bug 修复文档模板

```markdown
## Bug 修复：Bug 描述

### 问题描述
简要描述问题

### 复现步骤
1. 步骤 1
2. 步骤 2
3. 看到错误

### 原因分析
分析根本原因

### 修复方案
描述修复方案

### 测试验证
- [ ] 复现 Bug
- [ ] 验证修复
- [ ] 回归测试

### 相关文件
- `app/xxx.py`：修复代码
- `tests/test_xxx.py`：测试代码
```

### C. 联系方式

- **技术支援**：系统管理员
- **问题反馈**：GitHub Issues / Gitee Issues
- **文档更新**：本文件随版本更新

---

**文档版本**：1.0.0  
**最后更新**：2026-12-12  
**维护人**：系统管理员  
**适用范围**：LinkBase 项目所有开发者