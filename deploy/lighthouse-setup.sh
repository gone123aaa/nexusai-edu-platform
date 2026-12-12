#!/usr/bin/env bash
# 码帮智 · 教育智能体平台 — 腾讯云轻量 Ubuntu 4C4G 一键离线部署脚本
# 用法：将 dist-release/ 内文件与 models/bge-m3/、storage/ 一起上传到服务器目录（如 /opt/mbz），然后执行：
#   bash deploy.sh
# 或非交互传入 DeepSeek Key：
#   DEEPSEEK_API_KEY="sk-xxx" bash deploy.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
else
  SUDO="sudo"
fi

log() {
  printf "\n\033[1;36m[mbz-deploy] %s\033[0m\n" "$1"
}

warn() {
  printf "\033[1;33m[mbz-deploy] WARN: %s\033[0m\n" "$1"
}

die() {
  printf "\033[1;31m[mbz-deploy] ERROR: %s\033[0m\n" "$1" >&2
  exit 1
}

# 1. 基础文件校验
log "1/6 检查部署文件与目录"
for required in "mbz-images.tar" "docker-compose.yml" ".env.prod.example" "deploy/mysql/my.cnf"; do
  [ -f "$required" ] || die "缺少必需文件：$required（请确认已将 dist-release 内全部文件上传到当前目录）"
done

mkdir -p storage/teaching storage/knowledge models/bge-m3

if [ ! -f "models/bge-m3/onnx/model.onnx" ] || [ ! -f "models/bge-m3/tokenizer.json" ]; then
  warn "未检测到 models/bge-m3/onnx/model.onnx 或 tokenizer.json！"
  warn "若使用本地 BGE-M3 向量检索，请务必将本地 models/bge-m3/ 目录上传到 $SCRIPT_DIR/models/bge-m3/"
fi

# 2. 开启 4GB Swap（4C4G + 本地 BGE-M3 必做防 OOM）
log "2/6 检查并配置 4GB Swap"
if [ -z "$(swapon --show --noheadings 2>/dev/null || true)" ]; then
  if [ ! -f /swapfile ]; then
    $SUDO fallocate -l 4G /swapfile 2>/dev/null || $SUDO dd if=/dev/zero of=/swapfile bs=1M count=4096 status=progress
    $SUDO chmod 600 /swapfile
    $SUDO mkswap /swapfile
  fi
  $SUDO swapon /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab 2>/dev/null; then
    echo '/swapfile none swap sw 0 0' | $SUDO tee -a /etc/fstab >/dev/null
  fi
  echo "已开启 4GB Swap"
else
  echo "Swap 已开启，跳过"
fi

# 3. 安装 Docker 与 Compose 插件（如未安装）
log "3/6 检查 Docker 运行环境"
if ! command -v docker >/dev/null 2>&1; then
  echo "正在安装 Docker..."
  $SUDO apt-get update -y
  $SUDO apt-get install -y ca-certificates curl openssl
  curl -fsSL https://get.docker.com | $SUDO sh
fi
$SUDO systemctl enable --now docker >/dev/null 2>&1 || true

DOCKER="docker"
if ! docker info >/dev/null 2>&1; then
  DOCKER="$SUDO docker"
fi
$DOCKER compose version >/dev/null 2>&1 || die "未检测到 docker compose 插件，请检查 Docker 安装"

# 4. 生成或校验 .env.prod
log "4/6 配置生产环境变量 .env.prod"
gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "$1"
  else
    head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

PUBLIC_IP="$(curl -fsS --max-time 3 https://ifconfig.me 2>/dev/null || curl -fsS --max-time 3 http://ip.sb 2>/dev/null || echo '106.52.118.252')"

if [ ! -f ".env.prod" ]; then
  cp .env.prod.example .env.prod
  MYSQL_ROOT_PW="$(gen_secret 16)"
  MYSQL_USER_PW="$(gen_secret 16)"
  JWT_SECRET="$(gen_secret 32)"

  sed -i "s|^CORS_ORIGINS=.*|CORS_ORIGINS=http://${PUBLIC_IP}|" .env.prod
  sed -i "s|^MYSQL_ROOT_PASSWORD=.*|MYSQL_ROOT_PASSWORD=${MYSQL_ROOT_PW}|" .env.prod
  sed -i "s|^MYSQL_PASSWORD=.*|MYSQL_PASSWORD=${MYSQL_USER_PW}|" .env.prod
  sed -i "s|^ADMIN_JWT_SECRET=.*|ADMIN_JWT_SECRET=${JWT_SECRET}|" .env.prod

  INPUT_KEY="${DEEPSEEK_API_KEY:-}"
  if [ -z "$INPUT_KEY" ] && [ -t 0 ]; then
    printf "请输入 DEEPSEEK_API_KEY（直接回车可稍后手动编辑 .env.prod）："
    read -r INPUT_KEY
  fi
  if [ -n "$INPUT_KEY" ]; then
    sed -i "s|^DEEPSEEK_API_KEY=.*|DEEPSEEK_API_KEY=${INPUT_KEY}|" .env.prod
    echo "已写入 .env.prod（已自动生成 MySQL 强密码与 64 位 JWT 密钥，CORS=${PUBLIC_IP}）"
  else
    warn "尚未填写 DEEPSEEK_API_KEY，服务会先启动，请稍后编辑 .env.prod 填入真实 Key 并执行：$DOCKER compose --env-file .env.prod up -d --no-build backend"
  fi
else
  echo "检测到已有 .env.prod，保留现有配置"
fi

# 5. 导入离线镜像并启动服务
log "5/6 导入离线 Docker 镜像（mbz-images.tar）"
$DOCKER load -i mbz-images.tar

log "6/6 启动全部容器（MySQL 8 + Redis 7 + FastAPI + Nginx）"
$DOCKER compose --env-file .env.prod up -d --no-build

echo "正在等待后端健康检查（首次启动需初始化 MySQL 表结构，约 20~40 秒）..."
HEALTHY=0
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1/health >/dev/null 2>&1; then
    HEALTHY=1
    break
  fi
  sleep 2
done

echo ""
$DOCKER compose --env-file .env.prod ps
echo ""

if [ "$HEALTHY" -eq 1 ]; then
  printf "\033[1;32m====================================================\033[0m\n"
  printf "\033[1;32m部署成功！健康检查通过：http://127.0.0.1/health\033[0m\n"
  printf "\033[1;32m学员门户：http://%s/\033[0m\n" "$PUBLIC_IP"
  printf "\033[1;32m后台管理：http://%s/admin.html\033[0m\n" "$PUBLIC_IP"
  printf "\033[1;32m====================================================\033[0m\n"
  $DOCKER stats --no-stream
else
  warn "60 秒内健康检查尚未就绪，请查看后端日志排查："
  echo "  $DOCKER compose --env-file .env.prod logs -f backend"
  exit 1
fi
