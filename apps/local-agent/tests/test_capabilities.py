from pathlib import Path

import pytest

from avergeo_agent.capabilities import CapabilityDenied, CapabilityRuntime, WorkspaceRoot


def test_health_and_allowlisted_workspace_listing(tmp_path: Path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "readme.txt").write_text("not returned", encoding="utf-8")
    runtime = CapabilityRuntime((WorkspaceRoot("projects", tmp_path),))

    assert runtime.invoke("agent.health")["status"] == "ok"
    result = runtime.invoke("workspace.list", {"root": "projects"})
    assert result["entries"] == [
        {"name": "notes", "kind": "directory"},
        {"name": "readme.txt", "kind": "file"},
    ]
    assert "not returned" not in str(result)


def test_unknown_capabilities_and_unapproved_roots_are_denied(tmp_path: Path):
    runtime = CapabilityRuntime((WorkspaceRoot("projects", tmp_path),))
    with pytest.raises(CapabilityDenied):
        runtime.invoke("shell.execute", {"command": "whoami"})
    with pytest.raises(CapabilityDenied):
        runtime.invoke("workspace.list", {"root": "D-drive"})


def test_parent_traversal_and_absolute_paths_are_denied(tmp_path: Path):
    runtime = CapabilityRuntime((WorkspaceRoot("projects", tmp_path),))
    with pytest.raises(CapabilityDenied):
        runtime.invoke("workspace.list", {"root": "projects", "path": "../"})
    with pytest.raises(CapabilityDenied):
        runtime.invoke("workspace.list", {"root": "projects", "path": str(tmp_path)})


def test_symlink_escape_is_not_listed(tmp_path: Path):
    approved = tmp_path / "approved"
    outside = tmp_path / "outside"
    approved.mkdir()
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    try:
        (approved / "escape").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this runner")
    runtime = CapabilityRuntime((WorkspaceRoot("projects", approved),))
    assert runtime.invoke("workspace.list", {"root": "projects"})["entries"] == []
