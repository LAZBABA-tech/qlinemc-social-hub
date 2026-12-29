#!/usr/bin/env bash
# ==============================================================================
# QLineMC Living Core v2.1 — Ubuntu Server 22.04 / 24.04 Tek Satır Kurulum
# Kullanım (Ubuntu Server terminalinde tek satır):
#   curl -fsSL https://raw.githubusercontent.com/<KULLANICI>/qlinemc-social-hub/main/ubuntu-one-line.sh | \
#     sudo REPO_URL="https://github.com/<KULLANICI>/qlinemc-social-hub.git" \
#          PANEL_PASSWORD="ISTEDIGIN_SIFRE" \
#          GEMINI_API_KEY="GEMINI_ANAHTARIN" \
#          bash
# ==============================================================================
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/LAZBABA-tech/qlinemc-social-hub.git}"
INSTALL_DIR="${INSTALL_DIR:-/opt/qlinemc-social-hub}"
BRANCH="${BRANCH:-main}"

echo "=================================================================="
echo "  QLineMC Living Core v2.1 — Ubuntu Server Tek-Satır Kurulum"
echo "  Repo : $REPO_URL ($BRANCH)"
echo "  Dizin: $INSTALL_DIR"
echo "=================================================================="

if ! command -v git >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq git curl ca-certificates
fi

if [ -d "$INSTALL_DIR/.git" ]; then
  echo "[+] Mevcut kurulum güncelleniyor ($INSTALL_DIR)..."
  [ -f "$INSTALL_DIR/data/db.json" ] && cp "$INSTALL_DIR/data/db.json" /tmp/qlinemc_db_backup.json
  git -C "$INSTALL_DIR" fetch --all --prune
  git -C "$INSTALL_DIR" checkout -f "$BRANCH"
  git -C "$INSTALL_DIR" reset --hard "origin/$BRANCH"
  [ -f /tmp/qlinemc_db_backup.json ] && mv -f /tmp/qlinemc_db_backup.json "$INSTALL_DIR/data/db.json"
else
  echo "[+] Repo klonlanıyor -> $INSTALL_DIR ..."
  mkdir -p "$(dirname "$INSTALL_DIR")"
  git clone --branch "$BRANCH" --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

chmod +x "$INSTALL_DIR/install-ubuntu.sh" "$INSTALL_DIR/start-ubuntu.sh" "$INSTALL_DIR/deploy/npm-proxy-setup.sh"
cd "$INSTALL_DIR"
exec bash "$INSTALL_DIR/install-ubuntu.sh" --skip-test-server
