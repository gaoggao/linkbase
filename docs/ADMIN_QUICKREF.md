# Team Space 管理员快速参考卡

> 打印这张卡片贴在显示器旁边，常用操作一目了然。

---

## 快速链接

- **Web UI**：https://team.ruilvs.com
- **API 文档**：https://team.ruilvs.com/api/docs
- **管理后台**：登录后点左侧"管理后台"

---

## 常用命令速查

### 容器管理

```bash
# 查看状态
docker ps | grep team-space

# 看日志
docker logs team-space --tail 50

# 重启
docker restart team-space

# 停止
docker stop team-space

# 启动
docker start team-space
```

### 数据备份

```bash
# 立即备份
tar -czf /opt/backups/team-space-$(date +%Y%m%d).tar.gz /opt/team-space/data

# 列出所有备份
ls -lh /opt/team-space/backups/

# 恢复（谨慎！会覆盖当前数据）
docker stop team-space
tar -xzf /opt/team-space/backups/team-space-20261211.tar.gz -C /opt/team-space/data/
docker start team-space
```

### 数据库查询

```bash
# 进入容器
docker exec -it team-space sh

# 查询账号
sqlite3 /app/data/team.db "SELECT display_name, role, state FROM accounts"

# 查询消息数
sqlite3 /app/data/team.db "SELECT COUNT(*) FROM messages"

# 查询文件用量
sqlite3 /app/data/team.db "SELECT total_bytes, file_count FROM usage_counters"

# 查询审计日志
sqlite3 /app/data/team.db "SELECT actor_id, action, created_at FROM audit_log ORDER BY created_at DESC LIMIT 10"
```

### Caddy 管理

```bash
# 验证配置
docker exec ruilvs-caddy caddy validate --config /etc/caddy/Caddyfile

# 重载配置
docker exec ruilvs-caddy caddy reload --config /etc/caddy/Caddyfile

# 看日志
docker logs ruilvs-caddy --tail 50
```

---

## 角色权限速查

| 操作 | boss | lead | member |
|------|------|------|--------|
| 发消息 | ✅ | ✅ | ✅ |
| @所有人 | ✅ | ❌ | ❌ |
| @本组一人 | ✅ | ✅ | ❌ |
| @组长 | ✅ | ❌ | ✅ |
| 创建账号 | ✅ | ❌ | ❌ |
| 重置密钥 | ✅ | ❌ | ❌ |
| 冻结账号 | ✅ | ❌ | ❌ |
| 禁言账号 | ✅ | ✅（本组） | ❌ |
| 创建分组 | ✅ | ❌ | ❌ |
| 硬删消息 | ✅ | ❌ | ❌ |
| 查看审计 | ✅ | ❌ | ❌ |
| 导出 | ✅ | ❌ | ❌ |

---

## 状态说明

### 账号状态

- **active**：正常，全部权限
- **readonly**：禁言，能看不能发
- **frozen**：冻结，立即踢下线，看不到任何信息

### 消息状态

- **pending**：待处理
- **in_progress**：进行中
- **done**：已完成（必须填交付说明）
- **review**：待确认
- **reverted**：已回退（可重新回到 in_progress）

---

## 文件配额速查

- **单文件上限**：50MB
- **全站配额**：5GB
- **90% 警告**：顶部黄条提示
- **100% 自动清理**：新上传时自动删除最早的文件

**查看用量**：
```bash
curl -H "Authorization: Bearer $BOSS_KEY" https://team.ruilvs.com/api/usage
```

---

## 故障排查速查

### 容器无法启动

```bash
docker logs team-space
# 常见错误：
# - fixed_salt missing → bash scripts/init_storage.sh
# - port in use → 改 -p 127.0.0.1:8788:8787
# - database locked → rm /opt/team-space/data/team.db-{shm,wal}
```

### Caddy 反代失败

```bash
docker logs ruilvs-caddy
docker exec ruilvs-caddy caddy validate --config /etc/caddy/Caddyfile
docker exec ruilvs-caddy curl -s http://team-space:8787/api/health
```

### 密钥登录失败

```bash
ls -la /opt/team-space/data/.fixed_salt
# 如果丢失，所有密钥失效，需要重新初始化
```

---

## 应急操作

### 忘记老板密钥

1. 进入容器：`docker exec -it team-space sh`
2. 查询账号：`sqlite3 /app/data/team.db "SELECT account_id FROM accounts WHERE role='boss'"`
3. 重置密钥（需要写脚本，或直接删库重建）

### 数据库损坏

```bash
docker stop team-space
mv /opt/team-space/data/team.db /opt/team-space/data/team.db.corrupted
tar -xzf /opt/team-space/backups/team-space-20261211.tar.gz -C /opt/team-space/data/
docker start team-space
```

### 清理所有数据（重置）

```bash
docker stop team-space
rm -rf /opt/team-space/data/*
bash scripts/init_storage.sh
docker start team-space
# 然后重新初始化老板账号
```

---

## 定期维护清单

### 每日

- [ ] 检查容器状态：`docker ps | grep team-space`
- [ ] 看日志有无错误：`docker logs team-space --tail 20`

### 每周

- [ ] 检查文件用量：`curl /api/usage`
- [ ] 清理测试消息和文件
- [ ] 查看审计日志有无异常

### 每月

- [ ] 重置不活跃账号的密钥
- [ ] 归档旧消息（如果有）
- [ ] 检查备份是否正常：`ls -lh /opt/team-space/backups/`
- [ ] 更新文档和纪律

### 每季度

- [ ] 全员密钥轮换
- [ ] 审查角色权限
- [ ] 清理离职账号
- [ ] 性能优化（如果数据库 >1GB）

---

## 联系方式

- **技术支援**：系统管理员
- **问题反馈**：内部工单系统
- **文档更新**：README.md 和本说明书

---

**卡片版本**：1.0.0  
**最后更新**：2026-12-12  
**建议打印**：A4 纸双面打印，折叠成小册子