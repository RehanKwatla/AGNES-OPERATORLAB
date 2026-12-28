# Contributing to AGNES OperatorLab

Thank you for contributing to AGNES OperatorLab.

## Development Setup

1. Start PostgreSQL 16 and Redis 7 (e.g. `cd backend && docker compose up -d postgres redis`).
2. Copy `backend/.env.example` to `backend/.env` and configure local credentials (`AGNES_API_KEY` is optional for non-AI tests).
3. Install backend dependencies: `cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt`.
4. Install frontend dependencies: `npm ci`.
5. Install VS Code extension dependencies: `cd vscode-operatorlab && npm ci`.

## Checks Before Opening a Pull Request

- Backend tests: `cd backend && .venv/bin/pytest -q`
- Frontend typecheck & build: `npx tsc --noEmit && npm run build`
- VS Code extension tests: `cd vscode-operatorlab && npm test`
- Never commit `.env`, API keys, JWTs, or private data.
- Never bypass numerical verification (`max_abs_error <= atol`), speedup withholding, or human approval invariants.
