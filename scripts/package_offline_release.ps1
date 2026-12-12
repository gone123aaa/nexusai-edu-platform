<#
.SYNOPSIS
    Build linux/amd64 production Docker images (mbz-backend + mbz-frontend) and export an offline
    release bundle under dist-release/ ready to hand off to a teammate for Tencent Cloud Lighthouse.

.EXAMPLE
    .\scripts\package_offline_release.ps1
    .\scripts\package_offline_release.ps1 -IncludeBaseImages
#>
param(
    [switch]$IncludeBaseImages,
    [string]$OutDir = "dist-release"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

Write-Host "==== 1. Building linux/amd64 images (mbz-backend & mbz-frontend) ====" -ForegroundColor Cyan
docker build --platform linux/amd64 -t mbz-backend:latest -f Dockerfile .
if ($LASTEXITCODE -ne 0) { throw "Failed to build mbz-backend:latest" }

docker build --platform linux/amd64 -t mbz-frontend:latest -f deploy/nginx/Dockerfile .
if ($LASTEXITCODE -ne 0) { throw "Failed to build mbz-frontend:latest" }

$images = @("mbz-backend:latest", "mbz-frontend:latest")
if ($IncludeBaseImages) {
    Write-Host "==== 2. Pulling base images (mysql:8.0 & redis:7-alpine) for full offline bundle ====" -ForegroundColor Cyan
    docker pull --platform linux/amd64 mysql:8.0
    if ($LASTEXITCODE -ne 0) { throw "Failed to pull mysql:8.0" }
    docker pull --platform linux/amd64 redis:7-alpine
    if ($LASTEXITCODE -ne 0) { throw "Failed to pull redis:7-alpine" }
    $images += @("mysql:8.0", "redis:7-alpine")
}

$TargetDir = Join-Path $RepoRoot $OutDir
New-Item -ItemType Directory -Force (Join-Path $TargetDir "deploy\mysql") | Out-Null

$TarPath = Join-Path $TargetDir "mbz-images.tar"
Write-Host "==== 3. Exporting images to $TarPath ====" -ForegroundColor Cyan
& docker save -o $TarPath @images
if ($LASTEXITCODE -ne 0) { throw "docker save failed" }

Copy-Item -Force (Join-Path $RepoRoot "docker-compose.yml") (Join-Path $TargetDir "docker-compose.yml")
Copy-Item -Force (Join-Path $RepoRoot ".env.prod.example") (Join-Path $TargetDir ".env.prod.example")
Copy-Item -Force (Join-Path $RepoRoot "deploy\mysql\my.cnf") (Join-Path $TargetDir "deploy\mysql\my.cnf")
$setupScript = [System.IO.File]::ReadAllText((Join-Path $RepoRoot "deploy\lighthouse-setup.sh")).Replace("`r`n", "`n")
[System.IO.File]::WriteAllText((Join-Path $TargetDir "deploy.sh"), $setupScript, [System.Text.UTF8Encoding]::new($false))

$Readme = @"
# 码帮智 · 离线一键部署说明（腾讯云轻量 Ubuntu 4C4G）

本目录已包含预构建好的 linux/amd64 Docker 镜像与一键部署脚本，服务器上无需手动装 Docker、Node、Python，也无需重新编译。

## 1. 上传到服务器 /opt/mbz
将本目录下全部文件（deploy.sh、mbz-images.tar、docker-compose.yml、.env.prod.example、deploy/）
以及单独提供的 models/bge-m3/ 和 storage/ 上传到服务器 /opt/mbz 目录。

## 2. 一键部署（只需执行这一条命令）
cd /opt/mbz
bash deploy.sh

（脚本会自动开启 4GB Swap、安装 Docker、生成随机 MySQL/JWT 强密码、引导输入 DEEPSEEK_API_KEY、导入离线镜像并拉起全部 4 个容器，最后自动验收 /health）
"@
Set-Content -Path (Join-Path $TargetDir "README-DEPLOY.txt") -Value $Readme -Encoding UTF8

$sizeMB = [math]::Round((Get-Item $TarPath).Length / 1MB, 1)
Write-Host "`nDONE! Offline release bundle ready at: $TargetDir" -ForegroundColor Green
Write-Host "  - mbz-images.tar ($sizeMB MB): $($images -join ', ')"
Write-Host "  - deploy.sh, docker-compose.yml, .env.prod.example, deploy/mysql/my.cnf, README-DEPLOY.txt"
Write-Host "Remember to also hand over models/bge-m3/ (and storage/ indexes if prebuilt)." -ForegroundColor Yellow
