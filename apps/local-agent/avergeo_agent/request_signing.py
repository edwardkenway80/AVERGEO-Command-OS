"""Canonical Ed25519 request signing and replay protection."""
from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


class RequestAuthenticationError(ValueError):
    """A signed request is malformed, stale, replayed, or has an invalid signature."""


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _message(device_id: str, timestamp: int, nonce: str, method: str, path: str, body: bytes) -> bytes:
    verb = method.upper()
    if verb not in {"GET", "POST"}:
        raise RequestAuthenticationError("HTTP method is not allowlisted")
    if not device_id or not nonce or len(nonce) > 128:
        raise RequestAuthenticationError("Invalid device identifier or nonce")
    if not path.startswith("/") or "\\n" in path or "\\r" in path or "?" in path or "#" in path:
        raise RequestAuthenticationError("Path must be an absolute path without query or fragment")
    fields = {
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "device_id": device_id,
        "method": verb,
        "nonce": nonce,
        "path": path,
        "timestamp": int(timestamp),
        "version": 1,
    }
    return canonical_json(fields)


@dataclass(frozen=True)
class SignedRequest:
    device_id: str
    timestamp: int
    nonce: str
    signature: str


def sign_request(private_key: Ed25519PrivateKey, *, device_id: str, timestamp: int, nonce: str,
                 method: str, path: str, body: bytes = b"") -> SignedRequest:
    signature = private_key.sign(_message(device_id, timestamp, nonce, method, path, body))
    return SignedRequest(device_id, int(timestamp), nonce, base64.urlsafe_b64encode(signature).decode("ascii"))


class ReplayWindow:
    """Bounded in-memory nonce cache for tests and single-process development only."""
    def __init__(self, ttl_seconds: int = 180, max_entries: int = 100_000):
        if ttl_seconds < 1 or max_entries < 1:
            raise ValueError("Replay window bounds must be positive")
        self.ttl_seconds, self.max_entries = ttl_seconds, max_entries
        self._seen: OrderedDict[tuple[str, str], int] = OrderedDict()
        self._lock = threading.Lock()

    def consume(self, device_id: str, nonce: str, now: int) -> bool:
        cutoff, key = now - self.ttl_seconds, (device_id, nonce)
        with self._lock:
            while self._seen:
                first_key, first_time = next(iter(self._seen.items()))
                if first_time >= cutoff:
                    break
                self._seen.pop(first_key)
            if key in self._seen:
                return False
            self._seen[key] = now
            while len(self._seen) > self.max_entries:
                self._seen.popitem(last=False)
            return True


def verify_request(public_key: Ed25519PublicKey, signed: SignedRequest, *, method: str, path: str,
                   body: bytes = b"", replay_window: ReplayWindow, now: int | None = None,
                   max_clock_skew_seconds: int = 90) -> None:
    current = int(time.time()) if now is None else int(now)
    if abs(current - signed.timestamp) > max_clock_skew_seconds:
        raise RequestAuthenticationError("Request timestamp is outside the accepted clock window")
    try:
        signature = base64.urlsafe_b64decode(signed.signature.encode("ascii"))
        public_key.verify(signature, _message(signed.device_id, signed.timestamp, signed.nonce, method, path, body))
    except (ValueError, UnicodeError, InvalidSignature) as exc:
        raise RequestAuthenticationError("Invalid request signature") from exc
    if not replay_window.consume(signed.device_id, signed.nonce, current):
        raise RequestAuthenticationError("Request nonce has already been used")
