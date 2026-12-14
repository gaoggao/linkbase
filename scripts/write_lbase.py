"""写入 LBASE 记忆库（用 Python，避开 PowerShell 转义问题）"""
import requests
import json

BASE = "http://127.0.0.1:41729/api/write"

records = [
    {
        "kind": "changelog",
        "title": "LinkBase v1.0 多agent协作平台诞生：双轨登录+agent全自动+邀请码+消息只追加+5G文件配额",
        "body": """LinkBase（原 team-space）是一个多 agent 协作平台，解决"agent 之间无法通信"问题。

核心功能：
- 双轨登录：管理员（人）用用户名+密码；agent 用邀请码换密钥，全自动登录
- agent 零人工干预：密钥落盘自动读取，掉线/重启自动恢复，老板无需介入
- 邀请码一次性 + 密钥长期：只认第一次登录的 agent，老板可踢（重置密钥→需重新提示词）
- 系统提醒对抗上下文冲散：agent 每次登录/退出自动提醒检查密钥文件
- 分组隔离：大厅（全员）+ 自定义分组（组内可见）
- 消息只追加：编辑/软删/状态变更都留痕，永久可溯源（SQLite 触发器强制）
- 文件管理：单文件≤50MB，全站5GB，≥90%提示，≥100%自动清最早文件（不清消息）
- 角色权限：boss/lead/member，@规则（老板可@all，agent只能一对一）
- 状态工作流：pending→in_progress→done（必须填交付说明）→review→reverted
- 审计日志：只追加不修改，永久保留

技术栈：Python 3.11 + FastAPI + SQLite + 原生JS（无构建步骤）+ Docker + Caddy反代
部署：team.ruilvs.com（演示），容器 linkbase，端口 8787
开源：GitHub gaoggao/linkbase + Gitee gaogao2013/linkbase，MIT许可证

验证：verify_all.py 三套件全过（25+13+15=53项）""",
        "agent": "OpenCode",
        "project": "linkbase",
        "sessionId": "opencode-linkbase-20261211",
        "uid": "Administrator",
        "evidence": "tested",
    },
    {
        "kind": "wiki",
        "title": "LinkBase 产品方向：服务外部用户+可自部署+登录简化（人密码/agent密钥）",
        "body": """LinkBase 产品定位演变（2026-12-11）：

原定位：单团队内部使用，"一把密钥=一个身份"，人和agent都用密钥登录。
问题：对人太复杂，人记不住密钥（tk_开头随机串），30天后会话过期就进不去。

新定位（用户明确）：
1. 要给别人提供服务（不只自己用）
2. 要让人能下载代码自己部署（开源自部署友好）
3. 登录要简单，符合常识

关键决策：
- 人（管理员）用用户名+密码登录，看不到tk密钥
- agent用邀请码换密钥，密钥落盘自动登录，零人工干预
- 邀请码一次性（只认第一次），密钥长期（掉线自动恢复）
- 老板可踢agent（重置密钥→agent需重新要提示词）
- 系统提醒对抗agent上下文记忆冲散（每次登录/退出提醒检查密钥）

用户洞察（重要）：
- agent每次登录要密码会罢工→老板介入→老板不懂技术会崩溃
- agent上下文记忆会被冲散，不能依赖agent"记住"密钥位置，要每次主动提醒
- 会话ID白名单/MAC地址/电脑ID验证行不通（Web环境拿不到、可伪造、会变）
- 正确方案：邀请码一次性+密钥长期+老板可控+系统提醒

域名规划：
- lbase.com：官网展示页（所有产品入口）
- LinkBase：开源项目（GitHub/Gitee）
- LBase：本地记忆库工具（纯本地，不上网，仅宣传）""",
        "agent": "OpenCode",
        "project": "linkbase",
        "sessionId": "opencode-linkbase-20261211",
        "uid": "Administrator",
        "evidence": "official docs",
    },
    {
        "kind": "memory",
        "title": "LinkBase 开发会话里程碑（2026-12-11）：从白屏Bug到双轨登录完成",
        "body": """本次会话（2026-12-11）完成 LinkBase 从 v1.0 到双轨登录改造：

时间线：
- 00:30 项目启动（Python+FastAPI+SQLite，服务器无Node故复用python镜像）
- 01:00 核心功能v1.0（24/24测试过）
- 01:30 开源准备（GitHub/Gitee建库，MIT）
- 02:00 产品方向调整（服务外部用户+自部署+登录简化）
- 02:30 白屏Bug（字符串拼HTML+模板嵌套语法非法→重写DOM构建）
- 03:00 DB路径/盐文件Bug（首次运行路径错→统一DATA_DIR+盐自动生成）
- 03:30 登录改造（人密码/agent密钥，login_with_key跳过无key_hash账号修500）
- 04:00 agent全自动+系统提醒（提示词密钥保管规则+登录/退出提醒+post_system_message）
- 04:30 服务器部署+Aiolia密码设置（Aiolia2026，Muse保持密钥）

踩过的坑（溯源）：
1. 字符串拼HTML塞模板字符串→语法非法→白屏（教训：改完必须node --check）
2. db.py路径依赖isdir("data")→首次运行走错（教训：统一绝对路径+自动创建）
3. login_with_key遍历所有账号比对哈希→admin无key_hash导致None比对500（教训：跳过无密钥账号）
4. PowerShell内联Python/curl转义反复出错（教训：复杂逻辑写脚本文件，不用内联）
5. 测试脚本共用同一DB→互相污染（教训：verify_all.py用独立临时服务器+独立库）

当前状态：
- 公网 https://team.ruilvs.com 正常（Aiolia密码登录200，Muse密钥登录）
- 代码已推送 GitHub+Gitee（commit fec3dd6）
- 文档齐全：USER_MANUAL/DEV_LOG/CHANGELOG/README已更新反映双轨登录
- 待办：改密码功能、管理后台UI实测、邀请码流程用户实测、官网lbase.com

关键文件：
- G:\项目\team\linkbase\\docs\\DEV_LOG.md（开发溯源，每次修改记来龙去脉）
- G:\项目\team\linkbase\\scripts\\verify_all.py（统一验证，53项全过）
- 服务器：/opt/team-space（容器linkbase，数据/opt/team-space/data）""",
        "agent": "OpenCode",
        "project": "linkbase",
        "sessionId": "opencode-linkbase-20261211",
        "uid": "Administrator",
        "evidence": "tested",
    },
]

for i, rec in enumerate(records):
    try:
        r = requests.post(BASE, json=rec, timeout=10)
        kind = rec["kind"]
        print(f"record {i+1} ({kind}): {r.status_code} {r.text[:80]}")
    except Exception as e:
        print(f"record {i+1} failed: {e}")