"""demo_features.py — exercises every animation/material/camera/lighting path.

Dry-run only smoke test (no Blender required):
    python demo_features.py
"""
from __future__ import annotations

from axis3d import (
    AnimationGroup,
    AutoFrame,
    BObject,
    CameraMove,
    Disassemble,
    Dolly,
    Explode,
    FadeIn,
    FadeOut,
    Follow,
    LaggedStart,
    LookAt,
    MoveBy,
    OrbitAround,
    PanTo,
    RotateTo,
    ScaleTo,
    Scene,
    SplinePath,
    Succession,
    Wireframe,
    Zoom,
)


def build() -> Scene:
    scene = Scene(fps=30, resolution=(1280, 720), engine="EEVEE", samples=64, transparent_film=True)
    scene.setup_lighting()
    scene.set_environment(strength=1.2, color=(0.05, 0.05, 0.07))

    part = BObject.load("assets/part.glb", name="Part",
                        components=["A", "B", "C", "D"], fallback=True)
    scene.add(part)

    scene.play(FadeIn(part))
    scene.play(part.move_to((0, 0, 1)), MoveBy(part["A"], (1, 0, 0)), run_time=1.0)
    scene.play(RotateTo(part, (0, 0, 180)), ScaleTo(part, 1.2))
    scene.play(Explode(part, strength=2.4))
    scene.play(LaggedStart(part["A"].highlight(), part["B"].highlight(), lag_ratio=0.3))
    scene.play(part.xray(focus="C", highlight=True, wireframe=True))
    scene.play(Wireframe(part, focus="D"))
    scene.play(Succession(FadeOut(part["A"]), FadeIn(part["A"])))
    scene.play(AnimationGroup(Disassemble(part, axis="X"), part.rotate_to((0, 90, 0))))

    cam = scene.camera
    scene.play(CameraMove(cam, location=(6, -6, 4), look_at=part["C"], zoom=60))
    scene.play(PanTo(cam, focus=part, distance=8))
    scene.play(LookAt(cam, (0, 0, 0)))
    scene.play(Dolly(cam, focus=part, distance=2))
    scene.play(Zoom(cam, 85))
    scene.play(OrbitAround(cam, part, degrees=360, samples=36), run_time=4.0)
    scene.play(SplinePath(cam, points=[(8, -8, 5), (0, -10, 6), (-8, -4, 3)], focus=part, samples=48), run_time=3.0)
    scene.play(Follow(cam, part["B"], distance=7))
    scene.play(AutoFrame(cam, margin=1.3))
    return scene


if __name__ == "__main__":
    scene = build()
    spec_path = scene.render("renders/features.mp4", dry_run=True)
    print("clips:", len(scene.timeline.clips), "frames:", scene.timeline.duration_frames)
