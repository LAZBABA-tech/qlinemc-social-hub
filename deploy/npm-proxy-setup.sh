#!/usr/bin/env bash
# ==============================================================================
# QLineMC — Nginx Proxy Manager (NPM) Şifreli Kurulum & Reverse Proxy Scripti
# Ubuntu 22.04 / 24.04 VDS üzerinde Docker + Nginx Proxy Manager kurar,
# Port 3221 QLineMC Panelini SSL (HTTPS) + Çift Katmanlı Şifre Koruması ile
# alan adınıza (örn: panel.qlinemc.net) bağlamanızı sağlar.
#
# Kullanım:
#   chmod +x deploy/npm-proxy-setup.sh && sudo ./deploy/npm-proxy-setup.sh
# ==============================================================================
set -euo pipefail

NPM_DIR="/opt/qlinemc-npm"
echo "=================================================================="
echo "  QLineMC — Nginx Proxy Manager (NPM) Kurulumu Başlıyor"
echo "=================================================================="

# 1. Docker & Docker Compose kontrolü
if ! command -v docker >/dev/null 2>&1; then
  echo "[1/4] Docker kuruluyor..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

mkdir -p "$NPM_DIR/data" "$NPM_DIR/letsencrypt"

# 2. docker-compose.yml (Host network veya köprü ile Port 3221'e erişim)
cat >"$NPM_DIR/docker-compose.yml" <<'EOF'
services:
  npm:
    image: jc21/nginx-proxy-manager:latest
    container_name: qlinemc-npm
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
      - "81:81"
    extra_hosts:
      - "host.docker.internal:host-gateway"
    volumes:
      - ./data:/data
      - ./letsencrypt:/etc/letsencrypt
EOF

echo "[2/4] Nginx Proxy Manager başlatılıyor..."
(cd "$NPM_DIR" && docker compose up -d)

echo "[3/4] UFW portları (80, 443, 81) açılıyor..."
if command -v ufw >/dev/null 2>&1; then
  ufw allow 80/tcp >/dev/null 2>&1 || true
  ufw allow 443/tcp >/dev/null 2>&1 || true
  ufw allow 81/tcp >/dev/null 2>&1 || true
fi

VDS_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo ""
echo "=================================================================="
echo "  ✓ NGINX PROXY MANAGER (NPM) HAZIR!"
echo "  NPM Yönetim Paneli : http://${VDS_IP:-localhost}:81"
echo "  İlk Varsayılan Giriş:"
echo "    E-posta : admin@example.com"
echo "    Şifre   : changeme   (İlk girişte HEMEN değiştirin!)"
echo ""
echo "  QLineMC Panelini (Port 3221) Şifreli Domain'e Bağlamak İçin:"
echo "    1. NPM -> Access Lists -> Add Access List -> Authorization:"
echo "       Kullanıcı adı + güçlü şifre ekleyin (Çift katmanlı koruma!)."
echo "    2. NPM -> Proxy Hosts -> Add Proxy Host:"
echo "       - Domain Names      : panel.qlinemc.net"
echo "       - Scheme            : http"
echo "       - Forward Hostname  : host.docker.internal  (veya ${VDS_IP:-127.0.0.1})"
echo "       - Forward Port      : 3221"
echo "       - Websockets Support: ON | Block Common Exploits: ON"
echo "       - Access List       : Oluşturduğunuz şifreli Access List"
echo "       - SSL sekmesi       : Request a New SSL Certificate + Force SSL"
echo "    3. Bitince güvenlik için 3221 portunu dışa kapatabilirsiniz:"
echo "       sudo ufw delete allow 3221/tcp"
echo "=================================================================="
