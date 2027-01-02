import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from avergeo_agent.request_signing import ReplayWindow, RequestAuthenticationError, sign_request, verify_request


def test_signed_request_verifies_once_and_rejects_replay():
    private = Ed25519PrivateKey.generate()
    body = b'{"capability":"agent.health"}'
    signed = sign_request(private, device_id="device-1", timestamp=1000, nonce="nonce-1",
                          method="POST", path="/api/v1/agent/poll", body=body)
    window = ReplayWindow()
    verify_request(private.public_key(), signed, method="POST", path="/api/v1/agent/poll",
                   body=body, replay_window=window, now=1000)
    with pytest.raises(RequestAuthenticationError, match="already been used"):
        verify_request(private.public_key(), signed, method="POST", path="/api/v1/agent/poll",
                       body=body, replay_window=window, now=1000)


def test_body_or_path_tampering_invalidates_signature():
    private = Ed25519PrivateKey.generate()
    signed = sign_request(private, device_id="device-1", timestamp=1000, nonce="nonce-2",
                          method="POST", path="/api/v1/agent/poll", body=b"{}")
    with pytest.raises(RequestAuthenticationError, match="Invalid request signature"):
        verify_request(private.public_key(), signed, method="POST", path="/api/v1/agent/poll",
                       body=b'{"changed":true}', replay_window=ReplayWindow(), now=1000)


def test_stale_request_and_unapproved_method_are_rejected():
    private = Ed25519PrivateKey.generate()
    signed = sign_request(private, device_id="device-1", timestamp=1000, nonce="nonce-3",
                          method="GET", path="/health")
    with pytest.raises(RequestAuthenticationError, match="timestamp"):
        verify_request(private.public_key(), signed, method="GET", path="/health",
                       replay_window=ReplayWindow(), now=2000)
    with pytest.raises(RequestAuthenticationError, match="not allowlisted"):
        sign_request(private, device_id="device-1", timestamp=1000, nonce="nonce-4",
                     method="DELETE", path="/health")


def test_replay_window_expires_old_nonces_and_is_bounded():
    window = ReplayWindow(ttl_seconds=10, max_entries=2)
    assert window.consume("d", "a", 100)
    assert not window.consume("d", "a", 101)
    assert window.consume("d", "b", 101)
    assert window.consume("d", "c", 102)
    assert window.consume("d", "a", 112)
