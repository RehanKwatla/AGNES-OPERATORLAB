<div align="center">

# AGNES OperatorLab

**Evidence-First Sparse Kernel Verification, Benchmarking And AI Optimization Platform**  
*Unifying Isolated Subprocess Execution, SciPy Numerical Verification, Performance Telemetry, and Server-Side Agnes AI Review*

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.14-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.166+-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1+-D71F00?style=flat-square&logo=sqlalchemy&logoColor=white)
![Alembic](https://img.shields.io/badge/Alembic-1.20+-FF6F00?style=flat-square)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-RQ%20Queue-DC382D?style=flat-square&logo=redis&logoColor=white)

[Architecture](#system-architecture) • [Pipeline](#core-pipeline--verification-architecture) • [Capabilities](#key-capabilities) • [Operator Catalog](#operator-catalog) • [Workspaces](#workspaces--screens) • [Getting Started](#getting-started) • [API Contract](#api-endpoints-reference) • [Security](#security--sandbox-isolation)

</div>

---

## Demo

<div align="center">

<video src="./Agnes.mp4" controls playsinline width="100%">
  <a href="./Agnes.mp4">Watch AGNES OperatorLab Demo (Agnes.mp4)</a>
</video>

*If your Markdown viewer does not render inline video, [download/watch `Agnes.mp4`](./Agnes.mp4).*

</div>

---

## Executive Summary

Optimizing numerical kernels and sparse linear algebra operators introduces a critical reliability gap when AI-generated code is evaluated on runtime alone:

- **Unverified Speedups:** A candidate kernel that returns zeros, wrong shapes, `NaN` values, or violates numerical tolerance can execute faster than a baseline while producing completely invalid results.
- **Unsafe Code Execution & Secret Exposure:** Running untrusted candidate kernels in-process or exposing LLM API keys (`AGNES_API_KEY`) to the browser creates severe security and data-exfiltration risks.

**AGNES OperatorLab** eliminates this gap. It is an evidence-first, deterministic operator benchmarking and AI optimization platform that pairs isolated `python -I` subprocess execution with **SciPy CSR reference verification**, **multi-pattern numerical test suites**, **median/p95 runtime & peak memory telemetry**, and **server-side Agnes AI static analysis & optimization suggestions**. A candidate that fails numerical verification never publishes a speedup.

---

## System Architecture

OperatorLab is built around a multi-stage pipeline where candidate kernels are authored or suggested by Agnes AI, executed inside a stripped-environment subprocess sandbox, verified against trusted SciPy references across sparse matrix patterns, and persisted in PostgreSQL with full auditability.

```
┌──────────────────────────────────────────────────────────────────────┐
│                      Vite + React 19 Client                          │
│  ──────────────────────────────────────────────────────────────────  │
│  • Landing, Dashboard, Projects, Operator Workspace, Live Analysis   │
│  • Line-Level Diff Review (Approve/Reject), Execution & Verification │
│  • Proxies /api/* to FastAPI (Zero Agnes API keys in browser)        │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                   FastAPI Backend & RQ Job Queue                     │
│  ──────────────────────────────────────────────────────────────────  │
│  • HS256 JWT Auth (bcrypt) & Workspace-Scoped Ownership Isolation    │
│  • Server-Side Agnes AI Client (Static Analysis & Kernel Suggestions)│
│  • PostgreSQL + SQLAlchemy 2.1 (Migrations via Alembic 1.20)         │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                Restricted Subprocess Runner (python -I)              │
│  ──────────────────────────────────────────────────────────────────  │
│  • Stripped Env, Private Temp Dir, Wall-Clock & CPU Time Caps        │
│  • macOS sandbox-exec (Denies Network & .env Reads)                  │
│  • 32 MB Output File Cap, No In-Process exec()                       │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
         ┌─────────────────────────┼─────────────────────────┐
         ▼                         ▼                         ▼
┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐
│ Numerical Verifier  │ │ Benchmark Telemetry │ │ Benchmark Compare   │
│ ─────────────────── │ │ ─────────────────── │ │ ─────────────────── │
│ SciPy CSR Reference │ │ Warmup + Timed Runs │ │ Side-by-Side Runs   │
│ Pattern Suite + Tol │ │ Median/P95 & Memory │ │ Speedup Gated on    │
│ abs(c-r) <= atol    │ │ Seed Reproducibility│ │ Numerical PASS      │
└─────────────────────┘ └─────────────────────┘ └─────────────────────┘
```

---

## Core Pipeline & Verification Architecture

### 1. Isolated Subprocess Execution (`backend/app/engine/sandbox.py` & `runner.py`)
- **Zero In-Process `exec()`:** Candidate and baseline Python kernels execute in a separate `python -I` child process with a stripped environment and isolated temporary working directory.
- **Resource & OS Guardrails:** Enforces wall-clock timeout with process-group kill, CPU-time limits, and a 32 MB output-file limit. On macOS, `sandbox-exec` denies outbound network connections and `.env` file reads.
- **Deterministic Seeding:** Inputs are generated from explicit experiment seeds so every run and rerun reproduces identical matrices and measured errors.

### 2. Numerical Verification Engine (`backend/app/engine/verification/`)
- **Trusted Reference:** Sparse matrix multiplication (`sparse-gemm`) is verified against **SciPy CSR multiplication**.
- **Strict Tolerance Rule:** Evaluates `abs(candidate - reference) <= atol + rtol * abs(reference)` (with `rtol = 0` for API runs) across required sparse matrix patterns.
- **Fail-Closed Semantics:** `NaN` outputs, shape mismatches, timeouts, and tolerance breaches fail verification cleanly without fabricating error magnitudes or publishing speedups (`speedup` remains `null` unless verification passes).

### 3. Benchmark Telemetry (`backend/app/engine/benchmarking/`)
- **Measured Execution:** Captures warmup runs, timed sample iterations, median/p95 runtime (`ms`), and peak memory (`tracemalloc`).
- **Side-by-Side Comparison:** `GET /api/v1/benchmarks/compare?left=&right=` compares verified runs while ensuring failed verifications are never reported as successful optimizations.

### 4. Server-Side Agnes AI Integration (`backend/app/ai/`)
- **Key Isolation:** `AGNES_API_KEY` stays strictly on the FastAPI server (`agnes-2.5-flash` when configured) and is never sent to candidate worker environments, frontend bundles, or API responses.
- **5-Section Analysis & Line-Level Diff Review:** Produces static review findings and suggested candidate kernels paired with human-in-the-loop approval/rejection (`POST /api/v1/sources/{id}/review`). Approval records reviewer identity and does **not** bypass numerical verification.

---

## Key Capabilities

- **15-Operator Catalog with Honest Execution Boundaries:** Displays all 15 operator entries. `sparse-gemm`, `blocked-gemm`, `dot-product`, and `layer-normalization` execute against a trusted reference. The other 11 return a structured non-executable error rather than falling through to an unrelated kernel.
- **Zero-Fake-Metrics Guarantee:** All dashboard KPIs, verification tables, benchmark bars, and experiment histories reflect persisted database records from real runs.
- **Formula-Injection-Safe CSV Export:** `GET /api/v1/history.csv` prefixes cells starting with `=`, `+`, `-`, or `@` with a single quote.
- **Input Bounds Enforcement:** Rejects matrix dimensions outside `1..512`, density outside `(0, 1]`, or source uploads exceeding `200,000` characters.
- **Demo Mode & Persistent Sessions:** Includes seeded baseline experiments and a one-click demo login flow alongside standard JWT authentication.

---

## Operator Catalog

| Group | Operators | Execution Status |
| :--- | :--- | :--- |
| **Matrix** | `Sparse GEMM` (`sparse-gemm`) | **Executable** (SciPy CSR reference + pattern suite) |
| **Matrix** | `Blocked GEMM` (`blocked-gemm`) | **Executable** (NumPy matmul reference) |
| **Matrix** | Batched GEMM | Catalog entry (structured non-executable response) |
| **Neural** | `Layer normalization` (`layer-normalization`) | **Executable** (NumPy mean and population variance, epsilon 1e-5, length is `rows`) |
| **Neural** | Tiled Attention, Flash Attention | Catalog entry (structured non-executable response) |
| **Signal** | Radix-4 FFT, 2D FFT, FIR Convolution | Catalog entry (structured non-executable response) |
| **Vector** | `Dot product` (`dot-product`) | **Executable** (NumPy dot reference, length is `rows`) |
| **Vector** | Tree Reduction, Prefix Scan | Catalog entry (structured non-executable response) |
| **Stencil** | Stencil 3D, Finite Difference, Laplacian 3D | Catalog entry (structured non-executable response) |

---

## Workspaces & Screens

- **Landing Page:** Interactive orbital workflow visualizer, 15-operator catalog filter, and direct prompt handoff into the Operator Workspace.
- **Dashboard & Projects:** Real-time project/experiment counts, throughput charts, and project CRUD management.
- **Operator Workspace:** Configure matrix dimensions (`1..512`), density, dtype (`float64`), absolute tolerance (`atol`), and edit/upload Python candidate kernels.
- **AI Analysis & Optimization Review:** Request server-side Agnes static analysis, inspect red/yellow line-level diffs, and approve or reject candidate suggestions.
- **Execution Monitor, Verification Center & Benchmark Lab:** Track live run status (`queued` → `running` → `succeeded`/`failed`), inspect per-pattern absolute error against `atol`, and compare runtime/memory speedups.
- **Experiment History & Settings:** Filterable run history with safe CSV export and workspace/profile configuration.

---

## Repository Structure

```text
AGNES-OPERATORLAB/
├── .github/workflows/ci.yml        # Automated CI pipeline
├── backend/
│   ├── alembic.ini                 # Alembic migration configuration
│   ├── docker-compose.yml          # PostgreSQL 16 + Redis + Backend services
│   ├── Dockerfile                  # Backend container image
│   ├── pytest.ini                  # Pytest configuration
│   ├── requirements.txt            # Python dependencies (FastAPI, SciPy, SQLAlchemy, RQ)
│   ├── migrations/                 # Alembic migration versions
│   ├── app/
│   │   ├── ai/                     # Server-side Agnes AI client & prompts
│   │   ├── api/router.py           # REST API v1 routes (/api/v1/*)
│   │   ├── core/                   # Auth, JWT, security, rate limiting
│   │   ├── engine/
│   │   │   ├── benchmarking/       # Timer, memory, and statistical aggregation
│   │   │   ├── operators/          # Operator registry, sparse_matmul, dense_matmul
│   │   │   ├── verification/       # SciPy comparator, tolerance & pattern test cases
│   │   │   ├── runner.py           # Subprocess execution orchestrator
│   │   │   └── sandbox.py          # python -I & macOS sandbox-exec isolation
│   │   ├── models/                 # SQLAlchemy 2.1 ORM models
│   │   ├── repositories/           # Bound-parameter database queries
│   │   ├── schemas/                # Pydantic v2 request/response schemas
│   │   ├── services/               # Identity, runs, and history services
│   │   ├── workers/                # Redis + RQ background job workers
│   │   ├── main.py                 # FastAPI application entrypoint
│   │   └── seed.py                 # Deterministic demo dataset seeder
│   └── tests/                      # Pytest suite (test_engine, test_api, test_agnes)
├── docs/
│   ├── API.md                      # REST API contract
│   ├── ARCHITECTURE.md             # System architecture & audit notes
│   ├── BENCHMARK_METHODOLOGY.md    # Timing, memory, and verification rules
│   ├── DATABASE_SCHEMA.md          # PostgreSQL schema documentation
│   ├── SECURITY.md                 # Threat model & sandbox guarantees
│   └── SETUP.md                    # Detailed local & Docker setup
├── public/                         # Favicon & Geist Pixel font assets
├── src/                            # Vite + React 19 + TypeScript frontend
│   ├── api/client.ts               # Typed API client
│   ├── hooks/useLab.ts             # Workspace, auth, and experiment state hook
│   ├── App.tsx                     # Application views & routing
│   ├── PixelField.tsx              # Hero pixel-field background
│   └── live-panels.tsx             # Live analysis & optimization review panels
├── render.yaml                     # Render deployment blueprint
├── package.json                    # Frontend scripts (dev, build, typecheck)
└── README.md
```

---

## Getting Started

### Prerequisites
- **Python:** 3.11+
- **Node.js:** v20+ and `npm`
- **Docker:** For PostgreSQL and Redis (or local instances)

### 1. Backend Setup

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

Backend API will be available at `http://localhost:8000` (Swagger docs at `http://localhost:8000/docs`).

### 2. Frontend Setup

In a separate terminal from the repository root:

```sh
npm install
npm run dev
```

The Vite dev server runs at `http://localhost:5173` and proxies `/api` to `http://localhost:8000`.

---

## Verification & Testing Suite

```sh
# 1. Run Backend Pytest Suite (Engine, Sandbox, Agnes Client, API)
cd backend
docker compose up -d postgres redis
.venv/bin/python -m pytest -v

# 2. Frontend TypeScript Check & Production Build
cd ..
npm run typecheck
npm run build
```

The test suite includes both a valid SciPy-matching sparse multiply and a zero-returning candidate that finishes execution and **fails verification**, confirming that execution completion never implies numerical correctness.

---

## API Endpoints Reference

Base path: `/api/v1`. Authenticated routes require `Authorization: Bearer <token>`. Full specification in [docs/API.md](docs/API.md).

| Method | Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | No | Database `SELECT 1` and Redis ping (`503` if either fails) |
| `POST` | `/auth/register` | No | Create user, workspace, and default settings |
| `POST` | `/auth/login` | No | Issue HS256 JWT (rate-limited per client IP) |
| `GET` | `/auth/me` | Yes | Return current user and workspace |
| `GET` | `/operators` | No | List 15 catalog operators (`sparse-gemm`, `blocked-gemm`, `dot-product`, and `layer-normalization` executable) |
| `GET` | `/operators/{id}` | No | Read single operator definition |
| `GET, POST` | `/projects` | Yes | List and create projects |
| `GET, PATCH, DELETE` | `/projects/{id}` | Yes | Read, update, or delete a project |
| `GET, POST` | `/experiments` | Yes | List and create experiments |
| `GET, DELETE` | `/experiments/{id}` | Yes | Read or delete an experiment |
| `POST` | `/experiments/{id}/candidate` | Yes | Store an editor candidate (does not verify) |
| `GET, POST` | `/experiments/{id}/analysis` | Yes | Read stored analysis or request server-side Agnes static review (fails closed if unconfigured) |
| `POST` | `/experiments/{id}/suggestions` | Yes | Store an Agnes candidate while preserving baseline |
| `POST` | `/sources/{id}/review` | Yes | Approve or reject a suggestion (records reviewer identity) |
| `POST` | `/runs` | Yes | Queue/execute experiment in isolated subprocess |
| `POST` | `/runs/{id}/rerun` | Yes | Re-queue run with identical experiment seed and sources |
| `GET` | `/runs/{id}` | Yes | Fetch run record |
| `GET` | `/runs/{id}/status` | Yes | Poll run state (`queued`, `running`, `succeeded`, `failed`) |
| `GET` | `/runs/{id}/results` | Yes | Fetch verification & benchmark (`speedup` is `null` if failed) |
| `GET` | `/benchmarks/compare` | Yes | Side-by-side run comparison (`?left=&right=`) |
| `POST` | `/experiments/{id}/scaling-sweep` | Yes | Run multi-size subprocess scaling sweep (`64 → 512`) |
| `GET` | `/history` | Yes | Experiments with latest run summary |
| `GET` | `/history.csv` | Yes | Formula-injection-safe CSV export |
| `GET` | `/activity` | Yes | Activity feed for signed-in user |
| `GET, PATCH` | `/settings` | Yes | Profile and workspace defaults |

---

## Security & Sandbox Isolation

See [docs/SECURITY.md](docs/SECURITY.md) for the full threat model:

- **Credential Protection:** `JWT_SECRET` (minimum 16 chars) and `AGNES_API_KEY` remain strictly server-side. Worker subprocesses receive a stripped environment.
- **Process & Filesystem Isolation:** Candidate code runs via `python -I` in a private temporary directory with wall-clock/CPU timeouts and a 32 MB output cap. On macOS, `sandbox-exec` also denies network access and `.env` reads (on Linux containers, isolation relies on `python -I`, stripped environment variables, and resource limits).
- **Ownership & Input Guards:** Cross-account resource access returns `404` rather than `403`. Queries use SQLAlchemy bound parameters, and validation errors omit submitted input values to prevent password echoing.
