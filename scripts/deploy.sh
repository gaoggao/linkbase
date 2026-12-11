#!/bin/bash
# Team Space 部署脚本（在服务器上执行）
# 用法：bash scripts/deploy.sh

set -e

echo "==> 拉取最新代码（如果是 git 仓库）..."
# 如果是 git 仓库，取消注释下面这行
# git pull origin main

echo "==> 构建镜像..."
docker build -t team-space:latest .

echo "==> 停止旧容器（如果存在）..."
docker stop team-space 2>/dev/null || true
docker rm team-space 2>/dev/null || true

echo "==> 启动新容器..."
docker run -d \
  --name team-space \
  --network ruilvs-network \
  --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -v /opt/team-space/data:/app/data \
  team-space:latest

echo "==> 等待启动..."
sleep 3

echo "==> 健康检查..."
curl -s http://127.0.0.1:8787/api/health | head -c 200
echo ""

echo "==> 部署完成"
echo "容器名：team-space"
echo "内部端口：8787"
echo "外部访问：https://team.ruilvs.com（需要配置 Caddy）"