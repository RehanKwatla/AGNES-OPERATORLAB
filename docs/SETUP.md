# Setup

## Requirements

- Python 3.12 or newer
- Node.js with npm
- Docker, for PostgreSQL 16 and Redis 7

## Backend

From `backend/`:

```sh
docker compose up -d postgres redis
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `JWT_SECRET` to a random string of at least 16 characters. Leave `AGNES_API_KEY` empty until you have a key. The key is read only by the API process.

```sh
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload --port 8000
```

`python -m app.seed` inserts the operator catalogue and, when `SEED_USER_PASSWORD` is set, one local user, one workspace, and one project. It does not insert runs or benchmark numbers.

The local demo account in `.env.example` is `rehan.khan@atlas-research.dev` with password `operatorlab-local-demo`. Change both before any shared deployment.

To run the API and the queue worker in containers:

```sh
docker compose up --build
```

The worker container runs `rq worker`. Do not point that worker at an unsandboxed `exec()` of candidate code. The job calls `app.engine.runner.run_operator`, which starts a separate Python process.

## Frontend

From the repository root:

```sh
npm install
npm run dev
```

Open `http://localhost:5173`. Sign in, create a project, and run Sparse GEMM, blocked GEMM, dot product, or layer normalization. The other catalogue operators are visible and return `not_executable` if a run is requested. Layer normalization uses a vector of length `rows` and epsilon `1e-5`.

## Tests

Backend tests need Postgres and Redis on localhost.

```sh
cd backend
.venv/bin/python -m pytest
```

From the repository root:

```sh
npx tsc --noEmit
```
