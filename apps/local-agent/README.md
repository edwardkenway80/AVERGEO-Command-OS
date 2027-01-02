# AVERGEO Local Agent — V0.9

V0.9 adds a narrow local execution runtime. It executes only the registered read-only actions `agent.health` and `workspace.list`.

## Execution boundary

- Jobs are structured data, never shell commands or Python snippets.
- Unknown actions, malformed envelopes, and unexpected fields are rejected.
- Workspace access is limited to explicitly configured roots.
- Absolute paths, parent traversal, and symlink escapes are rejected.
- Results are JSON-encoded and limited to 8 KiB.
- No write, delete, subprocess, shell, deployment, file-content read, or external network capability exists.
- Approval-required actions remain non-executable in this release, even if a job was authorized in the queue. Execution-time approval/device binding is a prerequisite for enabling them.

## Configuration

Construct `CapabilityRuntime` with explicit `WorkspaceRoot(name, path)` entries. Do not configure a drive root such as `D:\\`; configure individual project directories.

The executor is a library boundary in this release. The signed gateway exposes a start/result lifecycle, but a fully unattended Windows polling service is deferred to a later release.

## Development

Use Python 3.12, install with `pip install -e ".[dev]"`, then run `pytest -q`.
