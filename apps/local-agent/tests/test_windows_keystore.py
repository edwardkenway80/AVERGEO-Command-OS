import os
from pathlib import Path
import pytest
from avergeo_agent.windows_keystore import DPAPIKeyStore, DPAPIError


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI integration test")
def test_dpapi_round_trip(tmp_path: Path):
    store = DPAPIKeyStore(tmp_path / "device-key.dpapi", entropy=b"avergeo-agent-v1")
    seed = bytes(range(32))
    store.save(seed)
    assert store.load() == seed
    assert (tmp_path / "device-key.dpapi").read_bytes() != seed


def test_dpapi_refuses_non_windows(tmp_path: Path):
    if os.name == "nt":
        pytest.skip("Non-Windows guard only")
    with pytest.raises(DPAPIError, match="only on Windows"):
        DPAPIKeyStore(tmp_path / "key").save(bytes(32))
