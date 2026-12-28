# AGNES OperatorLab — MCP Integration Guide

AGNES OperatorLab exposes an official **Model Context Protocol (MCP)** server (`backend/app/mcp_server.py`) supporting both:

- **Local `stdio` transport:** `python -m app.mcp_server`
- **Authenticated Streamable HTTP transport:** `http://127.0.0.1:8000/mcp` (guarded by Bearer JWT middleware in `backend/app/main.py`)

## Prerequisites

1. Start the OperatorLab backend (with PostgreSQL/Redis or local DB configured in `backend/.env`):
   ```bash
   cd backend
   .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Obtain an OperatorLab Bearer JWT (`POST /api/v1/auth/login` or `/api/v1/auth/register`) and export it in your shell:
   ```bash
   export OPERATORLAB_API_TOKEN="<your-jwt>"
   ```

## Client Configurations

### 1. Claude Code
Copy [claude-code.mcp.json](./mcp-clients/claude-code.mcp.json) to `.mcp.json` in your project root, or register via CLI:
```bash
claude mcp add operatorlab \
  -e OPERATORLAB_API_URL=http://127.0.0.1:8000 \
  -e OPERATORLAB_API_TOKEN="$OPERATORLAB_API_TOKEN" \
  -- /Users/sarthak/Desktop/agenes/backend/.venv/bin/python -m app.mcp_server
```
Or for Streamable HTTP:
```bash
claude mcp add --transport http operatorlab http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer $OPERATORLAB_API_TOKEN"
```

### 2. Cursor
Copy [cursor.mcp.json](./mcp-clients/cursor.mcp.json) to `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` (global). Both `stdio` (`operatorlab`) and Streamable HTTP (`operatorlab-http`) definitions are included.

### 3. VS Code Copilot
- **Automatic:** Install the **AGNES OperatorLab** VS Code extension (`v1.2.0`), sign in once, and the extension registers `http://127.0.0.1:8000/mcp` automatically via `vscode.lm.registerMcpServerDefinitionProvider`.
- **Manual:** Copy [vscode-copilot.mcp.json](./mcp-clients/vscode-copilot.mcp.json) to `.vscode/mcp.json` in your workspace. VS Code will securely prompt for the Bearer JWT on first start.

## Remote Deployment & Security Notes

- Always terminate **HTTPS** in front of `/mcp` when deploying beyond `127.0.0.1`.
- Never commit `OPERATORLAB_API_TOKEN` or `AGNES_API_KEY` into `.mcp.json` / `.cursor/mcp.json` / `.vscode/mcp.json`; use environment variables or `${input:...}` secret prompts.
- Keep `AGNES_API_KEY` strictly on the backend server.
- Human-in-the-loop gate: `review_candidate` blocks `decision="approved"` unless `human_confirmed=True`, which an agent should only pass after explicit user confirmation.
