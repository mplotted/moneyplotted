#!/usr/bin/env bash
# Ubuntu 22.04/24.04 VPS (Oracle Cloud Always Free, Hetzner, etc.). Run as a sudo user:
#   bash deploy/setup_vps.sh your-domain.example.com
# Free subdomain option: DuckDNS (duckdns.org) -> point it to the server IP first.
set -euo pipefail
DOMAIN="${1:?usage: setup_vps.sh <domain>}"
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
if ! command -v docker >/dev/null; then curl -fsSL https://get.docker.com | sudo sh; sudo usermod -aG docker "$USER"; fi
# Oracle Cloud images block ports by default: open 80/443 in iptables too (also open them in the VCN security list)
if command -v iptables >/dev/null; then
  sudo iptables -I INPUT -p tcp --dport 80 -j ACCEPT || true
  sudo iptables -I INPUT -p tcp --dport 443 -j ACCEPT || true
  sudo sh -c 'command -v netfilter-persistent >/dev/null && netfilter-persistent save' || true
fi
[ -f .env ] || { cp config/.env.example .env; echo "Edit .env now (nano .env), then re-run this script."; exit 0; }
grep -q '^DOMAIN=' .env || echo "DOMAIN=$DOMAIN" >> .env
grep -q '^DASHBOARD_PUBLIC_URL=' .env || echo "DASHBOARD_PUBLIC_URL=https://$DOMAIN" >> .env
mkdir -p data
sudo docker compose --env-file .env up -d --build
sudo docker compose exec app python -m ytauto.cli init
echo "Done. Open https://$DOMAIN on your phone."
