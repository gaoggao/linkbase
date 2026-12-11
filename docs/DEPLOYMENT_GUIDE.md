# Team Space 部署指南（给其他人用）

> 本指南适用于在其他服务器上部署 Team Space，或迁移现有部署。

---

## 前置要求

### 硬件要求

- **CPU**：2 核及以上
- **内存**：2GB 及以上（推荐 4GB）
- **磁盘**：10GB 可用空间（数据 + 备份 + 系统）
- **网络**：公网 IP，80/443 端口开放

### 软件要求

- **操作系统**：Ubuntu 20.04/22.04 或 Debian 11/12（推荐）
- **Docker**：20.10 及以上
- **Docker Compose**：v2 及以上（可选，用于编排）
- **Caddy**：2.0 及以上（用于反向代理和 HTTPS）

### 域名要求

- 一个子域名（如 `team.example.com`）
- DNS A 记录指向服务器公网 IP
- TTL 设置 300 秒（便于快速切换）

---

## 部署步骤

### 步骤 1：准备服务器

#### 1.1 更新系统

```bash
sudo apt update && sudo apt upgrade -y
```

#### 1.2 安装 Docker

```bash
# 安装 Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# 启动 Docker
sudo systemctl start docker
sudo systemctl enable docker

# 验证
sudo docker --version
```

#### 1.3 安装 Caddy（如果还没装）

```bash
# 安装 Caddy
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update
sudo apt install caddy

# 启动 Caddy
sudo systemctl start caddy
sudo systemctl enable caddy
```

**或者用 Docker 跑 Caddy**（推荐，便于管理）：

```bash
docker run -d \
  --name caddy \
  --network host \
  --restart unless-stopped \
  -v $PWD/Caddyfile:/etc/caddy/Caddyfile:ro \
  -v $PWD/data:/data \
  -v $PWD/config:/config \
  caddy:2-alpine
```

### 步骤 2：创建目录结构

```bash
# 创建项目目录
sudo mkdir -p /opt/team-space
sudo chown $USER:$USER /opt/team-space
cd /opt/team-space

# 创建数据目录
mkdir -p data backups uploads
```

### 步骤 3：上传代码

#### 方式 1：Git clone（如果有仓库）

```bash
git clone https://github.com/your-org/team-space.git .
```

#### 方式 2：scp 上传

```bash
# 在本地执行
scp -r team-space/* user@server:/opt/team-space/
```

#### 方式 3：直接复制

```bash
# 复制代码到服务器
cp -r /path/to/team-space/* /opt/team-space/
```

### 步骤 4：初始化存储

```bash
cd /opt/team-space
bash scripts/init_storage.sh
```

输出示例：
```
==> 创建目录结构...
==> 生成固定盐（密钥哈希用，丢失则全员重新登录）...
固定盐已生成：/opt/team-space/data/.fixed_salt
==> 设置目录权限...
==> 初始化完成
```

### 步骤 5：构建 Docker 镜像

```bash
cd /opt/team-space
docker build -t team-space:latest .
```

构建时间约 2-5 分钟（取决于网络速度）。

### 步骤 6：启动容器

#### 方式 1：docker run（简单）

```bash
docker run -d \
  --name team-space \
  --network ruilvs-network \
  --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -v /opt/team-space/data:/app/data \
  team-space:latest
```

**注意**：`--network ruilvs-network` 需要 Caddy 也在同一网络。如果 Caddy 用 host 网络，去掉 `--network` 参数，改用 `-p 8787:8787`。

#### 方式 2：docker-compose（推荐）

创建 `docker-compose.yml`：

```yaml
version: '3.8'

services:
  team-space:
    image: team-space:latest
    container_name: team-space
    restart: unless-stopped
    ports:
      - "127.0.0.1:8787:8787"
    volumes:
      - ./data:/app/data
    networks:
      - team-network

networks:
  team-network:
    driver: bridge
```

启动：

```bash
docker-compose up -d
```

### 步骤 7：配置 Caddy

#### 7.1 创建 Caddyfile

```bash
sudo mkdir -p /etc/caddy
sudo nano /etc/caddy/Caddyfile
```

添加：

```caddyfile
team.example.com {
    reverse_proxy 127.0.0.1:8787
    encode zstd gzip
    
    # 安全头
    header X-Robots-Tag "noindex, nofollow"
    header X-Content-Type-Options "nosniff"
    header X-Frame-Options "SAMEORIGIN"
    
    # 日志
    log {
        output file /var/log/caddy/team-access.log
        format json
    }
}
```

**注意**：
- 如果 Caddy 在 Docker 里，`reverse_proxy` 用容器名（如 `team-space:8787`）
- 如果 Caddy 在宿主机，用 `127.0.0.1:8787`

#### 7.2 验证配置

```bash
# 如果 Caddy 在宿主机
sudo caddy validate --config /etc/caddy/Caddyfile

# 如果 Caddy 在 Docker
docker exec caddy caddy validate --config /etc/caddy/Caddyfile
```

#### 7.3 重载 Caddy

```bash
# 如果 Caddy 在宿主机
sudo systemctl reload caddy

# 如果 Caddy 在 Docker
docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```

### 步骤 8：配置 DNS

在域名服务商后台添加 A 记录：

```
类型: A
主机记录: team
记录值: <服务器公网 IP>
TTL: 300
```

等待 DNS 生效（约 5-10 分钟）。

### 步骤 9：验证部署

#### 9.1 健康检查

```bash
curl -s https://team.example.com/api/health
```

应返回：
```json
{"status":"ok","time":"2026-12-12T12:00:00","version":"1.0.0"}
```

#### 9.2 浏览器访问

打开 `https://team.example.com`，应看到初始化页面。

