#!/usr/bin/env bash
# ============================================
# 本地打包脚本 — 生成 deploy/deploy.tar.gz
# Windows 上用 Git Bash 运行：bash deploy/build_package.sh
# ============================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE="$ROOT/deploy/stage"
OUT="$ROOT/deploy/deploy.tar.gz"

echo "=== 开始打包 ==="
rm -rf "$STAGE"
mkdir -p "$STAGE/frontend" "$STAGE/crawler"

# 1. 前端 dist（先确保已 npm run build）
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "❌ 前端未构建，请先: cd frontend && npm run build"
  exit 1
fi
cp -r "$ROOT/frontend/dist/." "$STAGE/frontend/"
echo "✅ 前端 dist 已打包"

# 2. 后端代码（排除运行时数据、密钥、缓存、图片）
cd "$ROOT/crawler"
tar --exclude='__pycache__' --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    --exclude='./.env' \
    --exclude='./data/crawler.db' --exclude='./data/crawler.db-wal' \
    --exclude='./data/crawler.db-shm' --exclude='./data/crawler.db-journal' \
    --exclude='./data/scheduler.lock' \
    --exclude='./data/logs' --exclude='./data/metrics.json' --exclude='./data/state.json' \
    --exclude='./images' \
    -cf - . | (cd "$STAGE/crawler" && tar -xf -)
echo "✅ 后端代码已打包（保留 data/sources.json 运行时数据源）"

# 3. 部署脚本与配置文件
cp "$ROOT/deploy/nginx.conf" "$STAGE/"
cp "$ROOT/deploy/ainews.service" "$STAGE/"
cp "$ROOT/deploy/ainews.env.example" "$STAGE/"
cp "$ROOT/deploy/deploy.sh" "$STAGE/"
chmod +x "$STAGE/deploy.sh"
echo "✅ 部署脚本已打包"

# 4. 压缩
cd "$STAGE"
tar -czf "$OUT" .
rm -rf "$STAGE"

echo ""
echo "🎉 打包完成: $OUT"
ls -lh "$OUT"
