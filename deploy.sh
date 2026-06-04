#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# IAM OpenStore Layout — Fly.io 部署腳本
# 區域：東京 (nrt)，免費方案
# ============================================================

echo "=== IAM OpenStore Layout - Fly.io 部署 ==="
echo "區域：東京 (nrt)"
echo ""

# Check flyctl is installed
if ! command -v fly &> /dev/null; then
    echo "請先安裝 flyctl: https://fly.io/docs/flyctl/install/"
    echo "   brew install flyctl"
    exit 1
fi

# Check login
if ! fly auth whoami &> /dev/null; then
    echo "--- 請先登入 Fly.io ---"
    fly auth login
fi

echo "已登入: $(fly auth whoami)"
echo ""

# Step 1: Create apps
echo "--- Step 1: 建立 Fly Apps ---"
fly apps create iam-layout-api --org personal 2>/dev/null && echo "iam-layout-api 已建立" || echo "iam-layout-api 已存在"
fly apps create iam-layout-web --org personal 2>/dev/null && echo "iam-layout-web 已建立" || echo "iam-layout-web 已存在"
echo ""

# Step 2: Create Postgres (free tier: development-singlenodedev)
echo "--- Step 2: 建立 Postgres (免費 dev 方案) ---"
if fly postgres list | grep -q "iam-layout-db"; then
    echo "iam-layout-db 已存在"
else
    fly postgres create \
        --name iam-layout-db \
        --region nrt \
        --vm-size shared-cpu-1x \
        --volume-size 1 \
        --initial-cluster-size 1
    echo "iam-layout-db 已建立"
fi
echo ""

# Step 3: Attach Postgres to backend
echo "--- Step 3: 連接 Postgres → Backend ---"
fly postgres attach iam-layout-db --app iam-layout-api 2>/dev/null && echo "已連接" || echo "已連接（略過）"
echo ""

# Step 4: Deploy backend
echo "--- Step 4: 部署 Backend (FastAPI) ---"
fly deploy --app iam-layout-api --region nrt --config fly.toml
echo "Backend 部署完成"
echo ""

# Step 5: Deploy frontend
echo "--- Step 5: 部署 Frontend (React + Nginx) ---"
cd frontend
fly deploy --app iam-layout-web --region nrt --config fly.toml
cd ..
echo "Frontend 部署完成"
echo ""

# Step 6: Verify
echo "=== 部署完成！==="
echo ""
echo "Backend API:  https://iam-layout-api.fly.dev"
echo "Frontend Web: https://iam-layout-web.fly.dev"
echo ""
echo "--- Health Check ---"
sleep 3
curl -sf https://iam-layout-api.fly.dev/health && echo " Backend OK" || echo " Backend 啟動中，稍後再試"
echo ""
echo "--- 使用方式 ---"
echo "瀏覽器開啟: https://iam-layout-web.fly.dev"
echo ""
echo "--- 管理指令 ---"
echo "查看 logs:    fly logs --app iam-layout-api"
echo "SSH 進入:     fly ssh console --app iam-layout-api"
echo "停止 app:     fly scale count 0 --app iam-layout-api"
echo "重新啟動:     fly scale count 1 --app iam-layout-api"
