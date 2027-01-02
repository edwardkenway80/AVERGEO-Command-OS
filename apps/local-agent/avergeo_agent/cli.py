from __future__ import annotations

import argparse
import base64
import json
import os
import signal
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from avergeo_agent.capabilities import CapabilityRuntime
from avergeo_agent.config import AgentConfig
from avergeo_agent.executor import JobExecutor
from avergeo_agent.journal import ExecutionJournal
from avergeo_agent.secret_protection import DPAPIProtector
from avergeo_agent.transport import SignedHTTPTransport
from avergeo_agent.windows_keystore import DPAPIKeyStore
from avergeo_agent.runner import AgentRunner


def _app_dir() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return root / "AVERGEO" / "CommandOS"


def enroll(args: argparse.Namespace) -> int:
    if os.name != "nt":
        raise SystemExit("Device enrollment requires Windows DPAPI.")
    parsed = urlsplit(args.server)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}):
        raise SystemExit("Enrollment requires HTTPS; HTTP is allowed only for loopback development.")
    if parsed.query or parsed.fragment or not parsed.netloc:
        raise SystemExit("Server URL must be an origin/base URL without query or fragment.")
    app_dir = _app_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    key_path = app_dir / "device-key.dpapi"
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    DPAPIKeyStore(key_path, entropy=b"avergeo-agent-device-key-v1").save(seed)
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {"token": args.token, "name": args.name,
               "public_key": base64.b64encode(public).decode("ascii")}
    # Enrollment is a one-time token operation; no device signature exists until the key is registered.
    import urllib.request
    url = args.server.rstrip("/") + "/api/v1/devices/enroll"
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        data = json.loads(response.read(16 * 1024))
    if not isinstance(data, dict) or data.get("status") != "active" or not isinstance(data.get("device_id"), str):
        raise SystemExit("Server did not return a valid enrolled device record.")
    roots = []
    for entry in args.workspace:
        name, separator, path = entry.partition("=")
        if not separator or not name or not path:
            raise SystemExit("Workspace entries must use name=absolute-path.")
        roots.append({"name": name, "path": str(Path(path).expanduser().resolve(strict=True))})
    from avergeo_agent.capabilities import WorkspaceRoot
    config = AgentConfig(args.server.rstrip("/"), data["device_id"], key_path, app_dir / "execution-journal.sqlite3",
                         tuple(WorkspaceRoot(x["name"], Path(x["path"])) for x in roots),
                         max(2.0, args.interval))
    config.save(args.config)
    print(f"Enrolled device {data['device_id']}. Configuration saved to {args.config}.")
    return 0


def run(args: argparse.Namespace) -> int:
    if os.name != "nt":
        raise SystemExit("The production runner requires Windows DPAPI.")
    config = AgentConfig.load(args.config)
    seed = DPAPIKeyStore(config.key_path, entropy=b"avergeo-agent-device-key-v1").load()
    private = Ed25519PrivateKey.from_private_bytes(seed)
    runtime = CapabilityRuntime(config.workspace_roots)
    transport = SignedHTTPTransport(config.server_url, config.device_id, private)
    journal = ExecutionJournal(config.journal_path, DPAPIProtector())
    runner = AgentRunner(transport, JobExecutor(runtime), journal, poll_interval=config.poll_interval)
    stop = threading.Event()
    def shutdown(_signum, _frame):
        stop.set()
    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)
    runner.stop_event = stop
    print("AVERGEO Local Agent started (outbound-only; Ctrl+C to stop).")
    runner.run_forever()
    print("AVERGEO Local Agent stopped.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="avergeo-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    enroll_parser = commands.add_parser("enroll")
    enroll_parser.add_argument("--server", required=True)
    enroll_parser.add_argument("--token", required=True)
    enroll_parser.add_argument("--name", required=True)
    enroll_parser.add_argument("--config", type=Path, default=_app_dir() / "agent.json")
    enroll_parser.add_argument("--interval", type=float, default=10)
    enroll_parser.add_argument("--workspace", action="append", default=[], help="Allowlisted root as name=absolute-path")
    enroll_parser.set_defaults(func=enroll)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--config", type=Path, default=_app_dir() / "agent.json")
    run_parser.set_defaults(func=run)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
