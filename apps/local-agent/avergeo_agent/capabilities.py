from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


class CapabilityDenied(PermissionError):
    """Raised when a requested local capability is not allowlisted."""


@dataclass(frozen=True)
class WorkspaceRoot:
    name: str
    path: Path


class CapabilityRuntime:
    """Read-only local capability boundary; deliberately exposes no shell API."""

    ALLOWED_CAPABILITIES = frozenset({"agent.health", "workspace.list"})

    def __init__(self, workspace_roots: tuple[WorkspaceRoot, ...]):
        roots: dict[str, Path] = {}
        for root in workspace_roots:
            if not root.name or root.name in roots:
                raise ValueError("Workspace root names must be unique and non-empty")
            resolved = root.path.expanduser().resolve(strict=True)
            if not resolved.is_dir():
                raise ValueError(f"Workspace root is not a directory: {root.name}")
            roots[root.name] = resolved
        self._roots = roots

    def invoke(self, capability: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = arguments or {}
        if capability not in self.ALLOWED_CAPABILITIES:
            raise CapabilityDenied(f"Capability is not allowlisted: {capability}")
        if capability == "agent.health":
            return {"status": "ok", "capabilities": sorted(self.ALLOWED_CAPABILITIES)}
        if capability == "workspace.list":
            return self._list_workspace(args)
        raise CapabilityDenied("Capability is not implemented")

    def _list_workspace(self, args: dict[str, Any]) -> dict[str, Any]:
        root_name = args.get("root")
        relative_path = args.get("path", ".")
        if not isinstance(root_name, str) or root_name not in self._roots:
            raise CapabilityDenied("Workspace root is not allowlisted")
        if not isinstance(relative_path, str):
            raise CapabilityDenied("Workspace path must be a string")
        requested = Path(relative_path)
        if requested.is_absolute() or any(part == ".." for part in requested.parts):
            raise CapabilityDenied("Absolute paths and parent traversal are denied")

        root = self._roots[root_name]
        target = (root / requested).resolve(strict=True)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise CapabilityDenied("Resolved path escapes the configured workspace") from exc
        if not target.is_dir():
            raise CapabilityDenied("Workspace listing target must be a directory")

        entries = []
        for child in sorted(target.iterdir(), key=lambda item: item.name.casefold()):
            try:
                resolved_child = child.resolve(strict=True)
                resolved_child.relative_to(root)
            except (OSError, ValueError):
                # Ignore broken links and symlinks that leave the approved root.
                continue
            entries.append({
                "name": child.name,
                "kind": "directory" if resolved_child.is_dir() else "file",
            })
        return {"root": root_name, "path": relative_path, "entries": entries}
