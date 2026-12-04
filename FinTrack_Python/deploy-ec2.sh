#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/fintrack"
SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"

sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip

if ! id fintrack >/dev/null 2>&1; then
  sudo useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin fintrack
fi

sudo mkdir -p "$APP_DIR/data"
sudo cp -r "$SOURCE_DIR"/. "$APP_DIR"/
sudo python3 -m venv "$APP_DIR/.venv"
sudo "$APP_DIR/.venv/bin/pip" install --upgrade pip
sudo "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [ ! -f /etc/fintrack.env ]; then
  SECRET="$(openssl rand -hex 32)"
  echo "SECRET_KEY=$SECRET" | sudo tee /etc/fintrack.env >/dev/null
  echo "FINTRACK_DATA_DIR=$APP_DIR/data" | sudo tee -a /etc/fintrack.env >/dev/null
  echo "PORT=8080" | sudo tee -a /etc/fintrack.env >/dev/null
  echo "SESSION_COOKIE_SECURE=false" | sudo tee -a /etc/fintrack.env >/dev/null
fi

sudo chown -R fintrack:fintrack "$APP_DIR"
sudo chmod 750 "$APP_DIR"

sudo tee /etc/systemd/system/fintrack.service >/dev/null <<'SERVICE'
[Unit]
Description=FinTrack Flask Application
After=network.target

[Service]
Type=simple
User=fintrack
Group=fintrack
WorkingDirectory=/opt/fintrack
EnvironmentFile=/etc/fintrack.env
ExecStart=/opt/fintrack/.venv/bin/gunicorn --workers 1 --bind 0.0.0.0:8080 wsgi:app
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVICE

sudo systemctl daemon-reload
sudo systemctl enable fintrack
sudo systemctl restart fintrack

echo
echo "FinTrack berhasil dipasang sebagai service."
echo "Status: sudo systemctl status fintrack"
echo "Log:    sudo journalctl -u fintrack -f"
echo "Uji:    http://PUBLIC_IP_EC2:8080"
echo "Untuk akses publik, pasang HTTPS dan ubah SESSION_COOKIE_SECURE=true."
