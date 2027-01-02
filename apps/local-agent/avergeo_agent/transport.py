from __future__ import annotations

import json
import secrets
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from avergeo_agent.request_signing import sign_request


class AgentTransportError(ConnectionError):
    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.status = status


class SignedHTTPTransport:
    """HTTPS-only outbound transport. Uses the platform certificate store."""

    def __init__(self, base_url: str, device_id: str, private_key: Ed25519PrivateKey,
                 timeout_seconds: float = 15.0):
        normalized = base_url.rstrip("/")
        parsed = urlsplit(normalized)
        loopback = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        if (parsed.scheme != "https" and not loopback) or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("The agent requires HTTPS; plain HTTP is allowed only for loopback development")
        self.base_url = normalized
        self.device_id = device_id
        self.private_key = private_key
        self.timeout_seconds = timeout_seconds

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not path.startswith("/api/v1/agent/gateway/") and path != "/api/v1/devices/enroll":
            raise ValueError("Endpoint is outside the agent transport allowlist")
        body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if path.startswith("/api/v1/agent/gateway/"):
            signed = sign_request(self.private_key, device_id=self.device_id, timestamp=int(time.time()),
                                  nonce=secrets.token_urlsafe(24), method="POST", path=path, body=body)
            headers.update({
                "X-Agent-Device": signed.device_id,
                "X-Agent-Timestamp": str(signed.timestamp),
                "X-Agent-Nonce": signed.nonce,
                "X-Agent-Signature": signed.signature,
            })
        request = Request(self.base_url + path, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read(64 * 1024 + 1)
                if len(raw) > 64 * 1024:
                    raise AgentTransportError("Server response exceeds the configured limit")
        except HTTPError as exc:
            # Do not include response body: it may contain server-side details.
            raise AgentTransportError(f"Agent gateway returned HTTP {exc.code}", status=exc.code) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise AgentTransportError("Agent gateway is temporarily unreachable") from exc
        try:
            value = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise AgentTransportError("Agent gateway returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise AgentTransportError("Agent gateway response must be a JSON object")
        return value
