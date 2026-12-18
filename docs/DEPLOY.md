# Deploying to Oracle Cloud (Always Free)

**Server:** Oracle Cloud Ampere A1 VM (ARM), Ubuntu 24.04, Frankfurt. Cost: €0 (Always Free tier).

**What runs there:** the same `docker-compose.yml` as on a laptop, plus `docker-compose.cloud.yml`:
an ARM PostGIS image, Ollama as a container, and Caddy as the only public entry point
(HTTPS via Let's Encrypt on a free `<ip>.sslip.io` hostname, protected by username/password).
Prefect, the API and the database listen on `127.0.0.1` only.

## First deployment
```
ssh -i ~/.ssh/oracle_radar ubuntu@<SERVER_IP>
bash <(curl -fsSL https://raw.githubusercontent.com/maheshgowda1122/supply-chain-radar/main/scripts/cloud_setup.sh)
```

## Update after a code change (= deploy)
```
ssh -i ~/.ssh/oracle_radar ubuntu@<SERVER_IP>
cd supply-chain-radar && git pull
sudo docker compose -f docker-compose.yml -f docker-compose.cloud.yml up -d --build
```

## Private tools through an SSH tunnel (from your Mac)
```
ssh -i ~/.ssh/oracle_radar -L 4200:localhost:4200 -L 8000:localhost:8000 -L 5433:localhost:5432 ubuntu@<SERVER_IP>
```
Then: Prefect UI http://127.0.0.1:4200 · API docs http://127.0.0.1:8000/docs · DBeaver: localhost:5433 (radar/radar).

## Shut down after the demo
```
sudo docker compose -f docker-compose.yml -f docker-compose.cloud.yml down     # data stays in volumes
```
