# agnes-operatorlab-mcp

Lightweight **Model Context Protocol (MCP)** stdio client for **AGNES OperatorLab**. Connect Claude Code, Cursor, VS Code Copilot, or Claude Desktop to your OperatorLab backend with one command:

```bash
uvx agnes-operatorlab-mcp
# or
pip install agnes-operatorlab-mcp
agnes-operatorlab-mcp
```

## Environment Variables

- `OPERATORLAB_API_URL` — OperatorLab backend URL (default: `https://agnes-operatorlab-api.onrender.com`)
- `OPERATORLAB_API_TOKEN` — Bearer JWT obtained from `POST /api/v1/auth/login`

## Claude Code Quick Connect

```bash
claude mcp add operatorlab \
  -e OPERATORLAB_API_URL=https://agnes-operatorlab-api.onrender.com \
  -e OPERATORLAB_API_TOKEN="$OPERATORLAB_API_TOKEN" \
  -- uvx agnes-operatorlab-mcp
```

## Safety Invariants

- Human approval is required out-of-band in the OperatorLab Web UI or VS Code extension (`request_approval` / `review_candidate` never self-approve).
- Speedup is withheld (`null`) unless numerical verification passes (`max_abs_error <= atol`).
- `AGNES_API_KEY` stays strictly on the backend server.
