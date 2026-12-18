"""The ``axis`` command line (no Blender: discovery and Blender calls are mocked)."""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from axis3d import Scene, cli
from axis3d.cli import Check, find_scene, main, run_doctor


def write(path: Path, body: str) -> Path:
    path.write_text(textwrap.dedent(body), encoding="utf-8")
    return path


SCRIPT_BUILD = """
    from axis3d import Scene, BObject, FadeIn

    def build():
        s = Scene(fps=10)
        rig = BObject("Rig", components=["A"])
        s.add(rig)
        s.play(FadeIn(rig), run_time=1.0)
        return s
"""

SCRIPT_SELF = """
    import argparse
    from axis3d import Scene, BObject, FadeIn

    def main():
        p = argparse.ArgumentParser()
        p.add_argument("--mode", default="a")
        args = p.parse_args()
        s = Scene(fps=10)
        s.add(BObject("Rig"))
        s.play(FadeIn("Rig"))
        print("MODE", args.mode, s.render("out_" + args.mode + ".mp4"))

    if __name__ == "__main__":
        main()
"""


def test_version(capsys):
    assert main(["version"]) == 0
    out = capsys.readouterr().out
    assert "axis-blender 0.3.0" in out and "import axis3d" in out


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert "0.3.0" in capsys.readouterr().out


def test_no_command_is_usage_error():
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_render_build_function_dry_run(tmp_path, chdir_tmp, capsys, no_blender):
    script = write(tmp_path / "shot.py", SCRIPT_BUILD)
    assert main(["render", str(script), "--dry-run", "--quality", "draft", "--range", "1-5"]) == 0
    out = capsys.readouterr().out.strip().splitlines()[-1]
    assert Path(out).name.startswith("scene_spec_") and out.endswith(".json")
    import json

    spec = json.loads(Path(out).read_text(encoding="utf-8"))
    assert spec["render"]["output"] == str(chdir_tmp / "renders" / "shot.mp4")
    assert spec["render"]["preset"] == "draft"
    assert (spec["render"]["frame_start"], spec["render"]["frame_end"]) == (1, 5)


def test_render_still_and_output(tmp_path, chdir_tmp, capsys, no_blender):
    script = write(tmp_path / "shot.py", SCRIPT_BUILD)
    assert main(["render", str(script), "--dry-run", "--still", "3", "-o", "pics/x.png", "--engine", "CYCLES"]) == 0
    import json

    spec = json.loads(Path(capsys.readouterr().out.strip().splitlines()[-1]).read_text(encoding="utf-8"))
    assert spec["render"]["output"] == str(chdir_tmp / "pics" / "x.png")
    assert spec["render"]["engine"] == "CYCLES"


def test_render_self_rendering_script_gets_args(tmp_path, chdir_tmp, capsys, no_blender, monkeypatch):
    script = write(tmp_path / "self.py", SCRIPT_SELF)
    assert main(["render", str(script), "--dry-run", "--", "--mode", "sun"]) == 0
    out = capsys.readouterr()
    assert "MODE sun" in out.out and "running it as a script" in out.err


def test_render_without_blender_reports_error(tmp_path, chdir_tmp, capsys, no_blender):
    script = write(tmp_path / "shot.py", SCRIPT_BUILD)
    assert main(["render", str(script)]) == 1
    assert "Blender not found" in capsys.readouterr().err


def test_render_missing_script(tmp_path, capsys):
    assert main(["render", str(tmp_path / "nope.py")]) == 2
    assert "not found" in capsys.readouterr().err


def test_bad_range():
    with pytest.raises(SystemExit):
        main(["render", "x.py", "--range", "5"])


def test_find_scene_variants():
    s = Scene()
    assert find_scene({"scene": s}) is s
    assert find_scene({"other": s}) is s
    assert find_scene({"a": s, "b": Scene()}) is None  # ambiguous
    assert find_scene({"build": lambda: s}) is s
    assert find_scene({"build": lambda needs_arg: s}) is None
    assert find_scene({"build": lambda: 3}) is None
    assert find_scene({}) is None


def test_doctor_all_pass(tmp_path, fake_blender):
    checks = run_doctor(blender_finder=lambda: fake_blender, version_of=lambda b: (4, 2, 1),
                        ffmpeg_finder=lambda: "ffmpeg", workdir=tmp_path / "wd")
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]
    names = [c.name for c in checks]
    assert names[:2] == ["Python >= 3.10", "runner.py shipped"]
    assert "Blender >= 4.2" in names


