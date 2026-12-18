"""The Render Bridge.

Turns a scene spec into a ``blender --background`` run and finishes the job
afterwards:

1. resolves every output path against the caller's working directory,
2. writes the spec (UTF-8 JSON) into the work directory,
3. launches Blender with the runner, streaming its output into a log file and
   printing ``frame N / total, ETA`` progress,
4. muxes rendered PNG frames into a video with ffmpeg (authoring side only;
   Blender never encodes video).

No ``bpy`` import here: this is authoring-side code.
"""
from __future__ import annotations

import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, Any

from ..core.exceptions import BlenderNotFoundError, RenderError, ValidationError
from ..core.logging import get_logger

log = get_logger("bridge")

#: The script Blender executes. Ships inside the package (see pyproject).
RUNNER_PATH = Path(__file__).resolve().with_name("runner.py")
_RUNNER = RUNNER_PATH  # backwards-compatible alias

#: Image extensions a still render may keep as-is.
STILL_EXTENSIONS = (".png", ".jpg", ".jpeg", ".exr")
#: Suffix of the hand-off file the runner writes next to the spec for the mux step.
MUX_JOB_SUFFIX = ".mux.json"
#: Number of Blender output lines quoted in a RenderError.
TAIL_LINES = 30

def mux_job_path(spec_path: Path) -> Path:
    """Where the runner writes the mux job for *spec_path* (``<stem>.mux.json``)."""
    return spec_path.with_name(spec_path.stem + MUX_JOB_SUFFIX)


_CRF = {"LOW": 28, "MEDIUM": 23, "HIGH": 18, "LOSSLESS": 0}

# Cache discovery across RenderBridge instances.
_BLENDER_CACHE: str | None = None


# ---------------------------------------------------------------------------
# Blender discovery
# ---------------------------------------------------------------------------
def _version_key(path: Path) -> tuple[int, ...]:
    """Sort key from a folder name like ``Blender 4.2`` (unknown -> lowest)."""
    for part in reversed(path.parts):
        m = re.search(r"(\d+(?:\.\d+)+)", part)
        if m:
            return tuple(int(x) for x in m.group(1).split("."))
    return (0,)


def _newest_first(paths: Sequence[Path]) -> list[Path]:
    return sorted(paths, key=_version_key, reverse=True)


def common_blender_paths(platform: str | None = None, env: dict[str, str] | None = None) -> list[Path]:
    """Well-known Blender install locations for *platform*, newest version first.

    Args:
        platform: ``sys.platform`` value to use (defaults to the current one).
        env: Environment mapping (defaults to ``os.environ``).

    Returns:
        Candidate executable paths. They are not checked for existence.
    """
    platform = platform or sys.platform
    env = dict(os.environ if env is None else env)
    out: list[Path] = []
    if platform.startswith("win"):
        bases = [env.get("ProgramFiles", r"C:\Program Files"), env.get("ProgramFiles(x86)", "")]
        if env.get("LOCALAPPDATA"):
            bases.append(str(Path(env["LOCALAPPDATA"]) / "Programs"))
        for base in filter(None, bases):
            foundation = Path(base) / "Blender Foundation"
            out += _newest_first(list(foundation.glob("Blender*/blender.exe")))
        steam = Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"
        out.append(steam / "steamapps" / "common" / "Blender" / "blender.exe")
    elif platform == "darwin":
        home = Path(env.get("HOME", str(Path.home())))
        for apps in (Path("/Applications"), home / "Applications"):
            out += _newest_first(list(apps.glob("Blender*.app/Contents/MacOS/Blender")))
    else:
        home = Path(env.get("HOME", str(Path.home())))
        out += [
            Path("/usr/bin/blender"),
            Path("/usr/local/bin/blender"),
            Path("/snap/bin/blender"),
            Path("/var/lib/flatpak/exports/bin/org.blender.Blender"),
            home / ".local/share/flatpak/exports/bin/org.blender.Blender",
        ]
        out += _newest_first(list(Path("/opt").glob("blender*/blender")))
    return out


