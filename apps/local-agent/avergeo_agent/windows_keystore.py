"""Windows DPAPI wrapper for protecting a 32-byte Ed25519 private seed."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path


class DPAPIError(OSError):
    pass


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes):
    buffer = ctypes.create_string_buffer(data)
    return _DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte))), buffer


def _windows_dpapi(data: bytes, *, protect: bool, entropy: bytes | None = None) -> bytes:
    if os.name != "nt":
        raise DPAPIError("Windows DPAPI is available only on Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(_DATA_BLOB),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_DATA_BLOB),
        wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    source, source_buffer = _blob(data)
    entropy_blob, entropy_buffer = _blob(entropy) if entropy else (_DATA_BLOB(0, None), None)
    output = _DATA_BLOB()
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(source), "AVERGEO Command OS device key",
            ctypes.byref(entropy_blob) if entropy else None, None, None, 0, ctypes.byref(output))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(source), None,
            ctypes.byref(entropy_blob) if entropy else None, None, None, 0, ctypes.byref(output))
    if not ok:
        raise DPAPIError(ctypes.get_last_error(), "Windows DPAPI operation failed")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(output.pbData)


class DPAPIKeyStore:
    """Stores a private seed protected for the current Windows user account."""
    def __init__(self, path: Path, *, entropy: bytes | None = None):
        self.path, self.entropy = Path(path), entropy

    def save(self, private_seed: bytes) -> None:
        if len(private_seed) != 32:
            raise ValueError("Ed25519 private seed must be exactly 32 bytes")
        protected = _windows_dpapi(private_seed, protect=True, entropy=self.entropy)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_bytes(protected)
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(self.path)

    def load(self) -> bytes:
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        seed = _windows_dpapi(self.path.read_bytes(), protect=False, entropy=self.entropy)
        if len(seed) != 32:
            raise DPAPIError("Protected key file did not contain a valid Ed25519 seed")
        return seed