def test_doctor_old_blender_and_no_ffmpeg(tmp_path, fake_blender):
    checks = {c.name: c for c in run_doctor(blender_finder=lambda: fake_blender, version_of=lambda b: (3, 6, 0),
                                            ffmpeg_finder=lambda: None, workdir=tmp_path)}
    assert not checks["Blender >= 4.2"].ok and "4.2" in checks["Blender >= 4.2"].fix
    assert not checks["ffmpeg (video muxing)"].ok and "imageio-ffmpeg" in checks["ffmpeg (video muxing)"].fix


def test_doctor_no_blender_fix_mentions_env(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    checks = {c.name: c for c in run_doctor(blender_finder=lambda: None, ffmpeg_finder=lambda: "f",
                                            workdir=tmp_path)}
    fix = checks["Blender found"].fix
    assert "$env:AXIS_BLENDER" in fix and "set AXIS_BLENDER=" in fix
    monkeypatch.setattr(cli.sys, "platform", "linux")
    checks = {c.name: c for c in run_doctor(blender_finder=lambda: None, ffmpeg_finder=lambda: "f",
                                            workdir=tmp_path)}
    assert "export AXIS_BLENDER=" in checks["Blender found"].fix


def test_doctor_unreadable_version(tmp_path, fake_blender):
    checks = {c.name: c for c in run_doctor(blender_finder=lambda: fake_blender, version_of=lambda b: None,
                                            ffmpeg_finder=lambda: "f", workdir=tmp_path)}
    assert not checks["Blender version"].ok


def test_doctor_unwritable_workdir(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    checks = {c.name: c for c in run_doctor(blender_finder=lambda: None, ffmpeg_finder=lambda: "f",
                                            workdir=blocker / "sub")}
    assert not checks["work directory writable"].ok and "AXIS_WORKDIR" in checks["work directory writable"].fix


def test_doctor_command_output(monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_doctor", lambda: [Check("A", True, "fine"), Check("B", False, "bad", "do x\nthen y")])
    assert main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "PASS  A" in out and "FAIL  B" in out and "fix: do x" in out and "then y" in out
    monkeypatch.setattr(cli, "run_doctor", lambda: [Check("A", True, "fine")])
    assert main(["doctor"]) == 0
    assert "All checks passed" in capsys.readouterr().out


def test_blender_version_parsing(monkeypatch):
    import subprocess

    monkeypatch.setattr(cli.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, "Blender 4.2.3 LTS\nbuild date", ""))
    assert cli.blender_version("blender") == (4, 2, 3)
    monkeypatch.setattr(cli.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "garbage", ""))
    assert cli.blender_version("blender") is None

    def boom(*a, **k):
        raise OSError("nope")

    monkeypatch.setattr(cli.subprocess, "run", boom)
    assert cli.blender_version("blender") is None


def test_inspect_command(tmp_path, monkeypatch, capsys):
    asset = tmp_path / "gizmo.glb"
    asset.write_bytes(b"x")
    data = {"source": str(asset), "objects": [
        {"name": "Gizmo", "type": "EMPTY", "parent": None, "depth": 0},
        {"name": "Shaft", "type": "MESH", "parent": "Gizmo", "depth": 1},
    ]}

    class FakeBridge:
        def inspect(self, path):
            return data

    monkeypatch.setattr(cli, "RenderBridge", FakeBridge)
    assert main(["inspect", str(asset)]) == 0
    out = capsys.readouterr().out
    assert "Gizmo  [EMPTY]" in out and "  Shaft  [MESH]" in out and "1 mesh part" in out
    assert main(["inspect", str(asset), "--json"]) == 0
    assert '"Shaft"' in capsys.readouterr().out


def test_inspect_bad_inputs(tmp_path, capsys):
    assert main(["inspect", str(tmp_path / "x.dae")]) == 2
    assert "unsupported format" in capsys.readouterr().err
    assert main(["inspect", str(tmp_path / "missing.glb")]) == 2
    assert "not found" in capsys.readouterr().err


def test_inspect_without_blender(tmp_path, capsys, no_blender):
    asset = tmp_path / "a.glb"
    asset.write_bytes(b"x")
    assert main(["inspect", str(asset)]) == 1
    assert "Blender not found" in capsys.readouterr().err


def test_module_entry_point():
    import subprocess
    import sys

    res = subprocess.run([sys.executable, "-m", "axis3d", "version"], capture_output=True, text=True)
    assert res.returncode == 0 and "axis-blender" in res.stdout
