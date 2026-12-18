"""Shared fixtures. Authoring-side tests never need Blender."""
from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest

from axis3d.rendering import bridge as bridge_mod


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: pytest.FixtureRequest):
    """Each test gets its own work dir and no inherited Axis/Blender settings."""
    if request.node.get_closest_marker("blender"):
        yield  # Blender tests use the real environment
        return
    # the axis3d logger does not propagate (it prints its own "[axis]" lines); let caplog see it
    monkeypatch.setattr(logging.getLogger("axis3d"), "propagate", True)
    for var in ("AXIS_BLENDER", "AXIS_FFMPEG", "AXIS_DRY_RUN", "AXIS_LOG"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AXIS_WORKDIR", str(tmp_path / "work"))
    bridge_mod.clear_blender_cache()
    yield
    bridge_mod.clear_blender_cache()


@pytest.fixture
def no_blender(monkeypatch: pytest.MonkeyPatch):
    """Make Blender discovery find nothing."""
    monkeypatch.setattr(bridge_mod, "find_blender", lambda *a, **k: None)
    monkeypatch.setattr(bridge_mod, "common_blender_paths", lambda *a, **k: [])
    monkeypatch.setenv("PATH", "")


@pytest.fixture
def fake_blender(tmp_path: Path) -> str:
    """A file that exists where a Blender executable is expected."""
    exe = tmp_path / ("blender.exe" if os.name == "nt" else "blender")
    exe.write_text("not really blender", encoding="utf-8")
    return str(exe)


@pytest.fixture
def chdir_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run the test from an empty temporary working directory."""
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    return cwd
