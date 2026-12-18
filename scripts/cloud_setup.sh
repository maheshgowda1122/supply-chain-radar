#!/usr/bin/env bash
# Step 15: one-time setup of a fresh Ubuntu server (Oracle Cloud Ampere VM).
# Run ON THE SERVER:  bash <(curl -fsSL https://raw.githubusercontent.com/maheshgowda1122/supply-chain-radar/main/scripts/cloud_setup.sh)
set -euo pipefail
REPO="https://github.com/maheshgowda1122/supply-chain-radar.git"
DIR="$HOME/supply-chain-radar"

echo "==> 1/6 Installing Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

echo "==> 2/6 Opening ports 80 and 443 in the server firewall (Oracle images block them by default)"
for p in 80 443; do
  sudo iptables -C INPUT -p tcp --dport "$p" -m state --state NEW -j ACCEPT 2>/dev/null \
    || sudo iptables -I INPUT 1 -p tcp --dport "$p" -m state --state NEW -j ACCEPT
done
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q iptables-persistent >/dev/null
sudo netfilter-persistent save >/dev/null

echo "==> 3/6 Getting the code"
if [ -d "$DIR/.git" ]; then git -C "$DIR" pull --ff-only; else git clone "$REPO" "$DIR"; fi
cd "$DIR"

echo "==> 4/6 Settings (.env)"
if [ ! -f .env ]; then
  IP=$(curl -fsSL https://api.ipify.org)
  DOMAIN="${IP//./-}.sslip.io"            # free hostname that points to this IP -> HTTPS works
  read -rp "ntfy topic (copy NTFY_TOPIC from the .env on your Mac): " NTFY
  read -rp "Dashboard username [radar]: " USERNAME; USERNAME=${USERNAME:-radar}
  read -rsp "Dashboard password (choose a strong one): " PASSWORD; echo
  HASH=$(sudo docker run --rm caddy:2 caddy hash-password --plaintext "$PASSWORD")
  cat > .env <<ENV
DOMAIN=$DOMAIN
BASIC_AUTH_USER=$USERNAME
BASIC_AUTH_HASH='$HASH'
NTFY_TOPIC=$NTFY
LLM_PROVIDER=ollama
LLM_MODEL=llama3.1:8b
ENV
  chmod 600 .env
fi
source <(grep -E '^DOMAIN=' .env)

echo "==> 5/6 Building and starting all services (first time: 5-10 minutes)"
C="sudo docker compose -f docker-compose.yml -f docker-compose.cloud.yml"
$C up -d --build

echo "==> 6/6 Loading the LLM, client configs and first data"
$C exec -T ollama ollama pull llama3.1:8b
until $C exec -T db pg_isready -U radar -d radar >/dev/null 2>&1; do sleep 2; done
$C exec -T flows python -m src.onboard
for d in pegel_flow/pegel-every-15-min autobahn_flow/autobahn-every-10-min gdelt_flow/gdelt-every-15-min; do
  $C exec -T flows prefect deployment run "$d" >/dev/null || true
done

echo
echo "Done. Dashboard: https://$DOMAIN   (login with the username/password you chose)"
echo "Give it ~15 minutes to collect data and build the first marts."