#### 9.3 初始化老板账号

1. 点击"生成初始化码"
2. 输入初始化码 + 显示名
3. 保存密钥

---

## 迁移部署

### 场景 1：同服务器迁移（换端口或换域名）

```bash
# 1. 停止旧容器
docker stop team-space
docker rm team-space

# 2. 修改 docker-compose.yml 或 docker run 命令
# 改端口或域名

# 3. 重新启动
docker-compose up -d

# 4. 更新 Caddyfile
sudo nano /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

### 场景 2：跨服务器迁移

#### 2.1 打包数据

```bash
# 在旧服务器
tar -czf team-space-migration.tar.gz /opt/team-space/data
scp team-space-migration.tar.gz user@new-server:/tmp/
```

#### 2.2 在新服务器解压

```bash
# 在新服务器
sudo mkdir -p /opt/team-space/data
sudo tar -xzf /tmp/team-space-migration.tar.gz -C /
sudo chown -R $USER:$USER /opt/team-space/data
```

#### 2.3 部署代码

按"部署步骤"步骤 3-6 操作。

#### 2.4 更新 Caddy

按"部署步骤"步骤 7 操作，域名改成新的。

#### 2.5 验证

```bash
curl -s https://new-domain.com/api/health
```

---

## 卸载

### 完全卸载

```bash
# 1. 停止容器
docker stop team-space
docker rm team-space

# 2. 删除镜像
docker rmi team-space:latest

# 3. 删除数据（谨慎！）
sudo rm -rf /opt/team-space

# 4. 删除 Caddy 配置
sudo nano /etc/caddy/Caddyfile
# 删除 team.example.com 的 block
sudo systemctl reload caddy

# 5. 删除 DNS 记录
# 在域名服务商后台删除 A 记录
```

### 保留数据卸载

```bash
# 1. 停止容器
docker stop team-space
docker rm team-space

# 2. 备份数据
tar -czf team-space-backup.tar.gz /opt/team-space/data

# 3. 删除容器和镜像
docker rmi team-space:latest

# 4. 删除代码（保留数据）
sudo rm -rf /opt/team-space/app /opt/team-space/static /opt/team-space/scripts
```

---

## 多实例部署

如果要在同一服务器跑多个 Team Space 实例：

### 实例 1：默认

```bash
docker run -d \
  --name team-space-1 \
  -p 127.0.0.1:8787:8787 \
  -v /opt/team-space-1/data:/app/data \
  team-space:latest
```

### 实例 2：不同端口

```bash
docker run -d \
  --name team-space-2 \
  -p 127.0.0.1:8788:8787 \
  -v /opt/team-space-2/data:/app/data \
  team-space:latest
```

### Caddy 配置

```caddyfile
team1.example.com {
    reverse_proxy 127.0.0.1:8787
}

team2.example.com {
    reverse_proxy 127.0.0.1:8788
}
```

---

## 性能优化

### 1. 数据库优化

```sql
-- 定期清理旧审计日志（保留 90 天）
DELETE FROM audit_log WHERE created_at < date('now', '-90 days');

-- 定期 VACUUM（释放空间）
VACUUM;
```

### 2. 文件清理

```bash
# 删除 30 天前的备份
find /opt/team-space/backups -name "*.tar.gz" -mtime +30 -delete

# 清理未引用的文件（需要写脚本）
# 参考 scripts/cleanup_orphan_files.py
```

### 3. 容器资源限制

```yaml
# docker-compose.yml
services:
  team-space:
    deploy:
      resources:
        limits:
          cpus: '1.0'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

---

## 监控与告警

### 1. 健康检查脚本

创建 `scripts/healthcheck.sh`：

```bash
#!/bin/bash
response=$(curl -s -o /dev/null -w "%{http_code}" https://team.example.com/api/health)
if [ "$response" != "200" ]; then
    echo "Team Space health check failed: $response"
    # 发送告警（邮件、短信、钉钉等）
fi
```

### 2. cron 定时任务

```bash
# 每 5 分钟检查一次
*/5 * * * * /opt/team-space/scripts/healthcheck.sh
```

### 3. 日志监控

```bash
# 实时监控日志
docker logs -f team-space

# 看错误日志
docker logs team-space 2>&1 | grep -i error
```

---

## 安全加固

### 1. 防火墙配置

```bash
# 只开放必要端口
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP（Caddy 自动跳转 HTTPS）
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### 2. fail2ban 防暴力破解

```bash
sudo apt install fail2ban
sudo nano /etc/fail2ban/jail.local
```

添加：

```ini
[sshd]
enabled = true
port = ssh
filter = sshd
logpath = /var/log/auth.log
maxretry = 3
```

### 3. 定期更新

```bash
# 自动安全更新
sudo apt install unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
```

---

## 故障排查

### 容器无法启动

```bash
docker logs team-space
# 常见错误见 USER_MANUAL.md 第 8 章
```

### HTTPS 证书失败

```bash
# 检查 DNS
dig team.example.com

# 检查端口
sudo netstat -tlnp | grep -E '80|443'

# 看 Caddy 日志
docker logs caddy | grep -i error
```

### 性能问题

```bash
# 看资源占用
docker stats team-space

# 看数据库大小
ls -lh /opt/team-space/data/team.db

# 优化建议见"性能优化"章节
```

---

## 支持资源

- **文档**：`USER_MANUAL.md`、`ADMIN_QUICKREF.md`
- **API 文档**：`https://team.example.com/api/docs`
- **问题反馈**：内部工单系统
- **代码仓库**：`https://github.com/your-org/team-space`

---

**文档版本**：1.0.0  
**最后更新**：2026-12-12  
**适用范围**：Team Space v1.0.0 及以上