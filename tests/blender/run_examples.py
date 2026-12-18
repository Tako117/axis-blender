"""Render every example for real and check the files each one promises.

Needs Blender (AXIS_BLENDER or discovery) and takes a few minutes on CPU.

    python tests/blender/run_examples.py            # all examples
    python tests/blender/run_examples.py 04 09      # only examples whose name starts with these

Exit code 0 when every expected output exists (videos: with the right frame
count; images: non-empty PNGs). Old outputs are deleted first so stale files
cannot pass.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
OUT = ROOT / "renders" / "examples"

# example -> {relative output: expected video frames (int), "png" (image), or ("dir", n) (n PNG frames)}
EXPECTED: dict[str, dict[str, object]] = {
    "01_primitives": {"01_primitives.mp4": 25},
    "02_explode_disassemble": {"02_explode_disassemble.mp4": 30},
    "03_xray_highlight_wireframe": {"03_xray_highlight_wireframe.mp4": 28},
    "04_camera_moves": {"04_camera_moves.mp4": 26},
    "05_camera_paths": {"05_camera_paths.mp4": 30},
    "06_groups": {"06_groups.mp4": 29},
    "07_lighting": {f"07_lighting_{m}.png": "png"
                    for m in ("three_point", "cinematic", "sun", "hdri", "auto", "studio")},
    "08_assets": {f"08_assets_{k}.png": "png"
                  for k in ("glb", "gltf", "obj", "stl", "fbx", "blend", "fallback", "twice")},
    "09_render_options": {
        "09_cycles_still.png": "png", "09_eevee_still.png": "png", "09_transparent.png": "png",
        "09_sequence": ("dir", 11), "09_video.mp4": 11, "09_range.mp4": 6,
    },
}

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def video_frames(path: Path) -> int:
    """Count decoded frames with the bundled ffmpeg."""
    import imageio_ffmpeg

    frames, _secs = imageio_ffmpeg.count_frames_and_secs(str(path))
    return int(frames)


def check(rel: str, expect: object) -> str | None:
    """Return an error message, or None if *rel* matches *expect*."""
    path = OUT / rel
    if expect == "png":
        if not path.is_file():
            return f"missing {rel}"
        if path.read_bytes()[:8] != PNG_MAGIC:
            return f"{rel} is not a PNG"
        return None
    if isinstance(expect, tuple):
        frames = sorted(path.glob("frame_*.png")) if path.is_dir() else []
        return None if len(frames) == expect[1] else f"{rel}: {len(frames)} PNG frames, expected {expect[1]}"
    if not path.is_file() or path.stat().st_size == 0:
        return f"missing {rel}"
    n = video_frames(path)
    return None if n == expect else f"{rel}: {n} frames, expected {expect}"


def clean(outputs: dict[str, object]) -> None:
    for rel in outputs:
        p = OUT / rel
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        frames = OUT / f"{Path(rel).stem}_frames"
        if rel.endswith(".mp4") and frames.is_dir():
            shutil.rmtree(frames)


def main(argv: list[str]) -> int:
    wanted = [n for n in EXPECTED if not argv or any(n.startswith(a) for a in argv)]
    failures: list[str] = []
    for name in wanted:
        clean(EXPECTED[name])
        t0 = time.monotonic()
        res = subprocess.run([sys.executable, str(EXAMPLES / f"{name}.py")], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        took = time.monotonic() - t0
        if res.returncode != 0:
            tail = "\n".join((res.stdout + res.stderr).strip().splitlines()[-15:])
            failures.append(f"{name}: exit {res.returncode}\n{tail}")
            print(f"FAIL {name} ({took:.0f}s): exit {res.returncode}")
            continue
        errors = [e for rel, exp in EXPECTED[name].items() if (e := check(rel, exp))]
        status = "ok  " if not errors else "FAIL"
        print(f"{status} {name} ({took:.0f}s){'' if not errors else ': ' + '; '.join(errors)}")
        failures += [f"{name}: {e}" for e in errors]
    print(f"\n{len(wanted) - len({f.split(':')[0] for f in failures})}/{len(wanted)} examples OK")
    for f in failures:
        print("  -", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
