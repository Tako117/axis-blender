"""Tests that need a real Blender. Skipped unless AXIS_BLENDER is set.

    AXIS_BLENDER=/path/to/blender pytest -m blender
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

pytestmark = [
    pytest.mark.blender,
    pytest.mark.skipif(not os.environ.get("AXIS_BLENDER"), reason="set AXIS_BLENDER to run Blender tests"),
]


def blender() -> str:
    exe = os.environ["AXIS_BLENDER"]
    assert Path(exe).is_file(), f"AXIS_BLENDER={exe} does not exist"
    return exe


def test_in_blender_checks():
    """Geometry/material/keying assertions executed inside Blender (bl_checks.py)."""
    res = subprocess.run(
        [blender(), "--background", "--factory-startup", "--python-exit-code", "1",
         "--python", str(HERE / "bl_checks.py")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    out = res.stdout + res.stderr
    assert res.returncode == 0, out[-4000:]
    assert "0 failed" in out, out[-4000:]


def test_doctor_passes():
    res = subprocess.run([sys.executable, "-m", "axis3d", "doctor"], capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, res.stdout + res.stderr


def test_inspect_gizmo(tmp_path):
    asset = ROOT / "examples" / "assets" / "gizmo.glb"
    if not asset.exists():
        pytest.skip("run examples/make_test_assets.py first")
    res = subprocess.run([sys.executable, "-m", "axis3d", "inspect", str(asset), "--json"],
                         capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout[res.stdout.index("{"):])
    meshes = {o["name"] for o in data["objects"] if o["type"] == "MESH"}
    assert meshes == {"Base", "Shaft", "Cap", "Ring"}


def test_still_render(tmp_path):
    """A one-frame draft render end to end, through the public API."""
    sys.path.insert(0, str(ROOT))
    from axis3d import BObject, FadeIn, Scene

    scene = Scene(fps=10, resolution=(160, 90))
    rig = BObject("Rig", components=["A", "B"])
    scene.add(rig)
    scene.play(FadeIn(rig), run_time=0.5)
    out = scene.render(str(tmp_path / "still.png"), still_frame=5, quality="draft")
    assert Path(out).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.skipif(not os.environ.get("AXIS_SLOW"), reason="set AXIS_SLOW=1 to render every example")
def test_all_examples_render():
    res = subprocess.run([sys.executable, str(HERE / "run_examples.py")], capture_output=True, text=True,
                         timeout=3600)
    assert res.returncode == 0, res.stdout[-4000:] + res.stderr[-2000:]
