# AVERGEO Local Agent — V0.5 foundation

This package is the local capability boundary for the Windows agent.

## Current scope

- Exposes only `agent.health` and `workspace.list`.
- Workspace access is limited to explicitly configured roots.
- Rejects absolute paths, parent traversal, and resolved paths outside an approved root.
- Returns names and entry types only; it does not read file contents.
- Contains no shell, process execution, write, delete, network listener, or autonomous task runner.

## Local development

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -q
```

The server transport, device-signed request protocol, Windows DPAPI key storage, and approval-bound execution adapter are intentionally not enabled yet. They must be added and tested before this agent can connect to a server or perform side effects.

CI validates the capability package independently from the API and dashboard.

The package is intentionally non-executing until the signed transport and approval gate are implemented.
