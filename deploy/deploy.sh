#!/usr/bin/env bash
# ============================================
# AI News 爬虫系统 — 服务器一键部署脚本
# 用法（在解压后的目录里，以 root 运行）:
#   sudo bash deploy.sh
# ============================================
set -euo pipefail

APP_DIR="/opt/ainews"
PYPI_MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple"

echo "=========================================="
echo " AI News 爬虫系统部署"
echo "=========================================="

# 0. 检查 root 权限
if [ "$EUID" -ne 0 ]; then
  echo "❌ 请用 root 运行：sudo bash deploy.sh"
  exit 1
fi

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "📁 部署包目录: $BASE_DIR"

# 1. 安装系统依赖
echo ""
echo "=== [1/6] 安装系统依赖 (nginx + python3-venv) ==="
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv python3-pip nginx >/dev/null 2>&1
echo "✅ 系统依赖安装完成"

# 2. 放置项目文件
echo ""
echo "=== [2/6] 复制项目文件到 $APP_DIR ==="
mkdir -p "$APP_DIR/frontend"
rm -rf "$APP_DIR/crawler" "$APP_DIR/frontend"/*
cp -r "$BASE_DIR/crawler" "$APP_DIR/crawler"
cp -r "$BASE_DIR/frontend/." "$APP_DIR/frontend/"
if [ -f "$BASE_DIR/ainews.env.example" ]; then
  cp "$BASE_DIR/ainews.env.example" "$APP_DIR/ainews.env"
fi
chmod -R a+rX "$APP_DIR"
echo "✅ 文件复制完成"

# 3. Python 虚拟环境 + 依赖
echo ""
echo "=== [3/6] 安装 Python 依赖（几分钟，请耐心等待）==="
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip -q -i "$PYPI_MIRROR"
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/crawler/requirements.txt" -q -i "$PYPI_MIRROR"
echo "✅ Python 依赖安装完成"

# 4. nginx 配置
echo ""
echo "=== [4/6] 配置 nginx ==="
cp "$BASE_DIR/nginx.conf" /etc/nginx/sites-available/ainews.conf
ln -sf /etc/nginx/sites-available/ainews.conf /etc/nginx/sites-enabled/ainews.conf
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx
echo "✅ nginx 配置完成"

# 5. systemd 服务（开机自启）
echo ""
echo "=== [5/6] 配置开机自启服务 ==="
cp "$BASE_DIR/ainews.service" /etc/systemd/system/ainews.service
systemctl daemon-reload
systemctl enable ainews >/dev/null 2>&1
systemctl restart ainews
echo "✅ 服务已启动"

# 6. 健康检查
echo ""
echo "=== [6/6] 健康检查 ==="
sleep 5
echo "--- 服务状态: $(systemctl is-active ainews) ---"
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8001/api/v1/stats || echo "000")
echo "后端 /api/v1/stats 状态码: $HTTP_CODE"
echo ""
echo "--- 最近日志 ---"
journalctl -u ainews --no-pager -n 15 2>/dev/null | tail -15 || true

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
[ -z "$IP" ] && IP=$(curl -s ifconfig.me 2>/dev/null || echo "?")

echo ""
echo "=========================================="
if [ "$HTTP_CODE" = "200" ]; then
  echo "🎉 部署成功！"
else
  echo "⚠️ 服务可能仍在初始化（首次要建数据库），等 10 秒后刷新即可。"
fi
echo ""
echo "  前端访问:  http://$IP"
echo "  后端测试:  http://$IP/api/v1/stats"
echo ""
echo "  ⚠️ 下一步必做："
echo "     1) 编辑 /opt/ainews/ainews.env 填入 DEEPSEEK_API_KEY"
echo "     2) systemctl restart ainews"
echo "=========================================="
