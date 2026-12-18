"""09_render_options.py — Cycles and EEVEE, transparent background, PNG sequence,
MP4 via the ffmpeg mux, still frames and frame ranges.

Expected output in renders/examples/:
  09_cycles_still.png       Cycles still (preview: 12 samples, 50 %)
  09_eevee_still.png        EEVEE still
  09_transparent.png        RGBA still with a transparent background
  09_sequence/frame_0001..0011.png   11-frame PNG sequence (the whole 1 s timeline)
  09_video.mp4              11-frame H.264 video muxed by the bridge
  09_range.mp4              frames 5-10 only (frame_range=(5, 10), like --range 5-10)

Run:  python examples/09_render_options.py [--only NAME ...] [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import BObject, RotateTo, Scene

JOBS = ("cycles_still", "eevee_still", "transparent", "sequence", "video", "range")


def build() -> Scene:
    scene = Scene(fps=10, resolution=(640, 360))
    rig = BObject("Rig", components=["A", "B", "C", "D", "E"])
    scene.add(rig)
    scene.play(RotateTo(rig, (0, 0, 120), easing="linear"), run_time=1.0)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=JOBS, action="append")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    d = Path("renders/examples")
    jobs = {
        "cycles_still": dict(output=d / "09_cycles_still.png", still_frame=5, engine="CYCLES"),
        "eevee_still": dict(output=d / "09_eevee_still.png", still_frame=5, engine="EEVEE"),
        "transparent": dict(output=d / "09_transparent.png", still_frame=5, transparent=True),
        "sequence": dict(output=d / "09_sequence", fmt="PNG_SEQUENCE", engine="EEVEE"),
        "video": dict(output=d / "09_video.mp4", engine="EEVEE"),
        "range": dict(output=d / "09_range.mp4", engine="EEVEE", frame_range=(5, 10)),
    }
    for name in args.only or JOBS:
        kw = jobs[name]
        print(name, "->", build().render(str(kw.pop("output")), quality="preview", dry_run=args.dry_run, **kw))


if __name__ == "__main__":
    main()
