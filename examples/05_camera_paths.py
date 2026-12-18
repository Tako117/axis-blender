"""05_camera_paths.py — Follow, FocusOn, AutoFrame, OrbitAround, SplinePath.

Expected output: renders/examples/05_camera_paths.mp4 (30 frames, 320x180,
EEVEE draft). Part A drifts upward while the camera follows it, FocusOn fills
the frame with part B, AutoFrame pulls back to the whole rig (studio floor
excluded), a 180° orbit, then a Catmull-Rom spline fly-by aimed at the rig.

Run:  python examples/05_camera_paths.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import AutoFrame, BObject, FocusOn, Follow, MoveBy, OrbitAround, Scene, SplinePath


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    scene.set_studio()
    rig = BObject("Rig", components=["A", "B", "C", "D", "E"])
    scene.add(rig)
    cam = scene.camera
    scene.play(MoveBy(rig["A"], (0, 0, 1.5)), Follow(cam, rig["A"], distance=9), run_time=0.5)
    scene.play(FocusOn(cam, rig["B"], margin=1.4), run_time=0.5)
    scene.play(AutoFrame(cam, margin=1.1), run_time=0.5)
    scene.play(OrbitAround(cam, rig, degrees=180, samples=12), run_time=0.7)
    scene.play(SplinePath(cam, points=[(8, -8, 5), (0, -10, 7), (-8, -4, 3)], focus=rig, samples=12),
               run_time=0.7)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/05_camera_paths.mp4", quality=args.quality, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