def blender_candidates(env: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """Ordered ``(source, path)`` candidates: AXIS_BLENDER > PATH > common paths."""
    env = dict(os.environ if env is None else env)
    out: list[tuple[str, str]] = []
    if env.get("AXIS_BLENDER"):
        out.append(("AXIS_BLENDER", env["AXIS_BLENDER"]))
    on_path = shutil.which("blender", path=env.get("PATH"))
    if on_path:
        out.append(("PATH", on_path))
    out += [("common", str(p)) for p in common_blender_paths(env=env)]
    return out


def find_blender(use_cache: bool = True, env: dict[str, str] | None = None) -> str | None:
    """Locate a Blender executable.

    Order: the ``AXIS_BLENDER`` environment variable, then ``blender`` on
    ``PATH``, then the platform's common install locations (newest first).

    Args:
        use_cache: Reuse the result of an earlier successful lookup.
        env: Environment mapping (defaults to ``os.environ``).

    Returns:
        The executable path, or None if nothing was found.
    """
    global _BLENDER_CACHE
    if use_cache and env is None and _BLENDER_CACHE and Path(_BLENDER_CACHE).exists():
        return _BLENDER_CACHE
    for source, cand in blender_candidates(env):
        if Path(cand).is_file():
            if env is None:
                _BLENDER_CACHE = cand
            return cand
        if source == "AXIS_BLENDER":
            log.warning("AXIS_BLENDER=%s does not exist; searching elsewhere", cand)
    return None


def clear_blender_cache() -> None:
    """Forget the cached Blender path (e.g. after changing AXIS_BLENDER)."""
    global _BLENDER_CACHE
    _BLENDER_CACHE = None


# ---------------------------------------------------------------------------
# ffmpeg
# ---------------------------------------------------------------------------
def find_ffmpeg(env: dict[str, str] | None = None) -> str | None:
    """Locate ffmpeg: ``AXIS_FFMPEG`` > ``imageio_ffmpeg`` > ``ffmpeg`` on PATH."""
    env = dict(os.environ if env is None else env)
    if env.get("AXIS_FFMPEG"):
        return env["AXIS_FFMPEG"]
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe:
            return str(exe)
    except Exception:  # not installed, or no bundled binary for this platform
        pass
    return shutil.which("ffmpeg", path=env.get("PATH"))


def build_mux_command(ffmpeg: str, job: dict[str, Any], quality: str = "HIGH") -> list[str]:
    """Build the ffmpeg command that turns the runner's PNG frames into a video.

    Args:
        ffmpeg: ffmpeg executable.
        job: The runner's mux job: ``frames_dir``, ``output``, ``fps`` and
            optional ``frame_start`` / ``frame_end``.
        quality: ``LOW`` / ``MEDIUM`` / ``HIGH`` / ``LOSSLESS``.

    Returns:
        The argument list (no shell).
    """
    pattern = str(Path(job["frames_dir"]) / "frame_%04d.png")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(job["fps"])]
    if job.get("frame_start") is not None:
        cmd += ["-start_number", str(int(job["frame_start"]))]
    cmd += ["-i", pattern]
    if job.get("frame_start") is not None and job.get("frame_end") is not None:
        cmd += ["-frames:v", str(int(job["frame_end"]) - int(job["frame_start"]) + 1)]
    # yuv420p needs even dimensions
    cmd += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    if Path(job["output"]).suffix.lower() == ".webm":
        cmd += ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "32", "-pix_fmt", "yuv420p"]
    else:
        crf = _CRF.get(str(quality).upper(), 18)
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p"]
        if Path(job["output"]).suffix.lower() == ".mp4":
            cmd += ["-movflags", "+faststart"]
    cmd.append(str(job["output"]))
    return cmd


# ---------------------------------------------------------------------------
# progress
# ---------------------------------------------------------------------------
# 4.x: "Saved: 'path'"; 5.x prefixes "00:07.594  render | Saved: 'path'"
_SAVED_RE = re.compile(r"(?:^|\|)\s*Saved:\s*'?(?P<path>[^']+?)'?\s*$")
_AXIS_RE = re.compile(r"^\[axis\]\[(?P<level>\w+)\]\s?(?P<msg>.*)$")


