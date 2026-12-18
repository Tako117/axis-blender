"""01_primitives.py — FadeIn, FadeOut, MoveTo, MoveBy, RotateTo, ScaleTo.

Expected output: renders/examples/01_primitives.mp4 (25 frames, 320x180, EEVEE
draft) plus its PNG frames in renders/examples/01_primitives_frames/. A
procedural five-part rig fades in, rises, part A lifts 0.6, the rig turns 90°,
part B grows and part C fades out.

Run:  python examples/01_primitives.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import BObject, FadeIn, FadeOut, MoveBy, MoveTo, RotateTo, ScaleTo, Scene


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    rig = BObject("Rig", components=["A", "B", "C", "D", "E"])  # procedural parts
    scene.add(rig)
    scene.play(FadeIn(rig), run_time=0.4)
    scene.play(MoveTo(rig, (0, 0, 0.5)), run_time=0.4)
    scene.play(MoveBy(rig["A"], (0, 0, 0.6)), run_time=0.4)
    scene.play(RotateTo(rig, (0, 0, 90)), run_time=0.4)
    scene.play(ScaleTo(rig["B"], 1.6), run_time=0.4)
    scene.play(FadeOut(rig["C"]), run_time=0.4)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/01_primitives.mp4", quality=args.quality, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
