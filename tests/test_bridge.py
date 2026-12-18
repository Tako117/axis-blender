"""RenderBridge with mocked subprocess / ffmpeg: commands, paths, discovery, errors."""
from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path
from typing import ClassVar

import pytest

from axis3d import BlenderNotFoundError, RenderError, ValidationError
from axis3d.rendering import bridge as B
from axis3d.rendering.bridge import (
    RUNNER_PATH,
    Progress,
    RenderBridge,
    blender_candidates,
    build_mux_command,
    common_blender_paths,
    find_blender,
    find_ffmpeg,
    mux_job_path,
)


def spec(**render) -> dict:
    r = {"output": "out/video.mp4", "container": "mp4", "fps": 10, "quality": "HIGH"}
    r.update(render)
    return {
        "render": r,
        "camera": {},
        "timeline": {"fps": 10, "duration_frames": 20, "clips": [{"type": "fade"}]},
        "objects": [{"name": "A", "source": "assets/a.glb"}, {"name": "P", "source": None}],
        "world": {"hdri": "sky.hdr"},
    }


# -- discovery ----------------------------------------------------------------
def test_candidate_order_env_then_path_then_common(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / ("blender.exe" if os.name == "nt" else "blender")
    exe.write_text("x")
    exe.chmod(0o755)
    env = {"AXIS_BLENDER": str(tmp_path / "custom" / "blender"), "PATH": str(bindir), "PATHEXT": ".EXE"}
    cands = blender_candidates(env)
    assert cands[0] == ("AXIS_BLENDER", env["AXIS_BLENDER"])
    assert cands[1][0] == "PATH" and Path(cands[1][1]).resolve() == exe.resolve()
    assert all(src == "common" for src, _ in cands[2:])


def test_find_blender_prefers_existing_env(fake_blender):
    assert find_blender(env={"AXIS_BLENDER": fake_blender, "PATH": ""}) == fake_blender


def test_find_blender_skips_missing_env_and_warns(tmp_path, fake_blender, caplog, monkeypatch):
    monkeypatch.setattr(B, "common_blender_paths", lambda *a, **k: [Path(fake_blender)])
    found = find_blender(env={"AXIS_BLENDER": str(tmp_path / "nope.exe"), "PATH": ""})
    assert found == fake_blender
    assert "does not exist" in caplog.text


def test_find_blender_none(monkeypatch):
    monkeypatch.setattr(B, "common_blender_paths", lambda *a, **k: [])
    assert find_blender(env={"PATH": ""}) is None


def test_find_blender_cache(monkeypatch, fake_blender):
    monkeypatch.setenv("AXIS_BLENDER", fake_blender)
    assert find_blender() == fake_blender
    monkeypatch.setenv("AXIS_BLENDER", "elsewhere")
    assert find_blender() == fake_blender  # cached
    B.clear_blender_cache()
    monkeypatch.setattr(B, "common_blender_paths", lambda *a, **k: [])
    monkeypatch.setenv("PATH", "")
    assert find_blender() is None


def test_common_paths_windows_newest_first(tmp_path):
    for v in ("4.2", "5.2", "4.10"):
        d = tmp_path / "Blender Foundation" / f"Blender {v}"
        d.mkdir(parents=True)
        (d / "blender.exe").write_text("x")
    paths = common_blender_paths("win32", {"ProgramFiles": str(tmp_path)})
    versions = [p.parent.name for p in paths if p.parent.name.startswith("Blender ")]
    assert versions == ["Blender 5.2", "Blender 4.10", "Blender 4.2"]
    assert any("Steam" in str(p) for p in paths)


def test_common_paths_mac_and_linux(tmp_path):
    mac = common_blender_paths("darwin", {"HOME": str(tmp_path)})
    assert all(str(p).endswith("Blender") for p in mac)
    linux = [str(p).replace("\\", "/") for p in common_blender_paths("linux", {"HOME": str(tmp_path)})]
    assert "/usr/bin/blender" in linux and "/snap/bin/blender" in linux
    assert any("flatpak" in p for p in linux)


def test_find_ffmpeg_order(monkeypatch):
    assert find_ffmpeg({"AXIS_FFMPEG": "/x/ffmpeg"}) == "/x/ffmpeg"
    import imageio_ffmpeg

    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", lambda: "/bundled/ffmpeg")
    assert find_ffmpeg({"PATH": ""}) == "/bundled/ffmpeg"

    def boom():
        raise RuntimeError("no binary")

    monkeypatch.setattr(imageio_ffmpeg, "get_ffmpeg_exe", boom)
    assert find_ffmpeg({"PATH": ""}) is None


# -- command / paths ----------------------------------------------------------
def test_build_command(fake_blender, tmp_path):
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    cmd = br._build_command(Path("spec.json"), None)
    assert cmd == [fake_blender, "--background", "--factory-startup", "--python-exit-code", "1",
                   "--python", str(RUNNER_PATH), "--", "--spec", "spec.json"]
    assert br._build_command(Path("s.json"), 7)[-2:] == ["--frame", "7"]
    assert RUNNER_PATH.is_file()


def test_resolve_outputs_video_still_sequence(tmp_path):
    r = RenderBridge.resolve_outputs({"output": "renders/x.mov", "container": "mp4"}, cwd=tmp_path)
    assert r["output"] == str(tmp_path / "renders" / "x.mp4")
    assert r["frames_dir"] == str(tmp_path / "renders" / "x_frames")
    s = RenderBridge.resolve_outputs({"output": "renders/x.mp4", "container": "mp4"}, still_frame=3, cwd=tmp_path)
    assert s["output"] == str(tmp_path / "renders" / "x.png")
    assert s["frames_dir"] == str(tmp_path / "renders")
    j = RenderBridge.resolve_outputs({"output": "shot.jpg"}, still_frame=1, cwd=tmp_path)
    assert j["output"].endswith("shot.jpg")
    q = RenderBridge.resolve_outputs({"output": "frames/seq.png", "container": None}, cwd=tmp_path)
    assert q["output"] == q["frames_dir"] == str(tmp_path / "frames" / "seq")
    absolute = tmp_path / "abs" / "v.webm"
    a = RenderBridge.resolve_outputs({"output": str(absolute), "container": "webm"}, cwd=Path("/elsewhere"))
    assert a["output"] == str(absolute)
    d = RenderBridge.resolve_outputs({"container": "mp4"}, cwd=tmp_path)
    assert d["output"].endswith("axis_out.mp4")


def test_resolve_inputs(tmp_path):
    s = RenderBridge.resolve_inputs(spec(), cwd=tmp_path)
    assert s["objects"][0]["source"] == str(tmp_path / "assets" / "a.glb")
    assert s["objects"][1]["source"] is None
    assert s["world"]["hdri"] == str(tmp_path / "sky.hdr")
    assert spec()["objects"][0]["source"] == "assets/a.glb"  # input untouched


def test_validate_spec(tmp_path, caplog):
    with pytest.raises(ValidationError, match="timeline"):
        RenderBridge._validate({"render": {}, "camera": {}})
    RenderBridge._validate({"render": {}, "camera": {}, "timeline": {"clips": []}})
    assert "no clips" in caplog.text


def test_dry_run_writes_utf8_spec(tmp_path, chdir_tmp, fake_blender):
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    s = spec()
    s["objects"][0]["name"] = "Двигатель"
    out = br.render(s, dry_run=True)
    data = json.loads(Path(out).read_text(encoding="utf-8"))
    assert data["objects"][0]["name"] == "Двигатель"
    assert data["render"]["output"] == str(chdir_tmp / "out" / "video.mp4")
    assert (chdir_tmp / "out" / "video_frames").is_dir()


def test_no_blender_raises_friendly(tmp_path, chdir_tmp, no_blender):
    br = RenderBridge(workdir=tmp_path / "w")
    assert br.blender is None
    with pytest.raises(BlenderNotFoundError, match="AXIS_BLENDER"):
        br.render(spec())
    assert Path(br.render(spec(), dry_run=True)).name == f"scene_spec_{os.getpid()}.json"
    with pytest.raises(BlenderNotFoundError):
        br.inspect("x.glb")


def test_frame_total():
    assert RenderBridge._frame_total(spec(), 5) == 1
    assert RenderBridge._frame_total(spec(), None) == 20
    assert RenderBridge._frame_total(spec(frame_start=3, frame_end=7), None) == 5


# -- running (mocked Popen) ---------------------------------------------------
class FakePopen:
    lines: ClassVar[list[str]] = []
    code = 0
    calls: ClassVar[list[list[str]]] = []

    def __init__(self, cmd, **kw):
        FakePopen.calls.append(cmd)
        assert kw["stderr"] == subprocess.STDOUT and kw["encoding"] == "utf-8"
        self.stdout = io.StringIO("".join(line + "\n" for line in self.lines))

    def wait(self):
        return self.code


@pytest.fixture
def popen(monkeypatch):
    FakePopen.lines, FakePopen.code, FakePopen.calls = [], 0, []
    monkeypatch.setattr(B.subprocess, "Popen", FakePopen)
    return FakePopen


def test_run_blender_logs_and_progress(tmp_path, fake_blender, popen, caplog):
    caplog.set_level("INFO", logger="axis3d")
    popen.lines = ["Blender 5.2", "[axis][warn] something odd", "00:01.0  render | Saved: 'f_0001.png'",
                   "Saved: 'f_0002.png'", "[axis][error] clip failed", "[axis][info] note"]
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    logp = br.run_blender(["blender"], total_frames=2)
    assert logp.exists() and "something odd" in logp.read_text(encoding="utf-8")
    assert br.last_log == logp
    assert "frame 1 / 2" in caplog.text and "frame 2 / 2" in caplog.text
    assert "blender: something odd" in caplog.text and "blender: clip failed" in caplog.text


def test_run_blender_failure_has_tail_and_log(tmp_path, fake_blender, popen):
    popen.lines = [f"line {i}" for i in range(50)] + ["Traceback: boom"]
    popen.code = 1
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    with pytest.raises(RenderError) as err:
        br.run_blender(["blender"])
    msg = str(err.value)
    assert "exit code 1" in msg and "Traceback: boom" in msg and "line 49" in msg
    assert "line 5\n" not in msg  # only the last 30 lines
    assert "Full log:" in msg and str(br.last_log) in msg


def test_run_blender_cannot_start(tmp_path, fake_blender, monkeypatch):
    def nope(*a, **k):
        raise FileNotFoundError("no such file")

    monkeypatch.setattr(B.subprocess, "Popen", nope)
    with pytest.raises(RenderError, match="could not start"):
        RenderBridge(blender=fake_blender, workdir=tmp_path).run_blender(["blender"])


def test_render_still_skips_mux(tmp_path, chdir_tmp, fake_blender, popen, monkeypatch):
    monkeypatch.setattr(RenderBridge, "_mux_if_requested", lambda *a: pytest.fail("muxed a still"))
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    out = br.render(spec(), still_frame=4)
    assert out == str(chdir_tmp / "out" / "video.png")
    assert popen.calls[0][-2:] == ["--frame", "4"]


def test_render_video_muxes(tmp_path, chdir_tmp, fake_blender, popen, monkeypatch):
    seen = {}

    def fake_mux(self, spec_path, quality):
        seen["q"] = quality
        return "muxed.mp4"

    monkeypatch.setattr(RenderBridge, "_mux_if_requested", fake_mux)
    br = RenderBridge(blender=fake_blender, workdir=tmp_path / "w")
    stale = mux_job_path(br.workdir / f"scene_spec_{os.getpid()}.json")
    stale.write_text("stale")
    assert br.render(spec()) == str(chdir_tmp / "out" / "video.mp4")
    assert seen["q"] == "HIGH"
    assert not stale.exists()  # stale job removed before the run  # stale job removed before the run


def test_render_mux_failure_returns_frames(tmp_path, chdir_tmp, fake_blender, popen, monkeypatch):
    monkeypatch.setattr(RenderBridge, "_mux_if_requested", lambda *a: None)
    out = RenderBridge(blender=fake_blender, workdir=tmp_path / "w").render(spec())
    assert out == str(chdir_tmp / "out" / "video_frames")


def test_render_sequence_has_no_mux(tmp_path, chdir_tmp, fake_blender, popen, monkeypatch):
    monkeypatch.setattr(RenderBridge, "_mux_if_requested", lambda *a: pytest.fail("muxed a sequence"))
    out = RenderBridge(blender=fake_blender, workdir=tmp_path / "w").render(
        spec(output="frames/seq", container=None))
    assert out == str(chdir_tmp / "frames" / "seq")


# -- muxing (mocked ffmpeg) ---------------------------------------------------
def test_mux_command_mp4_range():
    cmd = build_mux_command("ffmpeg", {"frames_dir": "F", "output": "o.mp4", "fps": 24,
                                       "frame_start": 5, "frame_end": 14}, "MEDIUM")
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-framerate") + 1] == "24"
    assert cmd[cmd.index("-start_number") + 1] == "5"
    assert cmd[cmd.index("-frames:v") + 1] == "10"
    assert cmd[cmd.index("-i") + 1] == str(Path("F") / "frame_%04d.png")
    assert cmd[cmd.index("-c:v") + 1] == "libx264" and cmd[cmd.index("-crf") + 1] == "23"
    assert "+faststart" in cmd and cmd[-1] == "o.mp4"
    assert "pad=ceil(iw/2)*2:ceil(ih/2)*2" in cmd


def test_mux_command_webm_mkv():
    webm = build_mux_command("ff", {"frames_dir": "F", "output": "o.webm", "fps": 30})
    assert "libvpx-vp9" in webm and "-start_number" not in webm and "+faststart" not in webm
    mkv = build_mux_command("ff", {"frames_dir": "F", "output": "o.mkv", "fps": 30}, "LOW")
    assert "libx264" in mkv and mkv[mkv.index("-crf") + 1] == "28" and "+faststart" not in mkv


def _job(tmp_path) -> Path:
    job = {"frames_dir": str(tmp_path / "f"), "output": str(tmp_path / "o.mp4"), "fps": 10,
           "frame_start": 1, "frame_end": 3}
    spec_path = tmp_path / "scene_spec_1.json"
    mux_job_path(spec_path).write_text(json.dumps(job), encoding="utf-8")
    return spec_path


def test_mux_success(tmp_path, fake_blender, monkeypatch):
    calls = []
    monkeypatch.setattr(B, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(B.subprocess, "run",
                        lambda cmd, **k: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    br = RenderBridge(blender=fake_blender, workdir=tmp_path)
    spec_path = _job(tmp_path)
    assert br._mux_if_requested(spec_path) == str(tmp_path / "o.mp4")
    assert calls and calls[0][0] == "ffmpeg"
    assert not mux_job_path(tmp_path / "scene_spec_1.json").exists()


def test_mux_failure_warns_and_cleans(tmp_path, fake_blender, monkeypatch, caplog):
    monkeypatch.setattr(B, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(B.subprocess, "run",
                        lambda cmd, **k: subprocess.CompletedProcess(cmd, 1, "", "bad codec"))
    br = RenderBridge(blender=fake_blender, workdir=tmp_path)
    assert br._mux_if_requested(_job(tmp_path)) is None
    assert "bad codec" in caplog.text and "frames kept" in caplog.text
    assert not mux_job_path(tmp_path / "scene_spec_1.json").exists()


def test_mux_without_ffmpeg(tmp_path, fake_blender, monkeypatch, caplog):
    monkeypatch.setattr(B, "find_ffmpeg", lambda: None)
    br = RenderBridge(blender=fake_blender, workdir=tmp_path)
    assert br._mux_if_requested(_job(tmp_path)) is None
    assert "imageio-ffmpeg" in caplog.text


def test_mux_job_path():
    assert mux_job_path(Path("w") / "scene_spec_42.json") == Path("w") / "scene_spec_42.mux.json"


def test_mux_no_job(tmp_path, fake_blender):
    assert RenderBridge(blender=fake_blender, workdir=tmp_path)._mux_if_requested(tmp_path / "s.json") is None


# -- inspect / progress -------------------------------------------------------
def test_inspect(tmp_path, fake_blender, monkeypatch):
    def fake_run(self, cmd, total, label):
        assert label == "inspect" and "--inspect" in cmd
        out = Path(cmd[cmd.index("--out") + 1])
        out.write_text(json.dumps({"source": "x", "objects": [{"name": "A"}]}), encoding="utf-8")
        return out

    monkeypatch.setattr(RenderBridge, "run_blender", fake_run)
    br = RenderBridge(blender=fake_blender, workdir=tmp_path)
    assert br.inspect(tmp_path / "x.glb")["objects"] == [{"name": "A"}]
    monkeypatch.setattr(RenderBridge, "run_blender", lambda *a, **k: None)
    with pytest.raises(RenderError, match="no output"):
        br.inspect(tmp_path / "x.glb")


def test_progress_eta():
    t = iter([0.0, 10.0, 20.0])
    p = Progress(4, clock=lambda: next(t))
    p.start()
    assert p.feed("nothing") is None
    assert p.feed("Saved: 'a.png'") == "frame 1 / 4, ETA 00:30"
    assert p.feed("12:00.1  render | Saved: 'b.png'") == "frame 2 / 4, ETA 00:20"
    assert B._fmt_secs(3725) == "1:02:05"


def test_default_workdir(monkeypatch, tmp_path):
    monkeypatch.setenv("AXIS_WORKDIR", str(tmp_path / "wd"))
    assert B.default_workdir() == tmp_path / "wd"
    monkeypatch.delenv("AXIS_WORKDIR")
    assert B.default_workdir().name == "axis"
