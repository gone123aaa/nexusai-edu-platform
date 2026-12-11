# 腾讯云轻量应用服务器（Ubuntu 4C4G）部署手册

本手册面向 **腾讯云轻量应用服务器（Ubuntu，4 核 4GB 内存，40GB 系统盘）**，采用 **Nginx + FastAPI（2 Workers + 本地 BGE-M3 ONNX）+ MySQL 8 + Redis 7** 的 Docker Compose 单机部署方案（对应决策 D-34、D-35）。

---

## 1. 服务器前置准备（仅首次执行）

### 1.1 放行防火墙端口
在腾讯云轻量控制台 → 防火墙，确认放行：
- `22`（SSH）
- `80`（HTTP）
- `443`（HTTPS，后续配置域名证书时使用）

### 1.2 开启 4GB Swap（4C4G + 本地 BGE-M3 必做）
2 个加载 BGE-M3 ONNX 的 uvicorn Worker 约占 ~2.0–2.4 GB 内存，开启 Swap 可在峰值请求时防止 OOM：

```bash
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h
```

### 1.3 安装 Docker 与 Docker Compose 插件

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
# 重新登录 SSH 使 docker 组生效，然后验证：
docker --version
docker compose version
```

---

## 2. 方式一：组长本地打离线包发给组员上传（推荐，服务器免编译）

在本地 Windows 仓库根目录执行一键打包脚本：

```powershell
# 仅打包应用镜像（mbz-backend + mbz-frontend）
.\scripts\package_offline_release.ps1

# 若服务器拉取 Docker Hub 较慢，可连同 mysql:8.0 与 redis:7-alpine 一起打进离线包
.\scripts\package_offline_release.ps1 -IncludeBaseImages
```

打包完成后会生成 `dist-release/` 目录（含 `mbz-images.tar`、`docker-compose.yml`、`.env.prod.example`、`deploy/mysql/my.cnf`、`README-DEPLOY.txt`），连同 `models/bge-m3/` 一起发给组员上传到服务器 `/opt/mbz`，在服务器上直接执行：

```bash
cd /opt/mbz
docker load -i mbz-images.tar
cp .env.prod.example .env.prod && nano .env.prod
docker compose --env-file .env.prod up -d --no-build
```

## 2.1 方式二：服务器直接拉代码构建

```bash
sudo mkdir -p /opt/mbz && sudo chown -R $USER:$USER /opt/mbz
cd /opt/mbz
git clone https://gitee.com/Jvench/mbz_agents.git .
# 前端已整合进 deploy/nginx/Dockerfile 多阶段构建，无需在宿主机安装 Node.js
```

---

## 3. 上传本地 BGE-M3 模型与初始向量索引

在**本地开发机（Windows PowerShell）**执行，将 `models/bge-m3` 和已构建的本地索引上传到服务器（保持目录结构）：

```powershell
# 先在服务器创建目标目录
ssh ubuntu@106.52.118.252 "mkdir -p /opt/mbz/models/bge-m3 /opt/mbz/storage/teaching /opt/mbz/storage/knowledge"

# 上传本地 BGE-M3 ONNX 权重（约 2.2 GB，只需传一次）
scp -r .\models\bge-m3\* ubuntu@106.52.118.252:/opt/mbz/models/bge-m3/

# 上传已构建好的答疑与营销向量索引（如已有）
scp .\storage\teaching\vector_index.json ubuntu@106.52.118.252:/opt/mbz/storage/teaching/
scp .\storage\sales_faq_index.json ubuntu@106.52.118.252:/opt/mbz/storage/
```

> 若暂未上传 `vector_index.json` / `sales_faq_index.json`，也可以在容器启动后通过后台管理台「知识库导入」上传 `.md` 文档实时生成，或在容器内执行 `scripts/teaching_build_chunks.py`、`scripts/teaching_build_index.py`、`scripts/sales_build_faq_index.py`。

---

## 4. 配置生产环境变量 `.env.prod`

在服务器 `/opt/mbz` 目录下：

```bash
cp .env.prod.example .env.prod
# 生成 32 字节随机 JWT 密钥供复制
openssl rand -hex 32
nano .env.prod
```

重点检查并替换以下 5 项：
- `CORS_ORIGINS=http://106.52.118.252`（或你的域名）
- `MYSQL_ROOT_PASSWORD`、`MYSQL_PASSWORD`（替换为强密码）
- `DEEPSEEK_API_KEY`（填写真实 DeepSeek API Key）
- `ADMIN_JWT_SECRET`（粘贴上面生成的随机串）
- `EMBEDDING_PROVIDER=bge_m3`、`UVICORN_WORKERS=2`

---

## 5. 启动与验收

```bash
cd /opt/mbz
docker compose --env-file .env.prod up -d --build
```

查看启动日志（后端会自动执行 `alembic upgrade head` 建表并初始化默认管理员）：

```bash
docker compose --env-file .env.prod logs -f backend
```

验收检查：

```bash
# 1. 容器状态全部 healthy / running
docker compose --env-file .env.prod ps

# 2. 后端健康检查
curl -fsS http://127.0.0.1/health

# 3. 检查内存占用（4C4G 建议整体 < 3.4GB）
docker stats --no-stream
```

浏览器访问：
- 学员门户：`http://106.52.118.252/`
- 后台管理台：`http://106.52.118.252/admin.html`

---

## 6. 日常更新与常用运维

```bash
cd /opt/mbz
git pull --ff-only origin main

# 仅前端有改动时重新构建 dist
docker run --rm -v /opt/mbz/frontend:/app -w /app node:20-alpine \
  sh -c "npm ci && npm run build"

# 重建并平滑重启后端
docker compose --env-file .env.prod up -d --build backend
```
