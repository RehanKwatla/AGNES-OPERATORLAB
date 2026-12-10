# AGNES OperatorLab

OperatorLab compares a sparse matrix multiplication candidate with a SciPy CSR reference and records the measured error, runtime, and memory.

The browser does not receive the Agnes API key. A run that fails numerical verification does not publish a speedup.

## Run locally

See [docs/SETUP.md](docs/SETUP.md).

```sh
cd backend
docker compose up -d postgres redis
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload --port 8000
```

In another shell, from the repository root:

```sh
npm install
npm run dev
```

The Vite server proxies `/api` to `http://localhost:8000`.

## Tests

```sh
cd backend
docker compose up -d postgres redis
.venv/bin/python -m pytest
```

The suite includes a real sparse multiply and a candidate that returns zeros. That candidate finishes execution and fails verification.
