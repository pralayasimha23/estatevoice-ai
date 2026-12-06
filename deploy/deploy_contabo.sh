#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/estatevoice-gemini-bot"
DOMAIN="estateai.datablow.com"

echo "[1/5] Installing system packages..."
apt-get update -y
apt-get install -y python3-venv python3-pip nginx certbot python3-certbot-nginx

echo "[2/5] Setting up Python virtualenv..."
cd "$APP_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "[3/5] Installing systemd service..."
cp "$APP_DIR/deploy/estateai.service" /etc/systemd/system/estateai.service
systemctl daemon-reload
systemctl enable estateai
systemctl restart estateai

echo "[4/5] Configuring Nginx for $DOMAIN..."
cp "$APP_DIR/deploy/nginx_estateai.conf" /etc/nginx/sites-available/estateai
ln -sf /etc/nginx/sites-available/estateai /etc/nginx/sites-enabled/estateai
nginx -t
systemctl reload nginx

echo "[5/5] Issuing SSL certificate via Certbot..."
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m admin@datablow.com || true

echo "Deployment complete: https://$DOMAIN"
