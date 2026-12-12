"""记录 LinkBase 测试服务器配置到 LBASE（SSH 私钥不入库，只记配置+公钥指纹）"""
import requests

BASE = "http://127.0.0.1:41729/api/write"

rec = {
    "kind": "wiki",
    "title": "LinkBase 测试服务器配置（2026-12-13）：阿里云中国香港 2核4G 40G Ubuntu22.04，ruilvs.com，47.238.243.14",
    "body": """LinkBase 测试服务器配置（2026-12-13 记录，供以后查找）：

【服务器基本信息】
- 服务商：阿里云（Aliyun）
- 地域：中国 Hong Kong（中国香港）
- 域名/备注：ruilvs.com
- 用途：LinkBase 测试服务器（三个月免费，到期后若有付费用户则续费延续）
- 操作系统：Ubuntu 22.04 64位
- 创建时间：2026年11月24日 16:37:53

【硬件配置】
- CPU：2 核（vCPU）
- 内存：4 GB（4 GiB）
- 系统盘：40 GiB ESSD（cloud_essd）
- 带宽：按使用流量（PayByTraffic），按量付费
- 实例规格：ecs.e-series（经济型/突发性能实例推测）
- 公网 IP：47.238.243.14

【连接信息】
- 登录用户名：root
- 登录方式：SSH key（私钥存本地，不入库）
- 本地 SSH key 路径：
  - C:\\Users\\Administrator\\.ssh\\linkbase_deploy（已有，root 权限，部署 LinkBase 用）
  - C:\\Users\\Administrator\\.ssh\\linkbase_test_hk（新生成，LinkBase 测试专用）
- 公钥指纹（linkbase_test_hk）：SHA256:t/yyI6S4/0SmMZyTsUogfSrzs7uJBubJdFevtNj+zJU
- 公钥内容（linkbase_test_hk，可公开）：
  ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIILj1SyqGSEBBB7fsmI/lF1MqXpQVeMb7RzFisqRa8J8 linkbase-test-hk@lbase

【安全注意】
- SSH 私钥不入库（只记配置 + 公钥指纹，私钥留在本地 .ssh/ 目录）
- 公网 IP 可记（方便以后连接）
- 密码不记（用 SSH key 登录，无密码）

【当前状态】
- 已部署 LinkBase（team.ruilvs.com，容器 linkbase，端口 8787）
- 已用 linkbase_deploy key 以 root 登录验证（id -un -> root）
- Caddy 反代已配置（team.ruilvs.com -> linkbase:8787）
- HTTPS 证书已签发（Caddy 自动）

【存储策略（配合托管服务）】
- 当前硬盘 40 GiB（测试够用）
- 有用户后挂载阿里云追加硬盘（OSS/块存储，按需扩容）
- 每用户独立 SQLite 库（data/user_{id}/team.db）
- 存储配额：每用户 1G/5G（待定）
- 图片限制：5MB（截图是讨论工具，不传产物）
- 存储分档：15天（基础）/ 30天（高级，多花钱）

【三个月免费到期处理】
- 免费期：三个月（约 2026-12-24 到 2027-02-24 推测，具体以控制台为准）
- 策略：三个月期间项目完成 + 有付费用户 -> 续费延续
- 若未续费：数据备份后迁移到正式服务器（云服务器，数据可迁移）

【部署状态】
- LinkBase 单用户版已部署测试（team.ruilvs.com 可访问）
- 托管服务多用户改造（每用户独立库 + 配额 + 计费）是 v2.0.0 的活，测试阶段不阻塞
- 先用单用户版跑通核心功能 + 核心工作范式

【相关记录】
- LBASE wiki：LinkBase 托管服务商业设想 itm-5767bbf6193b33b0
- LBASE wiki：LinkBase 核心工作范式 itm-023c2c5af4411657
- LBASE wiki：地域限制适配优势 itm-4022aa1c68ab4910
- 正式服务器：team.ruilvs.com（同这台 47.238.243.14，已部署 LinkBase 演示）

【备注】
- 这台服务器既是 LinkBase 测试服务器，也跑着 ruilvs.com 等其他网站（Caddy 多站点反代）
- 部署 LinkBase 时注意不要影响其他网站（Caddy 配置追加，不改主站）
- 硬盘 40G 要留意（其他网站 + LinkBase 共享，有用户后扩容）""",
    "agent": "OpenCode",
    "project": "linkbase",
    "sessionId": "opencode-linkbase-server-20261213",
    "uid": "Administrator",
    "evidence": "tested",
}

r = requests.post(BASE, json=rec, timeout=10)
print(f"status: {r.status_code}")
print(r.text[:120])