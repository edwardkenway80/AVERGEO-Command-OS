from __future__ import annotations

import os
from abc import ABC, abstractmethod

from avergeo_agent.windows_keystore import _windows_dpapi


class SecretProtector(ABC):
    @abstractmethod
    def protect(self, value: bytes) -> bytes: ...

    @abstractmethod
    def unprotect(self, value: bytes) -> bytes: ...


class DPAPIProtector(SecretProtector):
    """Protects journal secrets for the current Windows user with DPAPI."""

    def protect(self, value: bytes) -> bytes:
        return _windows_dpapi(value, protect=True, entropy=b"avergeo-command-os-journal-v1")

    def unprotect(self, value: bytes) -> bytes:
        return _windows_dpapi(value, protect=False, entropy=b"avergeo-command-os-journal-v1")
