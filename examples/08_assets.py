"""08_assets.py — asset loading: GLB, GLTF, OBJ, STL, FBX, .blend + procedural fallback.

Expected output: one still per format, renders/examples/08_assets_<fmt>.png
(320x180, EEVEE draft), each showing the test "Gizmo" (grey base, shaft,
orange cap, blue ring; STL has no materials, so it is plain grey) exploded
slightly so the parts are visibly separate, plus
renders/examples/08_assets_fallback.png (procedural parts for a missing file)
and renders/examples/08_assets_twice.png (the same GLB loaded twice: the
second copy is duplicated, not re-imported).

Test assets are generated with Blender by examples/make_test_assets.py the
first time this runs (nothing is downloaded).

Run:  python examples/08_assets.py [--fmt glb ...] [--dry-run] [--quality preview]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axis3d import BObject, Explode, Scene
from axis3d.rendering.bridge import find_blender

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
FORMATS = ("glb", "gltf", "obj", "stl", "fbx", "blend")


def ensure_assets() -> None:
    if all((ASSETS / f"gizmo.{ext}").exists() for ext in FORMATS):
        return
    blender = find_blender()
    if not blender:
        raise SystemExit("Blender is needed to generate the test assets (run 'axis doctor').")
    subprocess.run([blender, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python", str(HERE / "make_test_assets.py"), "--", str(ASSETS)], check=True)


def build(kind: str) -> Scene:
    scene = Scene(fps=10, resolution=(1280, 720))
    if kind == "fallback":
        gizmo = BObject.load(ASSETS / "does_not_exist.glb", name="Gizmo",
                             components=["Base", "Shaft", "Cap"], fallback=True)
        scene.add(gizmo)
    elif kind == "twice":
        a = BObject.load(ASSETS / "gizmo.glb", name="GizmoA", location=(-1.5, 0, 0))
        b = BObject.load(ASSETS / "gizmo.glb", name="GizmoB", location=(1.5, 0, 0))
        scene.add(a, b)
        gizmo = a
    else:
        gizmo = BObject.load(ASSETS / f"gizmo.{kind}", name="Gizmo")
        scene.add(gizmo)
    scene.play(Explode(gizmo, strength=1.3), run_time=0.3)
    return scene


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fmt", choices=(*FORMATS, "fallback", "twice"), action="append")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quality", default="draft", choices=("draft", "preview", "final"))
    args = ap.parse_args()
    if not args.dry_run:
        ensure_assets()
    for kind in args.fmt or (*FORMATS, "fallback", "twice"):
        if args.dry_run and kind not in ("fallback",) and not (ASSETS / "gizmo.glb").exists():
            continue
        out = build(kind).render(f"renders/examples/08_assets_{kind}.png", still_frame=4,
                                 quality=args.quality, dry_run=args.dry_run)
        print(out)


if __name__ == "__main__":
    main()
