# AGNES OperatorLab for VS Code

Verify, benchmark, and optimize numerical kernels (`sparse-gemm`, `blocked-gemm`, and the 15-operator catalog) directly inside VS Code and MCP-compatible IDEs.

## Features

- **Automatic MCP Registration:** Registers the AGNES OperatorLab MCP server (`remote` HTTP `/mcp` or `local` stdio `python -m app.mcp_server`).
- **Verify & Benchmark Active Kernel:** Right-click any Python kernel file or run `OperatorLab: Verify & Benchmark Active Kernel` from the Command Palette.
- **OperatorLab Workbench:** Run `OperatorLab: Open Workbench` to inspect the operator catalog and launch checks.

## Settings

- `operatorlab.mode`: `"remote"` (default) or `"local"`
- `operatorlab.apiUrl`: Base URL of the OperatorLab backend (default `http://127.0.0.1:8000`)
- `operatorlab.apiToken`: Optional Bearer token for authenticated API endpoints
- `operatorlab.pythonPath`: Path to local Python interpreter when using `"local"` mode
