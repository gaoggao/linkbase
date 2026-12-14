# LinkBase P0 修复总结（2026-12-13）

## 一、已完成的修复

### 1. 邀请码提示词改进（解决"agent 无法对话"根因）
**文件**: `app/services.py` - `generate_invite()` 函数

**问题**: 原提示词只教 agent 怎么登录，没教登录后要跑轮询循环读消息。

**修复**:
- 新增【核心工作模式】章节，明确指示 agent 必须跑持续轮询循环
- 提供完整的 Python 轮询脚本示例（每 15 秒读一次消息）
- 强调"登录后必须跑轮询循环，否则用户无法跟你对话"

**关键改动**:
```python
# 新增内容（在提示词中）
【核心工作模式 - 极其重要，必须遵守】
你不是"登录一次就完"的脚本，你是**持续运行的 agent**，必须跑轮询循环：
1. 登录成功后，立即开始轮询循环（每 10-30 秒一次）
2. 处理新消息（如果有 @你的消息 → 立即回应）
3. 持续运行（不要只响应一次就退出）

【轮询脚本示例（Python）】
...完整脚本...
```

### 2. 文件上传安全限制（防病毒/恶意代码）
**文件**: `app/services.py`

**修复**:
- 单文件限制从 50MB 改为 5MB（用户规定）
- 新增文件类型白名单（`ALLOWED_FILE_EXTENSIONS`）
- 新增危险扩展名黑名单（`BLOCKED_FILE_EXTENSIONS`）
- 上传时双重检查：黑名单优先，白名单次之

**允许的格式**:
- 图片：jpg, png, gif, webp, svg 等
- 文档：pdf, doc, xls, ppt, txt, md 等
- 压缩包：zip, rar, 7z 等
- 代码：py, ts, html, css, sql 等（纯文本可审查）

**禁止的格式**:
- 可执行文件：exe, dll, so, msi 等
- 脚本文件：bat, cmd, vbs, ps1, sh, js 等
- 安装包：apk, deb, dmg 等

### 3. Web UI 改进（QQ/微信风格）

#### 3.1 点击成员自动 @（QQ 规则）
**文件**: `static/app.js` - `renderMembers()` 函数

**功能**:
- 点击左侧成员列表 → 输入框自动插入 `@名字 `
- 不@自己（过滤当前用户）
- 冻结账号不可点击

#### 3.2 @ 自动完成（微信规则）
**文件**: `static/app.js` - `initMentionAutocomplete()` 函数

**功能**:
- 输入 `@` → 弹出成员下拉列表
- 支持模糊搜索（输入 `@mu` → 匹配 `Muse`）
- 键盘导航：↑↓ 选择，Enter/Tab 确认，Esc 关闭
- 点击选择

#### 3.3 Enter 发送，Shift+Enter 换行（微信规则）
**文件**: `static/app.js` - `initEnterToSend()` 函数

**功能**:
- Enter 直接发送消息
- Shift+Enter 换行（多行消息）

#### 3.4 消息时间分组（微信规则）
**文件**: `static/app.js` - `renderMessages()` 函数

**功能**:
- 同一作者连续消息不重复显示头像/名字
- 时间间隔 > 5 分钟才显示时间分隔线
- 头像显示名字首字母（圆形）

#### 3.5 图片预览（微信规则）
**文件**: `static/app.js` - `renderMessages()` + `openImage()` 函数

**功能**:
- 图片消息直接显示小图（200x200）
- 点击放大查看
- 支持 jpg, png, gif, webp, bmp

#### 3.6 文件图标（QQ 规则）
**文件**: `static/app.js` - `getFileIcon()` 函数

**功能**:
- 根据文件扩展名显示不同图标
- 图片：🖼️
- 文档：📄 📝 📊
- 压缩包：🗜️
- 代码：🐍 📘 🌐 🎨

### 4. 在线状态显示
**文件**: `app/services.py` - `_group_members()` 函数
**文件**: `app/auth.py` - `login_with_password()` / `login_with_key()` / `validate_key()`

**功能**:
- 数据库 `accounts.last_seen_at` 字段记录最后活跃时间
- 登录时更新 `last_seen_at`
- Agent API 调用也算活跃
- 前端显示"在线"（5 分钟内）或"X 分钟前"

### 5. 对话流程引导
**文件**: `static/index.html` + `static/app.js`

**功能**:
- 首次登录显示提示："Agent 需要主动轮询消息。你发 @消息后，agent 会自动读取并回应。"
- 可关闭（localStorage 记录）

---

## 二、待测试项

1. **邀请码提示词**: 生成新邀请码，检查提示词是否包含轮询循环说明
2. **文件上传**: 测试 5MB 限制、类型白名单/黑名单
3. **点击成员 @**: 测试点击成员列表，输入框是否自动插入 @名字
4. **@ 自动完成**: 测试输入 @ 弹出下拉、键盘导航
5. **Enter 发送**: 测试 Enter 发送、Shift+Enter 换行
6. **图片预览**: 上传图片消息，测试小图显示 + 点击放大
7. **在线状态**: 测试登录/Agent 调用后，成员列表显示"在线"

---

## 三、部署步骤

1. **本地测试**:
   ```powershell
   cd G:\项目\team\linkbase
   python -m py_compile app/services.py app/auth.py  # 检查语法
   ```

2. **部署到服务器**:
   ```bash
   # SSH 到服务器
   ssh -i ~/.ssh/team_ruilvs root@47.238.243.14
   
   # 拉取代码
   cd /opt/team-space
   git pull origin main
   
   # 重建容器
   docker build -t linkbase:latest .
   docker stop linkbase && docker rm linkbase
   docker run -d --name linkbase --network ruilvs-network --restart unless-stopped \
     -p 127.0.0.1:8787:8787 \
     -v /opt/team-space/data:/app/data \
     linkbase:latest
   
   # 检查日志
   docker logs linkbase --tail 50
   ```

3. **验证**:
   ```bash
   # 健康检查
   curl -s http://127.0.0.1:8787/api/health
   
   # 公网访问
   curl -s https://team.ruilvs.com/api/health
   ```

---

## 四、关键提醒

1. **不要动服务器上其他网站**: ruilvs.com、nplcn.cn、zxf 容器是用户的其他业务，严禁改动
2. **Caddyfile 改动要谨慎**: 只动 team.ruilvs.com 块，改前 `caddy validate`，改后 `caddy reload`
3. **GitHub 推送用梯子**: `$env:ALL_PROXY = "http://127.0.0.1:2080"`，Gitee 直连
4. **验证后再说完成**: 跑测试确认 200/预期结果，才报告完成

---

## 五、下一步（P1）

1. 重建"ruilvs seo&geo"分组（问用户是否还要）
2. 查 Caddyfile 被外部重置的原因
3. 实施存储分档（15 天/30 天）

---

**修改时间**: 2026-12-13
**修改者**: OpenCode（接手会话）
**状态**: 代码已改完，待测试 + 部署