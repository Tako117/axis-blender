"""02_explode_disassemble.py — Explode (strength) and Disassemble.

Expected output: renders/examples/02_explode_disassemble.mp4 (30 frames,
320x180, EEVEE draft). The procedural stand-in engine explodes with
strength 2.2, reassembles, then disassembles sequentially along Z,
simultaneously along X, and with a lagged cascade along Y while AutoFrame
pulls the camera back to keep every part in shot.

Run:  python examples/02_explode_disassemble.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import AutoFrame, BObject, Disassemble, Explode, Scene


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    engine = BObject("Engine")  # no source, no parts -> procedural inline-four stand-in
    scene.add(engine)
    scene.play(Explode(engine, strength=2.2), run_time=0.5)
    scene.play(Explode(engine, strength=1 / 2.2), run_time=0.5)  # back together
    scene.play(Disassemble(engine, axis="Z", spacing=0.8, sequential=True), run_time=0.6)
    scene.play(Disassemble(engine, axis="X", spacing=-0.8, sequential=False), run_time=0.6)
    scene.play(engine.disassemble(axis="Y", spacing=0.5, sequential=True, stagger=0.6),
               AutoFrame(scene.camera, margin=1.1), run_time=0.7)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/02_explode_disassemble.mp4", quality=args.quality,
                         dry_run=args.dry_run))


if __name__ == "__main__":
    main()
