# AGNES OperatorLab — MCP Setup & Client Compatibility

AGNES OperatorLab uses the official Python **Model Context Protocol SDK (`mcp 2.4.0`)** to expose **32 tools** and the `ui://operatorlab/workbench.html` MCP App resource over:

- **Local `stdio` transport:** `python -m app.mcp_server`
- **Authenticated Streamable HTTP transport:** `https://<backend-host>/mcp/` (local: `http://127.0.0.1:8000/mcp/`)

```mermaid
flowchart LR
    Agent["AI Client (Claude Code / Cursor / VS Code / MCP Inspector)"]
    Stdio["stdio: python -m app.mcp_server"]
    Http["Streamable HTTP: /mcp/ (Bearer JWT)"]
    API["FastAPI Backend (/api/v1/*)"]
    Agnes["Agnes AI (agnes-2.5-flash)"]
    Sandbox["Isolated Subprocess Sandbox + NumPy/SciPy Oracle"]
    DB["PostgreSQL 16 + Redis 7"]

    Agent -->|local| Stdio --> API
    Agent -->|remote HTTPS| Http --> API
    API --> Agnes
    API --> Sandbox
    API --> DB
```

## Client Compatibility Matrix

| Client | Transport | Status in This Repo | Notes |
|---|---|---|---|
| **MCP Inspector (`@modelcontextprotocol/inspector`)** | `stdio` | **Verified** | Tested `--cli ... --method tools/list` |
| **Python MCP SDK (`mcp.client.stdio`)** | `stdio` | **Verified** | Full E2E Sparse GEMM workflow tested against live backend |
| **Python MCP SDK (`mcp.client.streamable_http`)** | Streamable HTTP | **Verified** | Auth 401 gate, 2-user ownership isolation, approval binding, PASS/FAIL runs tested |
| **Claude Code** | `stdio` / HTTP | **Config Ready (Auth Required)** | CLI installed locally; live run blocked on `claude /login`. See [claude-code.mcp.json](./mcp-clients/claude-code.mcp.json) |
| **Claude Desktop** | `stdio` | **Config Ready (Untested)** | See [claude-desktop.mcp.json](./mcp-clients/claude-desktop.mcp.json) |
| **Claude Remote Custom Connectors** | Streamable HTTP (HTTPS) | **Config Ready (Plan-Restricted / Untested)** | Requires paid Claude plan supporting remote MCP connectors + HTTPS endpoint |
| **Cursor** | `stdio` / HTTP | **Config Ready (Untested)** | See [cursor.mcp.json](./mcp-clients/cursor.mcp.json) |
| **VS Code (Copilot / Extension)** | Streamable HTTP | **Config Ready** | See [vscode-copilot.mcp.json](./mcp-clients/vscode-copilot.mcp.json) |
| **ChatGPT Custom MCP Integrations** | Streamable HTTP (HTTPS) | **Documented (Plan-Restricted / Untested)** | Requires workspace/plan support for remote MCP connectors and OAuth/HTTPS |
| **Grok-compatible MCP clients** | `stdio` / HTTP | **Documented (Untested)** | Use [remote-http.mcp.json](./mcp-clients/remote-http.mcp.json) |

## Quick Start (Local `stdio`)

```bash
export OPERATORLAB_API_URL=http://127.0.0.1:8000
export OPERATORLAB_API_TOKEN="<jwt-from-/api/v1/auth/login>"
cd backend
.venv/bin/python -m app.mcp_server
```

## Quick Start (Streamable HTTP)

```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

Point clients at `http://127.0.0.1:8000/mcp/` with header `Authorization: Bearer <jwt>`.
*(Use the trailing slash `/mcp/` to avoid HTTP `307` redirects on `POST`.)*
