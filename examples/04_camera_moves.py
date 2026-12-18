"""04_camera_moves.py — CameraMove, PanTo, LookAt, Dolly, Zoom.

Expected output: renders/examples/04_camera_moves.mp4 (26 frames, 320x180,
EEVEE draft). The camera swings to a high three-quarter view aimed at part C,
pans to frame the whole rig, re-aims at the origin, dollies 2 units closer
and zooms from 50 mm to 85 mm.

Run:  python examples/04_camera_moves.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import BObject, CameraMove, Dolly, LookAt, PanTo, Scene, Zoom


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    rig = BObject("Rig", components=["A", "B", "C", "D", "E"])
    scene.add(rig)
    cam = scene.camera
    scene.play(CameraMove(cam, location=(6, -6, 6), look_at=rig["C"]), run_time=0.5)
    scene.play(PanTo(cam, focus=rig, distance=10), run_time=0.5)
    scene.play(LookAt(cam, (0, 0, 0)), run_time=0.5)
    scene.play(Dolly(cam, focus=rig, distance=2), run_time=0.5)
    scene.play(Zoom(cam, 85), run_time=0.5)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/04_camera_moves.mp4", quality=args.quality, dry_run=args.dry_run))


if __name__ == "__main__":
    main()
