"""06_groups.py — AnimationGroup, LaggedStart, Succession, nesting, lag_ratio.

Expected output: renders/examples/06_groups.mp4 (29 frames, 320x180, EEVEE
draft). Five procedural parts: all lift together (AnimationGroup), cascade
back down (LaggedStart, lag_ratio=0.3), then a Succession whose second member
is a nested AnimationGroup; finally scene.play(lag_ratio=0.5) staggers two
rotations.

Run:  python examples/06_groups.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import AnimationGroup, BObject, LaggedStart, MoveBy, RotateTo, Scene, Succession


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    rig = BObject("Rig", components=["A", "B", "C", "D", "E"])
    scene.add(rig)
    parts = [rig[n] for n in "ABCDE"]
    scene.play(AnimationGroup(*(MoveBy(p, (0, 0, 0.8)) for p in parts)), run_time=0.6)
    scene.play(LaggedStart(*(MoveBy(p, (0, 0, -0.8)) for p in parts), lag_ratio=0.3), run_time=0.8)
    scene.play(Succession(MoveBy(rig["A"], (0.6, 0, 0)),
                          AnimationGroup(MoveBy(rig["B"], (0, 0.6, 0)), MoveBy(rig["C"], (0, -0.6, 0)))),
               run_time=0.8)
    scene.play(RotateTo(rig["D"], (0, 0, 90)), RotateTo(rig["E"], (90, 0, 0)), run_time=0.4, lag_ratio=0.5)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/06_groups.mp4", quality=args.quality, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
