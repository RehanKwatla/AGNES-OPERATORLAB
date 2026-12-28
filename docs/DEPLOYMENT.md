# AGNES OperatorLab — Deployment Guide

## Render Blueprint (`render.yaml`)

The repository ships a complete [`render.yaml`](../render.yaml) deploying:

- **`agnes-operatorlab-api`** (Docker web service from `backend/Dockerfile`, health check `/api/v1/health`)
- **`agnes-operatorlab-db`** (PostgreSQL 16)
- **`agnes-operatorlab-redis`** (Redis 7)

### Required Environment Variables

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | Yes | Provided automatically by Render Postgres. |
| `REDIS_URL` | Yes | Provided automatically by Render Key Value. |
| `JWT_SECRET` | Yes | Auto-generated (`generateValue: true`); use 32+ random bytes. |
| `CORS_ORIGINS` | Yes | Comma-separated allowed frontend origins. |
| `AGNES_API_KEY` | For AI features | Set manually in Render dashboard (`sync: false`). Never commit. |
| `AGNES_MODEL` | Optional | Defaults to `agnes-2.5-flash`. |
| `RQ_ASYNC` | Optional | `false` on Render free tier; `true` when running a dedicated RQ worker. |

### Remote MCP Endpoint

Once deployed behind HTTPS:

```text
https://<your-deployed-backend>/mcp/
```

Include `Authorization: Bearer <jwt>` on every request. Do **not** expose the current local subprocess runner as an unrestricted public multi-tenant execution service without running worker containers under strict OS isolation (Bubblewrap/Docker/gVisor with network egress disabled and cgroup memory limits enforced).

## Docker Compose (Local Full Stack)

```bash
cd backend
docker compose up -d postgres redis
# Start API connected to local Docker services:
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

## Database Migrations

`backend/entrypoint.sh` runs Alembic migrations automatically on container startup (`alembic upgrade head`).
