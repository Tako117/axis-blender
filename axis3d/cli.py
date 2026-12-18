"""The ``axis`` command line.

    axis render SCRIPT [--dry-run] [--quality draft|preview|final] [--output PATH]
                       [--still N] [--range A-B]
    axis doctor
    axis inspect ASSET [--json]
    axis version

``python -m axis3d ...`` is equivalent.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import platform
import re
import runpy
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .core.bobject import SUPPORTED_FORMATS
from .core.exceptions import AxisError
from .core.scene import Scene
from .rendering.bridge import (
    RUNNER_PATH,
    RenderBridge,
    blender_candidates,
    default_workdir,
    find_blender,
    find_ffmpeg,
)
from .rendering.settings import QUALITY_PRESETS

DIST_NAME = "axis-blender"
MIN_BLENDER = (4, 2)
_BUILDER_NAMES = ("build", "construct", "make_scene", "create_scene")


# ---------------------------------------------------------------------------
# render
# ---------------------------------------------------------------------------
def _parse_range(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", text or "")
    if not m:
        raise argparse.ArgumentTypeError("--range must look like A-B, e.g. 300-460")
    return int(m.group(1)), int(m.group(2))


def _no_required_args(fn: Callable[..., Any]) -> bool:
    import inspect

    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return all(
        p.default is not p.empty or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
        for p in sig.parameters.values()
    )


def find_scene(namespace: dict[str, Any]) -> Scene | None:
    """Find the Scene a script defines.

    Looks for a zero-argument ``build()`` / ``construct()`` / ``make_scene()``
    / ``create_scene()`` function returning a Scene, then for a module-level
    Scene (preferring one called ``scene``).
    """
    for name in _BUILDER_NAMES:
        fn = namespace.get(name)
        if callable(fn) and _no_required_args(fn):
            result = fn()
            if isinstance(result, Scene):
                return result
    named = namespace.get("scene")
    if isinstance(named, Scene):
        return named
    scenes = [v for v in namespace.values() if isinstance(v, Scene)]
    return scenes[0] if len(scenes) == 1 else None


def cmd_render(args: argparse.Namespace) -> int:
    """Render the Scene defined by a script (or run the script itself)."""
    script = Path(args.script).expanduser()
    if not script.is_file():
        print(f"error: script not found: {script}", file=sys.stderr)
        return 2
    script = script.resolve()
    sys.path.insert(0, str(script.parent))
    old_argv = sys.argv
    sys.argv = [str(script), *args.script_args]
    try:
        namespace = runpy.run_path(str(script), run_name="__axis_render__")
        scene = find_scene(namespace)
        if scene is None:
            # the script renders itself in its __main__ block
            print(f"axis: no build()/scene found in {script.name}; running it as a script", file=sys.stderr)
            if args.dry_run:
                os.environ["AXIS_DRY_RUN"] = "1"
            runpy.run_path(str(script), run_name="__main__")
            return 0
        output = args.output
        if output is None:
            stem = Path("renders") / script.stem
            output = str(stem.with_suffix(".png" if args.still is not None else ".mp4"))
        result = scene.render(
            output,
            still_frame=args.still,
            quality=args.quality,
            dry_run=args.dry_run,
            frame_range=args.range,
            engine=args.engine,
        )
        print(result)
        return 0
    finally:
        sys.argv = old_argv


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------
@dataclass
class Check:
    """Outcome of one ``axis doctor`` check."""

    name: str
    ok: bool
    detail: str
    fix: str = ""


def _platform() -> str:
    # a plain str, so type checkers do not prune the other platforms' branches
    return str(sys.platform)


def _env_fix(var: str, example: str) -> str:
    if _platform().startswith("win"):
        return (
            f'PowerShell:  $env:{var} = "{example}"\n'
            f'cmd.exe:     set {var}={example}\n'
            f'permanent:   setx {var} "{example}"   (then open a new terminal)'
        )
    return f'export {var}="{example}"   (add it to ~/.bashrc or ~/.zshrc to keep it)'


def _blender_example() -> str:
    if _platform().startswith("win"):
        return r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
    if _platform() == "darwin":
        return "/Applications/Blender.app/Contents/MacOS/Blender"
    return "/usr/bin/blender"


def blender_version(blender: str, timeout: float = 120) -> tuple[int, ...] | None:
    """Run ``blender --version`` and parse ``Blender X.Y.Z``."""
    try:
        res = subprocess.run([blender, "--version"], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?", res.stdout + res.stderr)
    if not m:
        return None
    return tuple(int(g) for g in m.groups() if g is not None)


def run_doctor(
    blender_finder: Callable[[], str | None] = find_blender,
    version_of: Callable[[str], tuple[int, ...] | None] = blender_version,
    ffmpeg_finder: Callable[[], str | None] = find_ffmpeg,
    workdir: Path | None = None,
) -> list[Check]:
    """Run every environment check and return the results (no printing)."""
    checks: list[Check] = []
    py = sys.version_info
    checks.append(Check("Python >= 3.10", py >= (3, 10), platform.python_version(),
                        "Install Python 3.10 or newer."))
    checks.append(Check("runner.py shipped", RUNNER_PATH.is_file(), str(RUNNER_PATH),
                        f"Reinstall the package: pip install --force-reinstall {DIST_NAME}"))

    blender = blender_finder()
    if blender:
        source = next((s for s, p in blender_candidates() if Path(p) == Path(blender)), "given")
        checks.append(Check("Blender found", True, f"{blender} (via {source})"))
        ver = version_of(blender)
        if ver is None:
            checks.append(Check("Blender version", False, "could not run 'blender --version'",
                                "Check that the path points at the Blender executable itself, "
                                "and that it starts from a terminal."))
        else:
            vtxt = ".".join(map(str, ver))
            ok = ver[:2] >= MIN_BLENDER
            checks.append(Check(f"Blender >= {MIN_BLENDER[0]}.{MIN_BLENDER[1]}", ok, vtxt,
                                "Install Blender 4.2 LTS or newer from https://www.blender.org/download/ "
                                "and point AXIS_BLENDER at it:\n" + _env_fix("AXIS_BLENDER", _blender_example())))
    else:
        env = os.environ.get("AXIS_BLENDER")
        detail = f"AXIS_BLENDER={env} does not exist" if env else "not on PATH or in the usual install folders"
        checks.append(Check("Blender found", False, detail,
                            "Install Blender 4.2+ (https://www.blender.org/download/) and set AXIS_BLENDER:\n"
                            + _env_fix("AXIS_BLENDER", _blender_example())))

    ffmpeg = ffmpeg_finder()
    if ffmpeg:
        via = "AXIS_FFMPEG" if os.environ.get("AXIS_FFMPEG") else (
            "imageio-ffmpeg" if "imageio_ffmpeg" in ffmpeg.replace("-", "_") else "PATH")
        checks.append(Check("ffmpeg (video muxing)", Path(ffmpeg).exists() or bool(ffmpeg), f"{ffmpeg} (via {via})"))
    else:
        checks.append(Check("ffmpeg (video muxing)", False, "imageio-ffmpeg missing and no ffmpeg on PATH",
                            "pip install imageio-ffmpeg   (or install ffmpeg and set AXIS_FFMPEG)\n"
                            + _env_fix("AXIS_FFMPEG", "C:\\ffmpeg\\bin\\ffmpeg.exe" if _platform().startswith("win")
                                       else "/usr/bin/ffmpeg")))

    wd = workdir or default_workdir()
    try:
        wd.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=wd, prefix="doctor_", suffix=".tmp", delete=True) as fh:
            fh.write(b"ok")
        checks.append(Check("work directory writable", True, str(wd)))
    except OSError as exc:
        checks.append(Check("work directory writable", False, f"{wd}: {exc}",
                            "Point AXIS_WORKDIR at a writable folder:\n"
                            + _env_fix("AXIS_WORKDIR", str(Path.home() / "axis_work"))))
    return checks


def cmd_doctor(args: argparse.Namespace) -> int:
    """Print PASS/FAIL per check, with a fix for each failure."""
    checks = run_doctor()
    width = max(len(c.name) for c in checks)
    print(f"axis doctor ({DIST_NAME} {__version__}, Python {platform.python_version()}, {platform.system()})")
    for c in checks:
        print(f"  {'PASS' if c.ok else 'FAIL'}  {c.name:<{width}}  {c.detail}")
        if not c.ok and c.fix:
            for line in c.fix.splitlines():
                print(f"        fix: {line}" if line == c.fix.splitlines()[0] else f"             {line}")
    failed = [c for c in checks if not c.ok]
    print("All checks passed." if not failed else f"{len(failed)} check(s) failed.")
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# inspect / version
# ---------------------------------------------------------------------------
def cmd_inspect(args: argparse.Namespace) -> int:
    """Print an asset's part hierarchy (needs Blender)."""
    asset = Path(args.asset).expanduser()
    if asset.suffix.lower() not in SUPPORTED_FORMATS:
        print(f"error: unsupported format {asset.suffix!r}; supported: {', '.join(SUPPORTED_FORMATS)}",
              file=sys.stderr)
        return 2
    if not asset.is_file():
        print(f"error: asset not found: {asset.resolve()}", file=sys.stderr)
        return 2
    data = RenderBridge().inspect(asset)
    rows = data.get("objects", [])
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    print(f"{data.get('source', asset)}  ({len(rows)} objects)")
    for r in rows:
        print(f"  {'  ' * r['depth']}{r['name']}  [{r['type']}]")
    meshes = [r["name"] for r in rows if r["type"] == "MESH"]
    print(f"\n{len(meshes)} mesh part(s). Address them with obj.part('<substring>') "
          "(case-insensitive) or obj['<exact name>'].")
    return 0


