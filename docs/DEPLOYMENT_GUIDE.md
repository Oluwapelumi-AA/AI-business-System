# Deployment guide

Status: production infrastructure is **not provisioned yet**. This guide records the agreed target and the release procedure.

## Target (decision D6)

- AWS, one European region (Paris `eu-west-3` or Frankfurt `eu-central-1`), chosen by measured latency from Lagos, Accra, Nairobi and Johannesburg.
- Cloudflare in front (TLS, WAF, bot and rate limiting).
- Amazon RDS for PostgreSQL 16 (Multi-AZ, point-in-time recovery), ElastiCache for Redis, S3 for files, Secrets Manager and KMS for secrets.
- Containers on ECS Fargate: `api`, `worker`, `scheduler` (exactly one), plus a one-off `migrate` task.
- Separate AWS accounts or at least separate VPCs for staging and production. No public database endpoints.

## Frontend

The Next.js app proxies `/api/*` to the API. The destination comes from `API_ORIGIN` **at build time** (rewrites are compiled into the build), so build each environment's image with its own `API_ORIGIN`, e.g. `API_ORIGIN=http://api.internal:8000 npm run build`. The API is not exposed publicly; only the frontend is.

## Environments

| Environment | Purpose | Data |
| --- | --- | --- |
| development | Local laptops (Docker Compose) | Fake |
| staging | Pre-release checks, provider sandboxes | Fake or anonymised |
| production | Customers | Real |

Production credentials are never used outside production.

## Release procedure

1. CI green on `main`: secret scan, lint, dependency audit, full test suite.
2. Build and sign the image once; promote the same image from staging to production.
3. Take an RDS snapshot.
4. Run the `migrate` task (`alembic upgrade head`) as `app_migrator`.
5. Deploy `api` with a rolling update; health check `/health/ready`.
6. Deploy `worker` and `scheduler`.
7. Watch error rate and latency for 15 minutes.

## Rollback

- Application: redeploy the previous image.
- Schema: prefer forward fixes. `alembic downgrade -1` only for migrations documented as reversible and only before new data depends on them.
- Data: restore from snapshot or point-in-time (see BACKUP_AND_RECOVERY.md).

## First-time setup per environment

1. Create the database instance; run `scripts/bootstrap_db.py` once with the admin credentials and generated passwords stored in Secrets Manager.
2. Store `APP_DATA_ENCRYPTION_KEY` in Secrets Manager.
3. Set `APP_ENVIRONMENT`, `APP_ALLOWED_ORIGINS` (https only), `APP_TRUSTED_PROXY_HOPS` (1 for an AWS load balancer, 2 if Cloudflare is also in front; the Next.js frontend is not counted, and must only be reachable through the load balancer), `APP_EMAIL_BACKEND` (real provider).
