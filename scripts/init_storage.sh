#!/bin/bash
# Team Space 初始化存储脚本（在服务器上执行一次）
# 用法：bash scripts/init_storage.sh

set -e

DATA_DIR="/opt/team-space/data"
BACKUP_DIR="/opt/team-space/backups"
UPLOADS_DIR="$DATA_DIR/uploads"

echo "==> 创建目录结构..."
mkdir -p "$DATA_DIR"
mkdir -p "$BACKUP_DIR"
mkdir -p "$UPLOADS_DIR"

echo "==> 生成固定盐（密钥哈希用，丢失则全员重新登录）..."
if [ ! -f "$DATA_DIR/.fixed_salt" ]; then
  openssl rand -hex 32 > "$DATA_DIR/.fixed_salt"
  chmod 600 "$DATA_DIR/.fixed_salt"
  echo "固定盐已生成：$DATA_DIR/.fixed_salt"
else
  echo "固定盐已存在，跳过"
fi

echo "==> 设置目录权限..."
chmod 755 "$DATA_DIR"
chmod 755 "$BACKUP_DIR"
chmod 755 "$UPLOADS_DIR"

echo "==> 初始化完成"
echo "数据目录：$DATA_DIR"
echo "备份目录：$BACKUP_DIR"
echo "上传目录：$UPLOADS_DIR"
echo ""
echo "下一步：构建并启动容器"
echo "  cd /opt/team-space"
echo "  docker build -t team-space:latest ."
echo "  docker run -d --name team-space --network ruilvs-network -p 127.0.0.1:8787:8787 -v /opt/team-space/data:/app/data team-space:latest"