def cmd_version(args: argparse.Namespace) -> int:
    """Print version information."""
    print(f"{DIST_NAME} {__version__} (import axis3d)")
    print(f"Python {platform.python_version()} on {platform.platform()}")
    print(f"Blender: {find_blender() or 'not found (run axis doctor)'}")
    return 0


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    """The ``axis`` argument parser."""
    p = argparse.ArgumentParser(prog="axis", description="Axis: Manim-style 3D animation for Blender.")
    p.add_argument("-V", "--version", action="version", version=f"{DIST_NAME} {__version__}")
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    r = sub.add_parser("render", help="render the Scene a script builds")
    r.add_argument("script", help="Python file with a build() function or a module-level Scene")
    r.add_argument("--dry-run", action="store_true", help="write the spec and print the Blender command only")
    r.add_argument("--quality", choices=list(QUALITY_PRESETS), default="preview")
    r.add_argument("--output", "-o", help="output path (default: renders/<script>.mp4)")
    r.add_argument("--still", type=int, metavar="N", help="render only frame N as an image")
    r.add_argument("--range", type=_parse_range, metavar="A-B", help="render only frames A..B")
    r.add_argument("--engine", choices=("CYCLES", "EEVEE"), help="override the preset's engine")
    r.set_defaults(func=cmd_render, script_args=[])
    r.epilog = "Arguments after a bare -- are passed to the script, e.g. axis render demo.py -- --mode sun"

    d = sub.add_parser("doctor", help="check Blender, ffmpeg and the work directory")
    d.set_defaults(func=cmd_doctor)

    i = sub.add_parser("inspect", help="print an asset's part hierarchy (needs Blender)")
    i.add_argument("asset", help=f"model file ({', '.join(SUPPORTED_FORMATS)})")
    i.add_argument("--json", action="store_true", help="print the raw JSON")
    i.set_defaults(func=cmd_inspect)

    v = sub.add_parser("version", help="print version information")
    v.set_defaults(func=cmd_version)
    return p


def _safe_console() -> None:
    """Escape, rather than crash on, characters the console encoding lacks."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            with contextlib.suppress(ValueError, OSError):  # exotic streams
                reconfigure(errors="backslashreplace")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI; returns the process exit code."""
    _safe_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    script_args: list[str] = []
    if "--" in argv:  # everything after a bare -- belongs to the script
        cut = argv.index("--")
        argv, script_args = argv[:cut], argv[cut + 1:]
    args = build_parser().parse_args(argv)
    if hasattr(args, "script_args"):
        args.script_args = script_args
    try:
        code: int = args.func(args)
        return code
    except AxisError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


__all__ = ["main", "build_parser", "run_doctor", "find_scene", "blender_version", "Check"]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
