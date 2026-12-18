"""Render the README animation (docs/axis_demo.gif).

Uses the procedural stand-in engine (Axis' own geometry, no third-party
model), renders a PNG sequence with EEVEE at the preview preset, then builds
a palette-optimised GIF with the ffmpeg that imageio-ffmpeg ships.

    python docs/make_readme_gif.py            # ~1-2 min on a CPU
    python docs/make_readme_gif.py --dry-run

Expected output: docs/axis_demo.gif (480x270, 15 fps, ~5 s, well under 5 MB).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    import axis3d  # noqa: F401
except ImportError:  # running from a source checkout
    sys.path.insert(0, str(ROOT))

from axis3d import AutoFrame, BObject, FocusOn, Scene
from axis3d.rendering.bridge import find_ffmpeg

FRAMES = ROOT / "renders" / "readme_gif"
GIF = ROOT / "docs" / "axis_demo.gif"
FPS = 15


def build() -> Scene:
    scene = Scene(fps=FPS, resolution=(960, 540))
    scene.cinematic_lighting()
    scene.set_studio()
    engine = BObject("Engine")  # no source: the procedural stand-in engine
    scene.add(engine)
    piston = engine.part("Piston_1")

    scene.play(engine.fade_in(), run_time=0.6)
    scene.play(engine.rotate_to((0, 0, 60), easing="ease_in_out"),
               engine.explode(factor=2.4, easing="expo_out"),
               AutoFrame(scene.camera, margin=1.1, easing="expo_out"), run_time=1.6)
    scene.play(engine.xray(focus=piston, opacity=0.12, highlight=True), run_time=1.0)
    scene.play(FocusOn(scene.camera, piston, margin=3.0), run_time=1.0)
    scene.wait(0.6)
    return scene


def to_gif(frames_dir: Path, gif: Path) -> None:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        sys.exit("ffmpeg not found (pip install imageio-ffmpeg)")
    pattern = str(frames_dir / "frame_%04d.png")
    palette = frames_dir / "palette.png"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", pattern,
                    "-vf", "palettegen=max_colors=128:stats_mode=diff", str(palette)], check=True)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", pattern,
                    "-i", str(palette), "-lavfi", "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                    "-loop", "0", str(gif)], check=True)
    print(f"{gif} ({gif.stat().st_size / 1e6:.2f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    out = build().render(str(FRAMES), fmt="PNG_SEQUENCE", quality="preview", engine="EEVEE", dry_run=args.dry_run)
    if not args.dry_run:
        to_gif(Path(out), GIF)


if __name__ == "__main__":
    main()
