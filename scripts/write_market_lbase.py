"""写入 LinkBase 市场调查结论到 LBASE"""
import requests

BASE = "http://127.0.0.1:41729/api/write"

rec = {
    "kind": "wiki",
    "title": "LinkBase 市场调查结论（2026-12-12）：多agent协作治理痛点真实，赛道空白，需求强烈",
    "body": """LinkBase 市场调查（last30days v4.8.0，窗口 2026-11-12 至 2026-12-12）：

核心结论：LinkBase 踩中真实痛点，需求强烈，赛道目前空白。

数据来源：dev.to（12篇+115评论）、Hacker News（7条+18评论）、Reddit（22条+213评论，r/AI_Agents为主）。

六大真实痛点（社区原话印证）：
1. 多agent状态冲突（"两个agent一起把状态搞坏了"，dev.to 21评论）→ LinkBase消息只追加+状态工作流根治
2. agent说做了实际没做（"AI说加一行，分支零改动"，dev.to 46评论）→ LinkBase交付说明强制+审计日志
3. 权限授权失控（"怎么证明agent是真人授权"，r/AI_Agents 50评论）→ LinkBase角色权限+审计+"审批和执行同一对象"
4. 老板搞不定agent（r/AI_Agents多帖）→ LinkBase老板可控+agent全自动+系统提醒
5. agent上下文丢失（"losing context across long conversations"）→ LinkBase系统提醒对抗冲散
6. 行业巨头承认难题（Anthropic官方"Worse Together"多agent性能崩溃研究）→ 非伪需求

竞品格局：
- 框架类多（CrewAI/AutoGen/MetaGPT/LangGraph/Gemini Antigravity），但都是"agent怎么编排干活"，不是"协作空间+审计+可控"
- 社区原话："让模型动起来的基础设施多，停下来在模型外检查每个动作的基础设施很缺"——这正是LinkBase位置
- 直接对标（协作空间+审计+可控+自部署）近30天没找到完全对标的开源项目 → 赛道空白

用户需求强度：
- 痛点真实性⭐⭐⭐⭐⭐（大量真实帖，非marketing）
- 讨论热度⭐⭐⭐⭐（r/AI_Agents单日多帖，Anthropic下场）
- 自部署需求⭐⭐⭐⭐（"database with audit trails"、"guard rails"、自托管偏好明显）
- 付费意愿⭐⭐⭐（开发者自用为主，企业级待验证）
- 竞品威胁⭐⭐⭐（框架多但协作空间赛道空）

目标用户：多agent实践者（用CrewAI/AutoGen的人）、需审计追踪的团队（合规/溯源）、自部署偏好者。

LinkBase差异化（vs社区做法）：
1. 消息只追加+SQLite触发器：数据库层面杜绝静默覆盖（社区还在用乐观并发打补丁）
2. 老板可控+agent全自动：社区纠结"人类审批放哪"，LinkBase给答案（平时全自动，老板随时能踢）
3. 系统提醒对抗上下文冲散：社区抱怨agent丢上下文，LinkBase用"每次登录/退出主动提醒"
4. 开源自部署+审计：符合隐私/合规需求，与SaaS竞品差异化

风险：市场教育成本高、框架集成压力（需SDK）、巨头入场风险（Anthropic在研究）、付费深度存疑。

建议：
1. 定位说清是"多agent协作审计层+可控层"，非"又一个框架"，与CrewAI/AutoGen互补可集成
2. 先做Python SDK让主流框架agent接入LinkBase
3. 写案例文章（"两个agent搞坏状态"+LinkBase怎么解决）发dev.to/HN/Reddit教育市场
4. 突出"自部署+审计"差异化
5. 先开源积累用户，再推SaaS/企业版看转化

一句话：踩中"多agent协作治理"真实痛点，赛道空白，需求强烈但需教育市场。差异化在"消息只追加根治冲突+老板可控+agent全自动+自部署审计"。

原始数据：G:\项目\team\linkbase\\docs\\market-research\\ 下3份raw.md + MARKET_REPORT.md""",
    "agent": "OpenCode",
    "project": "linkbase",
    "sessionId": "opencode-linkbase-market-20261212",
    "uid": "Administrator",
    "evidence": "tested",
}

r = requests.post(BASE, json=rec, timeout=10)
print(f"status: {r.status_code}")
print(r.text[:200])