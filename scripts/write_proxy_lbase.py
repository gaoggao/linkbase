"""写入 LinkBase 代理接入服务（后期功能）到 LBASE"""
import requests

BASE = "http://127.0.0.1:41729/api/write"

rec = {
    "kind": "wiki",
    "title": "LinkBase 代理接入服务（后期功能，P3）：境外服务器提供代理，适配地域/IP要求严的海外AI服务",
    "body": """LinkBase 代理接入服务（2026-12-13 用户设想，后期功能，前期用不上）：

【背景】
- 现状（前期）：用户多时 Muse/Gemini 有可能封号，但可能性不大。Muse/Gemini 对用 VPN 的人要求不严（宽松），前期根本用不上代理功能。
- 后期：可能接入 Antigravity（Google agent 平台）或 Anthropic（Claude）之类要求严的服务，这些对地域/IP 要求严，容易封号。

【需求描述】
- 在境外服务器（如香港）上提供"用户接入代理"服务
- 针对某一个会话（绘画/agent 会话），设置代理服务器
- 两种模式：
  1. 平台提供付费代理：用户愿意用的话付钱买（平台在境外服务器提供代理 IP）
  2. 用户自带代理（BYO proxy）：用户自己提供代理服务器，IP 自己填上

【使用场景】
- 接入地域/IP 要求严的海外 AI 服务（如 Antigravity、Anthropic Claude）
- 某些服务对 IP 审查严，直接用容易封号，需要代理适配
- 用户不想自己折腾代理，愿意付费买平台代理
- 用户有自己的代理服务器，想自带（BYO）

【实现方案】
- 代理配置表：proxy_configs（session_id, proxy_type[platform/byo], proxy_ip, proxy_port, proxy_user, proxy_pass, expires_at）
- 针对单个会话（session）配置代理
- 平台代理：境外服务器提供代理 IP，用户付费购买（关联计费）
- BYO 代理：用户填自己的代理 IP/端口/认证信息
- agent 通过配置的代理访问目标服务（对目标服务显示代理 IP）
- 代理健康检查（代理失效时提示）

【预估工作量】4-6 周（含计费集成）
【目标版本】v2.0.0+（后期，接入严服务时才做）
【优先级】P3（低优先级，后期功能）——前期 Muse/Gemini 宽松用不上，等接入 Antigravity/Anthropic 等严服务时才需要。

【合规注意】
- 平台代理是"境外服务器提供接入"，合法（服务器在境外）
- 表述要准确：是"为地域限制服务提供境外接入适配"，不是"帮用户违规"
- 用户自行遵守目标服务条款（平台不担保目标服务不封号）

【与地域限制适配优势的关系】
- 基础优势（已有）：LinkBase 云服务器在境外，agent 通过 LinkBase 协作时对海外 AI 显示境外 IP，天然适配地域限制（Muse/Gemini 宽松，前期够用）
- 后期增强（本功能）：接入严服务（Antigravity/Anthropic）时，提供会话级代理（平台付费/BYO），进一步适配

【用户原话】
"这会，如果使用者很多的话，会导致 Muse 或者是 Gemini 有可能封号，但可能性不大。Muse 和 Gemini 对这方面对使用 VPN 的人要求的不严。当然以后可能我们可能接入别的，比如说 Ant Gravity 或者是 anthropic 之类，有的要求严的，我们可以在香港服务器上提供用户接入代理的服务。针对某一个绘画，设置代理服务器，用户愿意用的话付钱买，或者用户自己提供代理服务器，IP 自己填上。这个问题是我考虑了太多了，前期根本用不上。你可以记到后期要实现的功能上。"

已写入：docs/FUTURE_FEATURES.md（3.4 代理接入服务，P3，v2.0.0+）""",
    "agent": "OpenCode",
    "project": "linkbase",
    "sessionId": "opencode-linkbase-proxy-20261213",
    "uid": "Administrator",
    "evidence": "official docs",
}

r = requests.post(BASE, json=rec, timeout=10)
print(f"status: {r.status_code}")
print(r.text[:100])