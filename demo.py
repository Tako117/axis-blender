

"""demo.py — a Branch-Education-style mechanical breakdown.

    1. Fade the engine in, slow turntable spin.
    2. Explode it into components (real hierarchy + bounding-box vectors).
    3. X-ray everything except the piston (highlighted) while the camera pans in.
    4. Push in for a hero shot, then disassemble along Z.

Authoring + dry-run (no Blender needed):
    python demo.py --dry-run

Render (Blender on PATH or AXIS_BLENDER set):
    python demo.py
    python demo.py --quality final

Single test frame:
    python demo.py --still 620

The model: assets/engine.glb. Axis does not ship it. Without it, the
procedural stand-in engine (same part names) is rendered instead. To use the
real model, download it once:

    python demo.py --download --dry-run

which fetches the "2 Cylinder Engine" sample from the archived Khronos
glTF-Sample-Models repository:
    https://github.com/KhronosGroup/glTF-Sample-Models/tree/main/2.0/2CylinderEngine
Credit: data conversion from the original JT to COLLADA by Okino Computer
Graphics (Okino PolyTrans), published by the Khronos Group as a glTF sample
model. That repository states no explicit licence for this model; check the
terms yourself before publishing renders of it.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

from axis3d import AutoFrame, BObject, CameraMove, FadeIn, FocusOn, Scene

ENGINE_PATH = Path(__file__).resolve().parent / "assets" / "engine.glb"
ENGINE_URL = ("https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Models/main/"
              "2.0/2CylinderEngine/glTF-Binary/2CylinderEngine.glb")
ENGINE_SHA256 = "bb5fbccc73a3f68c52f26687fbb25b4a1248ab5f8a115ec55e7ac6a4451c47ee"
ATTRIBUTION = ("2 Cylinder Engine: Khronos glTF-Sample-Models (archived); JT->COLLADA conversion by "
               "Okino Computer Graphics. No explicit licence is stated upstream; check before publishing.")


def download_engine(dest: Path = ENGINE_PATH) -> Path:
    """Fetch the Khronos 2CylinderEngine sample to *dest* and verify its checksum."""
    if dest.exists():
        print(f"{dest} already exists")
        return dest
    print(f"downloading {ENGINE_URL}\n  -> {dest}\n  {ATTRIBUTION}")
    with urllib.request.urlopen(ENGINE_URL, timeout=120) as resp:
        data = resp.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != ENGINE_SHA256:
        sys.exit(f"checksum mismatch ({digest}); not saving the download")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def build() -> Scene:
    scene = Scene(fps=60, resolution=(1920, 1080), engine="CYCLES", samples=128)
    scene.cinematic_lighting(target=(0, 0, 0))
    scene.set_studio()

    if not ENGINE_PATH.exists():
        print(f"{ENGINE_PATH} not found: rendering the procedural stand-in engine "
              "(run with --download to fetch the real model)")
    engine = BObject.load(ENGINE_PATH, name="Engine", fallback=True)
    scene.add(engine)
    piston = engine.part("piston")

    # 1. reveal + slow turntable
    scene.play(FadeIn(engine), run_time=1.0)
    scene.play(engine.rotate_to((0, 0, 360), easing="linear"), run_time=4.0)

    # 2. explode
    scene.play(engine.explode(factor=2.6, easing="expo_out"), AutoFrame(scene.camera, margin=1.1, easing="expo_out"), run_time=2.5)

    # 3. isolate the piston: x-ray + highlight, pan camera in (parallel)
    scene.play(
        engine.xray(focus=piston, opacity=0.1, highlight=True),
        CameraMove(scene.camera, focus=piston, distance=2.6, zoom=70),
        run_time=2.0,
    )

    # 4. hero push-in
    scene.play(FocusOn(scene.camera, piston, margin=1.35), run_time=1.5)

    # 5. cascade disassembly along Z
    scene.play(engine.disassemble(axis="Z", spacing=1.6, sequential=True), run_time=3.0)

    return scene


def main() -> None:
    parser = argparse.ArgumentParser(description="Engine breakdown demo")
    parser.add_argument("--dry-run", action="store_true", help="write the spec, don't launch Blender")
    parser.add_argument("--still", type=int, metavar="N", help="render only frame N")
    parser.add_argument("--range", metavar="A-B", help="render only frames A-B, e.g. 300-460")
    parser.add_argument("--quality", choices=("draft", "preview", "final"), default="preview")
    parser.add_argument("--download", action="store_true",
                        help="download the Khronos 2CylinderEngine sample to assets/engine.glb first")
    args = parser.parse_args()
    if args.download:
        download_engine()

    output = "renders/engine_breakdown.mp4"
    if args.still is not None:
        output = f"renders/still_{args.still:04d}.png"
    frame_range = None
    if args.range:
        try:
            a, b = (int(v) for v in args.range.split("-"))
        except ValueError:
            parser.error("--range must look like A-B, e.g. 300-460")
        frame_range = (a, b)
    build().render(output, still_frame=args.still, quality=args.quality, dry_run=args.dry_run,
                   frame_range=frame_range)


if __name__ == "__main__":
    main()
