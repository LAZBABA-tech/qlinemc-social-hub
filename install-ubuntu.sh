#!/usr/bin/env bash
# ==============================================================================
# QLineMC Living Core v2.0 — Ubuntu 22.04 / 24.04 GPU'suz VDS Tek-Komut Kurulum
# Kullanım:
#   chmod +x install-ubuntu.sh && sudo ./install-ubuntu.sh
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_USER="${SUDO_USER:-$(whoami)}"
VENV_DIR="$ROOT_DIR/.venv"
PY_BIN="$VENV_DIR/bin/python"
SKIP_TEST_SERVER=0
for arg in "$@"; do
  [ "$arg" = "--skip-test-server" ] && SKIP_TEST_SERVER=1
done

echo "=================================================================="
echo "  QLineMC Living Core v2.0 — Ubuntu Headless VDS Tek-Komut Kurulum"
echo "=================================================================="

# 1. Sistem paketleri: Java 21, Python3, FFmpeg, Xvfb (9:16 sanal ekran), Mesa llvmpipe, xdotool
echo "[1/7] Sistem paketleri (Java 21, FFmpeg, Xvfb, Mesa llvmpipe, xdotool) kuruluyor..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
  curl git jq ca-certificates gnupg \
  openjdk-21-jdk-headless \
  python3 python3-pip python3-venv \
  ffmpeg \
  xvfb xdotool libgl1-mesa-dri libglu1-mesa mesa-utils libxrender1 libxtst6 libxi6

# Node.js 20 LTS (mevcut değilse veya <18 ise)
NEED_NODE=1
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -v | sed 's/v//' | cut -d. -f1)"
  if [ "${NODE_MAJOR:-0}" -ge 18 ]; then
    NEED_NODE=0
  fi
fi
if [ "$NEED_NODE" -eq 1 ]; then
  echo "      Node.js 20 LTS kuruluyor..."
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y -qq nodejs
fi

# 1.5. 4 GB NVMe Swap (8 GB RAM VDS'lerde bellek taşma sigortası)
if [ "$(swapon --show | wc -l)" -eq 0 ] && [ ! -f /swapfile ]; then
  echo "[1.5] 4 GB NVMe Swap alanı oluşturuluyor..."
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 2. İzole Python sanal ortamı (.venv — Ubuntu 24.04 PEP-668 tam uyumlu!)
echo "[2/7] Python sanal ortamı (.venv) ve AI/Video paketleri kuruluyor..."
if [ ! -d "$VENV_DIR" ]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -r "$ROOT_DIR/requirements.txt"

# 3. Mineflayer + Pathfinder 3D Harita Adaptasyon & Akıllı PvP Botları
echo "[3/7] Mineflayer + Pathfinder harita adaptasyon botları kuruluyor..."
(cd "$ROOT_DIR/camera-eye/actor_bots" && npm install --no-audit --no-fund --silent)

# 4. Bağımsız MC 1.21.4 + Fabric + Sodium + Iris + QLineSoft v1.0 Shader + CC0 SFX Paketi
echo "[4/7] Bağımsız MC 1.21.4 kamera runtime (Fabric+Sodium+Iris), shader ve CC0 SFX paketi kuruluyor..."
"$PY_BIN" "$ROOT_DIR/vds-habitat/launcher/setup_mc_runtime.py" --width 540 --height 960 --rd 8 || "$PY_BIN" "$ROOT_DIR/vds-habitat/launcher/qline_launcher.py" --action build-shader >/dev/null
"$PY_BIN" "$ROOT_DIR/video-engine/sfx_pack_manager.py" --action sync >/dev/null || true

