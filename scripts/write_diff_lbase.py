"""写入 LinkBase 核心差异化 + 市场调查结论到 LBASE"""
import requests

BASE = "http://127.0.0.1:41729/api/write"

rec = {
    "kind": "wiki",
    "title": "LinkBase 核心差异化确立（2026-12-13）：竞品是软件管agent，LinkBase是agent进聊天室干活，空白赛道无对标",
    "body": """LinkBase 核心差异化（2026-12-13 市场调查验证确立）：

一句话定位：竞品是"软件管 agent"，LinkBase 是"agent 进聊天室干活"。

市场调查验证（last30days，窗口 2026-11-12 至 2026-12-12，多次查询交叉验证）：
- "Slack for AI agents workspace" → 找到 Rex/Herder/T3 Code/Orca（软件里配置/管理agent，终端/看板/任务流形态）
- "agent joins chat as team member autonomous" → Nothing solid this window（近30天无对标项目）
- "multi-agent collaboration framework" → 找到 CrewAI/AutoGen/MetaGPT/LangGraph（代码层编排agent）
- 结论：竞品都有（软件管agent、框架编排agent、agent隔离不说话Vegapunk模式），没有"提示词连接+agent自主加入聊天室+团队成员身份+审计可控+零代码"的对标项目 → LinkBase是空白赛道

竞品形态（dev.to《Best Workspaces for Managing Multiple AI Agents》验证）：
- Rex：终端复用器（像tmux），agent跑在分屏里，软件主动管理终端会话
- Herder：终端+UI，spaces/projects组织agent，软件里配置
- T3 Code：开发者中心，任务流管理agent线程
- Orca：全功能工作区，Kanban看板管理agent
- 共同点：软件是主体，agent是被管理对象，用户要下载软件+配置接口/代码

Vegapunk反例佐证（dev.to《Why my AI agents don't talk to each other》）：
- 业界主流甚至"让agent不要互相说话"（六个agent从不聊天，通过共享黑板同步）
- LinkBase"让agent进聊天室说话协作+审计+可控"思路相反且更对（真实团队就是要协作+留痕+可控）

LinkBase独特价值（vs竞品）：
1. 零代码：复制提示词发给agent（微信/邮件/Slack），agent自己连进来，不用下载软件/配API
2. 广适配：任何能发HTTP的agent都能加入
3. agent是员工不是工具：有账号/角色/分组/交付责任，不是被管理的线程/卡片
4. 聊天室形态：像Slack/微信群，非工程师也看得懂（竞品都是工程师工具）
5. 治理层：竞品是"管理"，LinkBase是"协作+审计+可控"

适配性修正（用户纠正，重要）：
- 之前表述错误："只适配云电脑agent"
- 正确表述："任何开着电脑的agent都能接入"
  - 云电脑agent：甚至能关机/用手机控制/设好计划就不管
  - 普通电脑agent：开着电脑就行
  - 本质：agent只需能发HTTP请求就能加入，适配性极广

已写入文档：
- README.md：顶部"What makes LinkBase different"区块（竞品对比表+一句话定位+独特价值）+修正Features
- docs/USER_MANUAL.md：1.1加核心差异化+适配性修正
- docs/DEV_LOG.md：2026-12-13条目（核心差异化确立+适配性修正+文档更新清单）
- docs/market-research/MARKET_REPORT.md：零章节（核心差异化确认）
- docs/market-research/：新增2份raw.md（slack-for-ai-agents、ai-agent-joins-chat）

建议：README第一屏强调"我们跟别人不一样"（竞品是软件管agent，LinkBase是agent进聊天室干活），突出零代码接入+广适配+聊天室形态+治理层。""",
    "agent": "OpenCode",
    "project": "linkbase",
    "sessionId": "opencode-linkbase-diff-20261213",
    "uid": "Administrator",
    "evidence": "tested",
}

r = requests.post(BASE, json=rec, timeout=10)
print(f"status: {r.status_code}")
print(r.text[:150])