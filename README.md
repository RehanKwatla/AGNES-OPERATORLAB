<div align="center">

# AGNES OperatorLab

**Correctness-first numerical kernel optimization, verification, and benchmarking workbench with Agnes AI and MCP.**

*Source code → Agnes AI analysis → Multi-candidate generation → AST diversity → Human approval → Isolated execution → Numerical verification → Statistical benchmarking.*

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.166.0-009688?style=flat-square&logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/MCP_SDK-2.4.0-6E56CF?style=flat-square)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=flat-square&logo=redis&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?style=flat-square&logo=react&logoColor=black)

[Architecture](#system-architecture) • [Pipeline](#core-pipeline--key-capabilities) • [Operators](#domain-reference-tables) • [MCP Integration](#mcp-integration) • [Getting Started](#getting-started--verification) • [API](#api-endpoints-reference) • [Security](#security--limitations)

</div>

---

## Executive Summary

Optimizing numerical kernels with AI coding assistants often fails silently:

- Generated implementations can return wrong numerical results while claiming impressive speedups.
- Benchmarks mix import, warm-up, and execution timings without reproducible seeds or tolerance checks.
- AI agents can attempt to self-approve and execute unreviewed code without human consent.
- Results are disconnected across the web app, VS Code editor, and external AI coding agents.

**AGNES OperatorLab** solves these deterministically using a single FastAPI backend shared across the React web app, VS Code extension (`v1.2.3`), and official **Model Context Protocol (MCP)** server (`32` tools):

- Every candidate executes in an isolated subprocess sandbox and is compared against a trusted NumPy/SciPy reference oracle (`max_abs_error <= atol`).
- **Speedup is withheld (`null`)** unless verification passes and execution succeeds.
- Human approval is bound server-side to the authenticated user, experiment, exact `candidate_sha256`, and `workload_snapshot`; MCP agents cannot self-approve.

---

## System Architecture

```text
  React Web App (Vercel)     VS Code Extension (v1.2.3)     MCP Clients (stdio / HTTP)
            │                           │                              │
            └───────────────────────────┼──────────────────────────────┘
                                        ▼
                      FastAPI Backend (/api/v1/* & /mcp/)
                  JWT Auth • Ownership Checks • Rate Limiting
                       │                │                │
                       ▼                ▼                ▼
              Agnes AI Layer    PostgreSQL 16     Isolated Sandbox Runner
            (agnes-2.5-flash)    + Redis 7      python -I • rlimit • oracle
```

```mermaid
flowchart LR
    Agent["MCP Client (Claude Code / Cursor / VS Code / Inspector)"]
    Stdio["stdio: python -m app.mcp_server"]
    Http["Streamable HTTP: /mcp/ (Bearer JWT)"]
    API["FastAPI Backend (/api/v1/*)"]
    Agnes["Agnes AI (agnes-2.5-flash)"]
    Runner["Isolated Subprocess Sandbox + NumPy/SciPy Oracle"]
    Store["PostgreSQL 16 + Redis 7"]

    Agent -->|local| Stdio --> API
    Agent -->|remote HTTPS| Http --> API
    API --> Agnes
    API --> Runner
    API --> Store
```

---

## Core Pipeline & Key Capabilities

1. **Source Capture & Experiment Configuration** — Capture Python numerical functions from the web app, VS Code (`AGNES: Analyze Selected Code`), or MCP (`create_experiment`) with deterministic dimensions, density, seed, and `atol`.
2. **Agnes AI Bottleneck Analysis (`agnes-2.5-flash`)** — Server-side analysis produces structured findings clearly labeled as hypotheses (`measured: false`), keeping `AGNES_API_KEY` off clients.
3. **Multi-Candidate Generation & AST Diversity** — Generate single suggestions or Nucleus Sampling (`Top-p`) 5-candidate batches with AST deduplication, Jaccard similarity, diversity scoring, and strategy classification.
4. **Human-in-the-Loop Approval Gate** — Review diffs in the native VS Code diff editor or Web UI. Approvals bind to `user_id`, `candidate_sha256`, and `workload_snapshot`; editing the candidate or workload invalidates approval.
5. **Isolated Execution, Verification & Benchmarking** — Executes reference, baseline, and candidate in separate `python -I` subprocesses. Imports, double-run determinism checks, and warm-up runs are excluded from `time.perf_counter()` measurements. Speedup is returned only when `max_abs_error <= atol`.

---

## Domain Reference Tables

### Executable vs. Catalog Operators

| Operator Code | Entry Point / Oracle | Status |
|---|---|---|
| `sparse-gemm` | `sparse_gemm` — `scipy.sparse.csr_matrix` multiplication | Executable |
| `blocked-gemm` | `dense_gemm` — dense NumPy matrix multiplication | Executable |
| `dot-product` | `dot_product` — `numpy.dot` | Executable |
| `layer-normalization` | `layer_norm` — NumPy mean/variance normalization | Executable |
| `tree-reduction` | `tree_reduction` — `numpy.sum` | Executable |
| `prefix-scan` | `prefix_scan` — `numpy.cumsum` | Executable |
| `radix-4-fft` | `radix4_fft` — `numpy.fft.fft` | Executable |
| `fir-convolution` | `fir_convolution` — `numpy.convolve(..., mode="same")` | Executable |
| `finite-difference` | `finite_difference` — central finite difference | Executable |
| Remaining catalog entries | See `list_operators` MCP tool | Catalog-only |

### MCP Integration

- **SDK:** Official Python `mcp 2.4.0` (`MCPServer("AGNES OperatorLab")`)
- **Transports:** Local `stdio` (`python -m app.mcp_server`) and authenticated Streamable HTTP (`/mcp/`)
- **Registered Tools:** **32 tools** — see [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md) and [docs/MCP_SETUP.md](docs/MCP_SETUP.md)
- **Registry Metadata:** [server.json](server.json)
- **Client Configs:** [claude-code.mcp.json](docs/mcp-clients/claude-code.mcp.json), [claude-desktop.mcp.json](docs/mcp-clients/claude-desktop.mcp.json), [cursor.mcp.json](docs/mcp-clients/cursor.mcp.json), [vscode-copilot.mcp.json](docs/mcp-clients/vscode-copilot.mcp.json), [remote-http.mcp.json](docs/mcp-clients/remote-http.mcp.json)

---

## Workspaces & Repository Structure

```text
.
├── backend/                  # FastAPI API, SQLAlchemy models, Alembic, Agnes AI, sandbox, MCP server
│   ├── app/
│   │   ├── api/router.py     # REST endpoints (/api/v1/*)
│   │   ├── ai/               # Agnes analyzer & optimizer
│   │   ├── engine/           # Operators, runner, sandbox, comparator, benchmarking
│   │   ├── services/         # Identity, runs, history, intelligence
│   │   ├── main.py           # FastAPI app + /mcp Streamable HTTP auth middleware
│   │   └── mcp_server.py     # 32 MCP tools + ui://operatorlab/workbench.html resource
│   ├── tests/                # Backend pytest suite (incl. test_mcp.py)
│   ├── docker-compose.yml    # Local PostgreSQL 16 + Redis 7 + API/worker
│   └── Dockerfile            # Production container image
├── src/                      # React + Vite frontend
├── vscode-operatorlab/       # VS Code extension v1.2.3 (4-stage scientific sidebar)
├── plugin/                   # Antigravity plugin metadata & skill
├── docs/                     # Architecture, setup, deployment, MCP guides & client configs
├── .github/workflows/ci.yml  # Backend, frontend, and VS Code extension CI
├── render.yaml               # Render Blueprint deployment config
├── server.json               # MCP Registry metadata
├── SECURITY.md               # Security policy & isolation disclosure
├── CONTRIBUTING.md           # Contribution guide
└── CHANGELOG.md              # Release notes
```

---

## Getting Started & Verification

### Prerequisites
- Python 3.12+
- Node.js 22+
- Docker (for local PostgreSQL 16 & Redis 7)

### Backend Setup
```bash
cd backend
docker compose up -d postgres redis
cp .env.example .env   # Configure DATABASE_URL, REDIS_URL, JWT_SECRET, AGNES_API_KEY
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

### Frontend & VS Code Extension Setup
```bash
npm ci && npm run dev
cd vscode-operatorlab && npm ci && npm test
```

### Verification Commands
```bash
# Backend tests (72 tests incl. MCP)
cd backend && .venv/bin/pytest -q

# Frontend typecheck & production build
npx tsc --noEmit && npm run build

# VS Code extension tests
cd vscode-operatorlab && npm test

# MCP Inspector CLI protocol check
cd backend && npx -y @modelcontextprotocol/inspector --cli .venv/bin/python -m app.mcp_server --method tools/list
```

---

## API Endpoints Reference

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/health` | Public | Backend, Agnes config, and worker mode status |
| `POST` | `/api/v1/auth/register`, `/api/v1/auth/login` | Public | Account creation & JWT issuance |
| `GET` | `/api/v1/operators` | Public | Operator catalog and executable status |
| `GET/POST` | `/api/v1/projects` | JWT | Project management |
| `GET/POST` | `/api/v1/experiments` | JWT | Experiment CRUD & workload configuration |
| `POST` | `/api/v1/experiments/{id}/analysis` | JWT | Agnes AI bottleneck analysis |
| `POST` | `/api/v1/experiments/{id}/suggestions` | JWT | Generate optimization candidate |
| `POST` | `/api/v1/experiments/{id}/candidate` | JWT | Submit candidate source |
| `POST` | `/api/v1/experiments/{id}/candidates/generate` | JWT | Multi-candidate Nucleus Sampling batch |
| `GET/POST` | `/api/v1/sources/{id}/review` | JWT | Read bound approval status / record human review |
| `POST` | `/api/v1/runs` | JWT | Execute verification & benchmark run |
| `GET` | `/api/v1/runs/{id}/status`, `/results` | JWT | Poll run lifecycle & retrieve results |
| `POST` | `/api/v1/runs/{id}/cancel` | JWT | Cancel active run |
| `GET` | `/api/v1/history`, `/api/v1/history.csv` | JWT | Experiment history & CSV export |
| `POST/GET` | `/mcp/` | Bearer JWT | Streamable HTTP MCP server endpoint |

---

## Security & Limitations

- **Secrets:** Keep `AGNES_API_KEY`, `DATABASE_URL`, `REDIS_URL`, and `JWT_SECRET` strictly in server environment variables (`backend/.env` or Render dashboard). Never commit `.env` files.
- **Sandbox scope:** The subprocess runner uses `python -I`, stripped environment variables, `RLIMIT_CPU`/`RLIMIT_FSIZE`, process-group timeout kills, and macOS `sandbox-exec` (network + secret-file deny) or Linux Python-level guards. On macOS, `RLIMIT_AS` is not enforced by the kernel; on Linux, Python-level guards are not a hard boundary against C extensions/`ctypes`. **Do not expose this runner as an unrestricted public multi-tenant execution service** without hardened container workers.
- **License:** No root `LICENSE` file has been applied yet. Recommended license for public distribution: **MIT License** (pending repository owner approval).
- See [SECURITY.md](SECURITY.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for reporting vulnerabilities and contributing.
