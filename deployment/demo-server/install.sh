#!/usr/bin/env bash
# One-time install of the SYNTHETIC FeeLens demo on a fresh Ubuntu 22.04/24.04 server, as root:
#   curl -fsSLO https://raw.githubusercontent.com/rossotti-alessandro/PortfolioCostEngine/main/deployment/demo-server/install.sh
#   sudo bash install.sh
# Optional: sudo FEELENS_HOST=demo.example.ch FEELENS_USER=ale bash install.sh (DNS A record pointing here).
# FEELENS_REF=<branch> installs a branch other than main (e.g. to try a pull request).
# Prints the sign-in password once; it is stored only in /opt/feelens/deployment/demo-server/.env (mode 600).
set -euo pipefail

REPO=https://github.com/rossotti-alessandro/PortfolioCostEngine.git
DIR=/opt/feelens
KIT=$DIR/deployment/demo-server

[ "$(id -u)" = 0 ] || { echo "Run as root (sudo)." >&2; exit 1; }

echo "== Docker, git and firewall"
if ! command -v docker >/dev/null; then curl -fsSL https://get.docker.com | sh; fi
if [ -f /etc/iptables/rules.v4 ] && iptables -S INPUT | grep -q REJECT; then
  # Oracle Cloud images ship iptables rules that reject everything but SSH; Oracle advises against ufw there.
  for port in 443 80; do
    iptables -C INPUT -p tcp --dport $port -m state --state NEW -j ACCEPT 2>/dev/null ||
      iptables -I INPUT -p tcp --dport $port -m state --state NEW -j ACCEPT
  done
  netfilter-persistent save >/dev/null
  apt-get install -y -qq git >/dev/null
else
  apt-get install -y -qq git ufw >/dev/null
  ufw allow OpenSSH >/dev/null && ufw allow 80/tcp >/dev/null && ufw allow 443/tcp >/dev/null
  ufw --force enable >/dev/null
fi

REF=${FEELENS_REF:-main}
echo "== FeeLens code ($REF)"
if [ -d "$DIR/.git" ]; then git -C "$DIR" pull -q --ff-only; else git clone -q --depth 1 --branch "$REF" "$REPO" "$DIR"; fi

cd "$KIT"
if [ ! -f .env ]; then
  ip=$(curl -fsS4 https://api.ipify.org)
  host=${FEELENS_HOST:-${ip//./-}.sslip.io}
  user=${FEELENS_USER:-demo}
  password=$(openssl rand -base64 18 | tr -d '/+=')
  umask 077
  cat > .env <<ENV
FEELENS_HOST=$host
PCE_ADMIN_USERNAME=$user
PCE_ADMIN_PASSWORD=$password
PCE_SECRET_KEY=$(openssl rand -hex 32)
ENV
  first_run=1
fi
chmod 600 .env
host=$(grep '^FEELENS_HOST=' .env | cut -d= -f2)

echo "== Build and start (first build 5 to 15 minutes)"
docker compose up -d --build

echo "== Waiting for the app"
for _ in $(seq 1 90); do
  if docker compose exec -T feelens python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')" 2>/dev/null; then
    break
  fi
  sleep 5
done

echo
echo "FeeLens demo: https://$host"
if [ "${first_run:-0}" = 1 ]; then
  echo "User: $(grep '^PCE_ADMIN_USERNAME=' .env | cut -d= -f2)"
  echo "Password: $(grep '^PCE_ADMIN_PASSWORD=' .env | cut -d= -f2)   (save it in your password manager now)"
fi
echo "The SYNTHETIC prospects appear about two minutes after the first start. Update later: $KIT/update.sh"
