# ADR 0007 · Deployment: Docker Compose on one VM instead of AWS ECS + RDS

**Decision:** the same `docker-compose.yml` runs on a laptop and on a single ARM VM (Oracle Cloud Always Free),
with `docker-compose.cloud.yml` adding an ARM PostGIS image, Ollama and Caddy (HTTPS + password).

**Why:** AWS ECS Fargate + RDS + a load balancer would cost roughly €50–70/month and cannot run the local LLM
cheaply. One VM costs €0–10/month and runs everything, including the model.

**Status:** deployment-ready (`scripts/cloud_setup.sh`, `docs/DEPLOY.md`), not running permanently yet.
**Revisit when:** more than a few clients, or a need for managed backups/high availability → RDS + ECS.