# 5. PaperMC 1.21.4 + ViaVersion + ViaBackwards (ana sunucu kurulumunda --skip-test-server ile atlanır)
if [ "$SKIP_TEST_SERVER" -eq 0 ]; then
  echo "[5/7] PaperMC 1.21.4 Stüdyo Sunucusu ve eklentiler kontrol ediliyor..."
  mkdir -p "$ROOT_DIR/test-server/plugins"
  if [ ! -f "$ROOT_DIR/test-server/paper.jar" ]; then
    PAPER_URL="$(curl -fsSL -H 'User-Agent: QLineMC-Ubuntu/2.0' 'https://fill.papermc.io/v3/projects/paper/versions/1.21.4/builds' | jq -r '.[0].downloads."server:default".url')"
    curl -fsSL -H 'User-Agent: QLineMC-Ubuntu/2.0' "$PAPER_URL" -o "$ROOT_DIR/test-server/paper.jar"
    echo "eula=true" > "$ROOT_DIR/test-server/eula.txt"
  fi
  for slug in viaversion viabackwards; do
    if ! ls "$ROOT_DIR/test-server/plugins"/${slug}*.jar >/dev/null 2>&1; then
      DL_JSON="$(curl -fsSL -H 'User-Agent: QLineMC-Ubuntu/2.0' "https://api.modrinth.com/v2/project/${slug}/version")"
      DL_URL="$(echo "$DL_JSON" | jq -r '([.[] | select(.loaders | index("paper") or index("spigot"))][0] // .[0]).files[] | select(.filename | endswith(".jar")) | .url' | head -n1)"
      DL_NAME="$(echo "$DL_JSON" | jq -r '([.[] | select(.loaders | index("paper") or index("spigot"))][0] // .[0]).files[] | select(.filename | endswith(".jar")) | .filename' | head -n1)"
      if [ -n "$DL_URL" ] && [ "$DL_URL" != "null" ]; then
        curl -fsSL "$DL_URL" -o "$ROOT_DIR/test-server/plugins/$DL_NAME"
      fi
    fi
  done
else
  echo "[5/7] Ana sunucu modu (--skip-test-server): ekstra test PaperMC indirmesi atlandı."
fi

# .env şablonu + otomatik güçlü panel şifresi (yoksa)
if [ ! -f "$ROOT_DIR/.env" ] && [ -f "$ROOT_DIR/.env.example" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi
if [ -f "$ROOT_DIR/.env" ]; then
  if [ -n "${PANEL_PASSWORD:-}" ]; then
    sed -i "s|^PANEL_PASSWORD=.*|PANEL_PASSWORD=${PANEL_PASSWORD}|" "$ROOT_DIR/.env"
  elif grep -q '^PANEL_PASSWORD=QLineMC2026!$' "$ROOT_DIR/.env"; then
    GEN_PASS="QLine-$(openssl rand -hex 4)"
    sed -i "s|^PANEL_PASSWORD=.*|PANEL_PASSWORD=${GEN_PASS}|" "$ROOT_DIR/.env"
  fi
  if [ -n "${GEMINI_API_KEY:-}" ]; then
    sed -i "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=${GEMINI_API_KEY}|" "$ROOT_DIR/.env"
  elif grep -q '^GEMINI_API_KEY=BURAYA_' "$ROOT_DIR/.env"; then
    FOUND_KEY="$( { grep -h '^GEMINI_API_KEY=' /etc/environment /root/.bashrc "$HOME/.bashrc" 2>/dev/null || true; } | tail -n1 | cut -d= -f2- | tr -d "\"'" )"
    if [ -n "$FOUND_KEY" ]; then
      sed -i "s|^GEMINI_API_KEY=.*|GEMINI_API_KEY=${FOUND_KEY}|" "$ROOT_DIR/.env"
    fi
  fi
  chmod 600 "$ROOT_DIR/.env" || true
fi
# Sunucunun dış IP'sini social_apis.json içine publicBaseUrl olarak otomatik yaz (yoksa)
VDS_AUTO_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
if [ ! -f "$ROOT_DIR/data/social_apis.json" ] && [ -n "$VDS_AUTO_IP" ]; then
  cat >"$ROOT_DIR/data/social_apis.json" <<EOF
{
  "publicBaseUrl": "http://${VDS_AUTO_IP}:3221"
}
EOF
  chmod 600 "$ROOT_DIR/data/social_apis.json" || true