class Progress:
    """Turns Blender's ``Saved:`` lines into ``frame N / total, ETA`` messages."""

    def __init__(self, total: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.total = max(int(total), 1)
        self.done = 0
        self._clock = clock
        self._start: float | None = None

    def start(self) -> None:
        """Start the ETA clock (first frame time includes scene setup)."""
        self._start = self._clock()

    def feed(self, line: str) -> str | None:
        """Consume one output line; return a progress message for saved frames."""
        if not _SAVED_RE.search(line):
            return None
        if self._start is None:
            self.start()
        self.done += 1
        elapsed = self._clock() - (self._start or 0.0)
        remaining = max(self.total - self.done, 0)
        eta = elapsed / self.done * remaining if self.done else 0.0
        return f"frame {self.done} / {self.total}, ETA {_fmt_secs(eta)}"


def _fmt_secs(secs: float) -> str:
    secs = int(round(max(secs, 0.0)))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ---------------------------------------------------------------------------
# bridge
# ---------------------------------------------------------------------------
def default_workdir() -> Path:
    """``AXIS_WORKDIR`` if set, else ``<system temp>/axis``."""
    env = os.environ.get("AXIS_WORKDIR")
    return Path(env) if env else Path(tempfile.gettempdir()) / "axis"


class RenderBridge:
    """Bridges authoring-side scene specs to Blender renders.

    Args:
        blender: Blender executable; discovered with :func:`find_blender` if None.
        workdir: Where the spec, mux job and Blender logs go
            (default :func:`default_workdir`).
    """

    def __init__(self, blender: str | None = None, workdir: str | os.PathLike[str] | None = None) -> None:
        self.blender = blender or find_blender()
        self.workdir = Path(workdir) if workdir else default_workdir()
        self.workdir.mkdir(parents=True, exist_ok=True)
        #: Log file of the most recent Blender run.
        self.last_log: Path | None = None

    # -- discovery (kept for backwards compatibility) ----------------------
    @staticmethod
    def _find_blender() -> str | None:
        return find_blender()

    @staticmethod
    def _find_ffmpeg() -> str | None:
        return find_ffmpeg()

    # -- validation --------------------------------------------------------
    @staticmethod
    def _validate(spec: dict[str, Any]) -> None:
        for key in ("render", "camera", "timeline"):
            if key not in spec:
                raise ValidationError(f"scene spec missing '{key}'")
        if not spec["timeline"].get("clips"):
            log.warning("timeline has no clips; render will be a static frame")

    # -- paths -------------------------------------------------------------
    @staticmethod
    def resolve_outputs(render: dict[str, Any], still_frame: int | None = None,
                        cwd: Path | None = None) -> dict[str, Any]:
        """Return a copy of *render* with absolute ``output`` and ``frames_dir``.

        Relative paths resolve against *cwd* (default: the caller's working
        directory), never against Blender's.

        * still: ``output`` gets an image extension (``.png`` unless it has one).
        * video: ``output`` gets the container extension; frames go to
          ``<output stem>_frames/`` next to it.
        * image sequence: ``output`` (minus any extension) is the frames folder.
        """
        cwd = Path(cwd) if cwd else Path.cwd()
        render = dict(render)
        raw = Path(str(render.get("output") or "render/axis_out.mp4")).expanduser()
        out = raw if raw.is_absolute() else cwd / raw
        out = Path(os.path.normpath(out))
        container = render.get("container")
        if still_frame is not None:
            if out.suffix.lower() not in STILL_EXTENSIONS:
                out = out.with_suffix(".png")
            render["output"] = str(out)
            render["frames_dir"] = str(out.parent)
        elif container:
            if out.suffix.lower() != f".{container}":
                out = out.with_suffix(f".{container}")
            render["output"] = str(out)
            render["frames_dir"] = str(out.parent / f"{out.stem}_frames")
        else:
            frames = out.with_suffix("") if out.suffix else out
            render["output"] = str(frames)
            render["frames_dir"] = str(frames)
        return render

    @staticmethod
    def resolve_inputs(spec: dict[str, Any], cwd: Path | None = None) -> dict[str, Any]:
        """Return a copy of *spec* whose asset ``source`` and HDRI paths are absolute.

        Blender runs with its own working directory, so every relative input
        path is resolved here, against *cwd* (default: the caller's cwd).
        """
        cwd = Path(cwd) if cwd else Path.cwd()

        def absolute(p: str | None) -> str | None:
            if not p:
                return p
            path = Path(p).expanduser()
            return str(Path(os.path.normpath(path if path.is_absolute() else cwd / path)))

        spec = dict(spec)
        spec["objects"] = [dict(o, source=absolute(o.get("source"))) for o in spec.get("objects", [])]
        if spec.get("world"):
            spec["world"] = dict(spec["world"], hdri=absolute(spec["world"].get("hdri")))
        return spec

    # -- spec io -----------------------------------------------------------
    def _write_spec(self, spec: dict[str, Any]) -> Path:
        # one spec per process: concurrent renders (two terminals, CI jobs) don't overwrite each other
        path = self.workdir / f"scene_spec_{os.getpid()}.json"
        path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def _build_command(self, spec_path: Path, still_frame: int | None) -> list[str]:
        cmd = [
            self.blender or "blender",
            "--background",
            "--factory-startup",
            "--python-exit-code", "1",
            "--python", str(RUNNER_PATH),
            "--", "--spec", str(spec_path),
        ]
        if still_frame is not None:
            cmd += ["--frame", str(int(still_frame))]
        return cmd

    # -- running -----------------------------------------------------------
    def _new_log_path(self, stem: str = "blender") -> Path:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        return self.workdir / f"{stem}_{stamp}_{os.getpid()}.log"

    def run_blender(self, cmd: list[str], total_frames: int = 1, label: str = "render") -> Path:
        """Run Blender, stream its output to a log file and report progress.

        Args:
            cmd: Full Blender command (no shell).
            total_frames: Frames expected, for the progress/ETA display.
            label: Short name used in messages and the log file name.

        Returns:
            The log file path.

        Raises:
            RenderError: Blender could not start or exited non-zero. The message
                carries the last 30 lines of output and the log path.
        """
        log_path = self._new_log_path(f"blender_{label}")
        self.last_log = log_path
        log.info("Blender log: %s", log_path)
        tail: collections.deque[str] = collections.deque(maxlen=TAIL_LINES)
        progress = Progress(total_frames)
        env = dict(os.environ)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        except OSError as exc:
            raise RenderError(f"could not start Blender ({cmd[0]}): {exc}") from exc
        progress.start()
        with open(log_path, "w", encoding="utf-8") as fh:
            stream: IO[str] = proc.stdout  # type: ignore[assignment]
            for raw in stream:
                line = raw.rstrip("\r\n")
                fh.write(line + "\n")
                tail.append(line)
                self._echo(line, progress)
            code = proc.wait()
        if code != 0:
            quoted = "\n".join(f"    {t}" for t in tail)
            raise RenderError(
                f"Blender {label} failed (exit code {code}). Last {len(tail)} lines:\n"
                f"{quoted}\nFull log: {log_path}"
            )
        return log_path

    @staticmethod
    def _echo(line: str, progress: Progress) -> None:
        msg = progress.feed(line)
        if msg:
            log.info(msg)
            return
        m = _AXIS_RE.match(line)
        if not m:
            return
        level = m.group("level").lower()
        if level in ("error", "critical"):
            log.error("blender: %s", m.group("msg"))
        elif level in ("warn", "warning"):
            log.warning("blender: %s", m.group("msg"))
        else:
            log.debug("blender: %s", m.group("msg"))

    # -- muxing (authoring side only) --------------------------------------
    def _mux_if_requested(self, spec_path: Path, quality: str = "HIGH") -> str | None:
        """Mux the frames listed in the spec's mux job; warn (never raise) on failure."""
        job_path = mux_job_path(spec_path)
        if not job_path.exists():
            return None
        frames_dir = "unknown"
        try:
            job = json.loads(job_path.read_text(encoding="utf-8"))
            frames_dir = job["frames_dir"]
            ffmpeg = find_ffmpeg()
            if not ffmpeg:
                raise RenderError("no ffmpeg found (pip install imageio-ffmpeg, set AXIS_FFMPEG, "
                                  "or put ffmpeg on PATH)")
            cmd = build_mux_command(ffmpeg, job, quality)
            log.info("muxing %s -> %s", frames_dir, job["output"])
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", stdin=subprocess.DEVNULL)
            if res.returncode != 0:
                err = (res.stderr or res.stdout or "").strip().splitlines()[-5:]
                raise RenderError(f"ffmpeg exited with {res.returncode}: {' | '.join(err)}")
            log.info("muxed video -> %s", job["output"])
            return str(job["output"])
        except Exception as exc:
            log.warning("muxing failed, frames kept in %s: %s", frames_dir, exc)
            return None
        finally:
            job_path.unlink(missing_ok=True)

    # -- render ------------------------------------------------------------
    def prepare(self, spec: dict[str, Any], still_frame: int | None = None) -> tuple[dict[str, Any], Path, list[str]]:
        """Validate *spec*, resolve its paths, write it, and build the command.

        Returns:
            ``(spec, spec_path, command)``.
        """
        self._validate(spec)
        spec = self.resolve_inputs(spec)
        spec["render"] = self.resolve_outputs(spec["render"], still_frame)
        spec_path = self._write_spec(spec)
        return spec, spec_path, self._build_command(spec_path, still_frame)

    @staticmethod
    def _frame_total(spec: dict[str, Any], still_frame: int | None) -> int:
        if still_frame is not None:
            return 1
        r = spec["render"]
        if r.get("frame_start") is not None and r.get("frame_end") is not None:
            return int(r["frame_end"]) - int(r["frame_start"]) + 1
        return max(int(spec["timeline"].get("duration_frames", 1)), 1)

    def render(self, spec: dict[str, Any], still_frame: int | None = None, dry_run: bool = False) -> str:
        """Render *spec* in Blender.

        Args:
            spec: Scene spec from ``Scene.to_dict()`` (with resolved render settings).
            still_frame: Render only this frame, as a still image.
            dry_run: Write the spec and print the command without launching Blender.

        Returns:
            The output path (video file, image, or frames folder); for a dry run
            the spec path.

        Raises:
            BlenderNotFoundError: No Blender executable was found.
            RenderError: Blender failed.
        """
        spec, spec_path, cmd = self.prepare(spec, still_frame)
        output = str(spec["render"]["output"])
        Path(spec["render"]["frames_dir"]).mkdir(parents=True, exist_ok=True)
        Path(output).parent.mkdir(parents=True, exist_ok=True)

        if dry_run or not self.blender:
            log.info("spec    : %s", spec_path)
            log.info("runner  : %s", RUNNER_PATH)
            log.info("output  : %s", output)
            log.info("command : %s", subprocess.list2cmdline(cmd))
            if not dry_run:
                raise BlenderNotFoundError(
                    "Blender not found. Set AXIS_BLENDER to blender's path or put 'blender' on PATH "
                    f"(run 'axis doctor'). The spec was written to {spec_path}."
                )
            return str(spec_path)

        # drop any job left by an earlier failed run so it can't be muxed now
        mux_job_path(spec_path).unlink(missing_ok=True)
        log.info("launching Blender: %s", subprocess.list2cmdline(cmd))
        self.run_blender(cmd, self._frame_total(spec, still_frame))
        if spec["render"].get("container") and still_frame is None:
            muxed = self._mux_if_requested(spec_path, spec["render"].get("quality", "HIGH"))
            if muxed is None:
                log.warning("no video written; frames are in %s", spec["render"]["frames_dir"])
                return str(spec["render"]["frames_dir"])
        log.info("rendered -> %s", output)
        return output

    def inspect(self, asset: str | os.PathLike[str]) -> dict[str, Any]:
        """Load *asset* in Blender and return its object hierarchy.

        Returns:
            ``{"source": str, "objects": [{"name", "type", "parent", "depth"}...]}``.

        Raises:
            BlenderNotFoundError: No Blender executable was found.
            RenderError: Blender failed to load the asset.
        """
        if not self.blender:
            raise BlenderNotFoundError("Blender not found; set AXIS_BLENDER or run 'axis doctor'.")
        src = Path(asset).expanduser().resolve()
        out = self.workdir / "inspect.json"
        out.unlink(missing_ok=True)
        cmd = [
            self.blender, "--background", "--factory-startup", "--python-exit-code", "1",
            "--python", str(RUNNER_PATH), "--", "--inspect", str(src), "--out", str(out),
        ]
        self.run_blender(cmd, 1, label="inspect")
        if not out.exists():
            raise RenderError(f"inspection produced no output; see {self.last_log}")
        data: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
        return data


__all__ = [
    "RenderBridge",
    "RUNNER_PATH",
    "Progress",
    "find_blender",
    "find_ffmpeg",
    "blender_candidates",
    "common_blender_paths",
    "clear_blender_cache",
    "build_mux_command",
    "mux_job_path",
    "MUX_JOB_SUFFIX",
    "default_workdir",
]
