from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from avergeo_agent.capabilities import WorkspaceRoot


@dataclass(frozen=True)
class AgentConfig:
    server_url: str
    device_id: str
    key_path: Path
    journal_path: Path
    workspace_roots: tuple[WorkspaceRoot, ...]
    poll_interval: float = 10.0

    @classmethod
    def load(cls, path: Path) -> "AgentConfig":
        data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        if set(data) != {"server_url", "device_id", "key_path", "journal_path", "workspace_roots", "poll_interval"}:
            raise ValueError("Agent config has missing or unexpected fields")
        if not isinstance(data["server_url"], str) or not isinstance(data["device_id"], str):
            raise ValueError("Invalid server or device identity")
        roots = data["workspace_roots"]
        if not isinstance(roots, list) or len(roots) > 32:
            raise ValueError("Invalid workspace allowlist")
        entries = []
        for item in roots:
            if not isinstance(item, dict) or set(item) != {"name", "path"}:
                raise ValueError("Invalid workspace root entry")
            entries.append(WorkspaceRoot(item["name"], Path(item["path"])))
        return cls(data["server_url"], data["device_id"], Path(data["key_path"]),
                   Path(data["journal_path"]), tuple(entries), float(data["poll_interval"]))

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "server_url": self.server_url, "device_id": self.device_id,
            "key_path": str(self.key_path), "journal_path": str(self.journal_path),
            "workspace_roots": [{"name": r.name, "path": str(r.path)} for r in self.workspace_roots],
            "poll_interval": self.poll_interval,
        }
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(temporary, path)
