"""03_xray_highlight_wireframe.py — XRay, Highlight, Wireframe.

Expected output: renders/examples/03_xray_highlight_wireframe.mp4 (28 frames,
320x180, EEVEE draft). The stand-in engine: the camshaft glows red (Highlight), the block
grows a cyan Wireframe overlay, then XRay fades everything except piston 1 to
15 % with a warm highlight on that piston and wireframes on the dimmed parts.
part("piston") picks the single best match (Piston_1). The original
materials are never keyed (restore=True keeps them intact).

Run:  python examples/03_xray_highlight_wireframe.py [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import BObject, Highlight, Scene, Wireframe, XRay


def build() -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    engine = BObject("Engine")
    scene.add(engine)
    pistons = engine.part("piston")
    scene.wait(0.3)
    scene.play(Highlight(engine, focus=engine.part("camshaft"), color=(1.0, 0.3, 0.2), strength=3.0), run_time=0.8)
    scene.play(Wireframe(engine, focus=engine.part("block"), thickness=0.03), run_time=0.8)
    scene.play(XRay(engine, focus=pistons, opacity=0.15, highlight=True, wireframe=True, restore=True),
               run_time=0.8)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    print(build().render("renders/examples/03_xray_highlight_wireframe.mp4", quality=args.quality,
                         dry_run=args.dry_run))


if __name__ == "__main__":
    main()
