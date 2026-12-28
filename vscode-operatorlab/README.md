# AGNES OperatorLab for VS Code

A correctness-first numerical optimization, verification, and benchmarking workspace inside VS Code.

## Features

- **Activity Bar Sidebar (`OperatorLab Workbench`)**: 9 collapsible sections covering Connection Status, Selected Operator, Workload Configuration, AI Analysis (*Not a measurement*), Optimization Review, Execution Monitor, Verification Results, Benchmark Results, and Experiment History.
- **Editor Integration**: Select a Python kernel function and run `AGNES: Analyze Selected Code` from the right-click menu or Command Palette without uploading unrelated workspace files.
- **Native VS Code Diff Review**: Compare original vs. candidate code using `vscode.diff`, approve/reject/edit candidates (editing invalidates prior approval & verification), and apply verified optimizations via `WorkspaceEdit` with full undo support.
- **Correctness-First Gate**: Speedup is withheld (`—`) whenever numerical verification fails (`abs_error > atol`).
- **MCP Integration**: Automatically registers the AGNES OperatorLab Streamable HTTP `/mcp` endpoint with VS Code's MCP provider.

## Commands

- `AGNES: Open OperatorLab`
- `AGNES: Check Backend Connection`
- `AGNES: Sign In` / `AGNES: Sign Out`
- `AGNES: Analyze Selected Code`
- `AGNES: Configure Workload`
- `AGNES: Review Optimization`
- `AGNES: Run & Verify`
- `AGNES: View Benchmark Results`
- `AGNES: Apply Verified Optimization`
- `AGNES: Experiment History`
- `OperatorLab: List Operators`

## Backend Configuration

1. Start the backend services:
   ```bash
   cd backend
   docker compose up -d postgres redis
   DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab \
   REDIS_URL=redis://localhost:6379/0 \
   JWT_SECRET=local-dev-secret-at-least-32-characters \
   RQ_ASYNC=false \
   SEED_USER_PASSWORD=operatorlab-local-demo \
   .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Configure `operatorlab.apiUrl` in VS Code Settings (`Cmd+,`) — defaults to `http://127.0.0.1:8000` (remote URLs must use `https://`).

## Installation & Launch

### Install from VSIX
```bash
code --install-extension vscode-operatorlab/agnes-operatorlab-1.1.2.vsix
```
*(On macOS if `code` is not on `PATH`: `"/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" --install-extension vscode-operatorlab/agnes-operatorlab-1.1.2.vsix`.)*

### Extension Development Host
1. Open `vscode-operatorlab/` in VS Code (`code vscode-operatorlab`).
2. Run `npm install && npm run build`.
3. Press `F5` to launch the Extension Development Host.

## End-to-End Demo Workflow

1. Click the **AGNES OperatorLab** icon in the Activity Bar and click **Sign In** (`rehan.khan@atlas-research.dev` / `operatorlab-local-demo`).
2. Open a Python file, select a `sparse_gemm(A, B)` function, right-click → **AGNES: Analyze Selected Code**.
3. Adjust workload parameters (`rows`, `cols`, `inner_dim`, `density`, `seed`, `atol`) and click **Create Experiment**.
4. Click **Analyze with Agnes** (requires `AGNES_API_KEY` on backend) and **Suggest Candidate** (or paste a candidate in section 5).
5. Click **View Native Diff**, then click **Approve**.
6. Click **Run & Verify** to execute in the isolated backend sandbox and inspect **Verification Results** + **Benchmark Results**.
7. Click **Apply Verified Optimization** to review the final diff and apply the verified code to your Python file.