fi
chown -R "$RUN_USER":"$RUN_USER" "$ROOT_DIR" || true

# 6. 3 Adet Ultra-Düşük Kaynaklı 7/24 systemd Servisi (Ana MC sunucusuna %0 lag!)
echo "[6/7] Ultra-düşük kaynaklı 7/24 systemd servisleri (Xvfb, Panel:3221, Otopilot) kuruluyor..."
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
  cat >/etc/systemd/system/qlinemc-xvfb.service <<EOF
[Unit]
Description=QLineMC Xvfb 9:16 Virtual Display (:99 Low-RAM)
After=network.target

[Service]
Type=simple
User=$RUN_USER
Nice=12
MemoryMax=128M
ExecStart=/usr/bin/Xvfb :99 -screen 0 480x854x24 -ac -noreset
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

  cat >/etc/systemd/system/qlinemc-panel.service <<EOF
[Unit]
Description=QLineMC Soft-Flow 15-Channel AI Studio Panel (Port 3221 Low-RAM)
After=network.target qlinemc-xvfb.service

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$ROOT_DIR
Nice=10
MemoryHigh=128M
MemoryMax=256M
EnvironmentFile=-$ROOT_DIR/.env
Environment=HOST=0.0.0.0
Environment=PORT=3221
Environment=DISPLAY=:99
Environment=PYTHON_BIN=$PY_BIN
Environment=NODE_OPTIONS=--max-old-space-size=160
Environment=LIBGL_ALWAYS_SOFTWARE=1
Environment=GALLIUM_DRIVER=llvmpipe
ExecStart=$(command -v node) $ROOT_DIR/dashboard/server.js
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

  cat >/etc/systemd/system/qlinemc-autopilot.service <<EOF
[Unit]
Description=QLineMC 7/24 Düşük Kaynaklı Zamanlayıcı & Oto-Paylaşım Motoru
After=network.target qlinemc-panel.service

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$ROOT_DIR
Nice=15
IOSchedulingClass=idle
CPUQuota=300%
EnvironmentFile=-$ROOT_DIR/.env
Environment=DISPLAY=:99
Environment=PYTHON_BIN=$PY_BIN
Environment=NODE_OPTIONS=--max-old-space-size=160
Environment=OMP_NUM_THREADS=2
Environment=LIBGL_ALWAYS_SOFTWARE=1
Environment=GALLIUM_DRIVER=llvmpipe
ExecStart=$(command -v node) $ROOT_DIR/vds-habitat/autopilot_daemon.js
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

  systemctl daemon-reload
  systemctl enable --now qlinemc-xvfb.service qlinemc-panel.service qlinemc-autopilot.service
  if command -v ufw >/dev/null 2>&1; then
    ufw allow 3221/tcp >/dev/null 2>&1 || true
  fi
  sleep 2
fi

# 7. Doğrulama Testi
echo "[7/7] Sistem sağlık testleri (self_test.py) çalıştırılıyor..."
"$PY_BIN" "$ROOT_DIR/self_test.py" || true

VDS_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
SAVED_PASS="$( { grep '^PANEL_PASSWORD=' "$ROOT_DIR/.env" 2>/dev/null || true; } | cut -d= -f2-)"
echo ""
echo "=================================================================="
echo "  UBUNTU VDS KURULUMU TAMAMLANDI!"
echo "  Panel Adresi  : http://${VDS_IP:-localhost}:3221"
echo "  Giriş Şifresi : ${SAVED_PASS:-QLineMC2026!}"
echo "  Ayar Dosyası  : nano $ROOT_DIR/.env"
echo "  Yeniden Başlat: sudo systemctl restart qlinemc-panel qlinemc-autopilot"
echo "=================================================================="
