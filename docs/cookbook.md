# Cookbook

Short recipes. Every snippet is complete and runs as is. `tests/test_docs.py`
executes each one as a dry run. Models are loaded with `fallback=True`, so
the snippets also render (with the procedural stand-in engine) before you
have a model. Drop that argument once your file exists.

## Exploded view with the camera keeping up

```python
from axis3d import AutoFrame, BObject, Scene

scene = Scene(fps=30)
scene.cinematic_lighting()
scene.set_studio()
engine = BObject.load("assets/engine.glb", fallback=True)
scene.add(engine)

scene.play(engine.fade_in(), run_time=1)
scene.play(engine.explode(factor=2.5, easing="expo_out"),
           AutoFrame(scene.camera, margin=1.1, easing="expo_out"), run_time=2)
scene.wait(1)
scene.play(engine.explode(factor=1.0), AutoFrame(scene.camera), run_time=1.5)   # back together
scene.render("renders/explode.mp4")
```

`factor` is the distance multiplier from the centroid: `1.0` is assembled,
`2.0` doubles every part's distance from the centre.

## Isolate one part (X-ray and push-in)

```python
from axis3d import BObject, FocusOn, Scene

scene = Scene(fps=30)
scene.setup_lighting()
engine = BObject.load("assets/engine.glb", fallback=True)
scene.add(engine)
piston = engine.part("piston")

scene.play(engine.xray(focus=piston, opacity=0.1, highlight=True), run_time=1)
scene.play(FocusOn(scene.camera, piston, margin=1.6), run_time=1.5)
scene.wait(1)
scene.render("renders/piston.mp4")
```

## Parts one at a time

```python
from axis3d import BObject, LaggedStart, MoveBy, Scene

scene = Scene(fps=30)
rig = BObject("Rig", components=["Base", "Shaft", "Cap", "Ring"])
scene.add(rig)
scene.play(LaggedStart(*(MoveBy(rig[name], (0, 0, 1.2)) for name in rig.component_names()),
                       lag_ratio=0.25), run_time=2)
scene.play(rig.disassemble(axis="X", spacing=1.4, sequential=True, stagger=0.5), run_time=2)
scene.render("renders/parts.mp4")
```

## Turntable

```python
from axis3d import BObject, OrbitAround, Scene

scene = Scene(fps=30)
scene.setup_lighting()
scene.set_studio()
model = BObject.load("assets/engine.glb", fallback=True)
scene.add(model)
scene.play(OrbitAround(scene.camera, model, degrees=360, samples=72), run_time=6)
scene.render("renders/turntable.mp4")
```

Prefer spinning the object itself? Use
`scene.play(model.rotate_to((0, 0, 360), easing="linear"), run_time=6)`.

## Scripted camera path

```python
from axis3d import BObject, CameraMove, Scene, SplinePath, Zoom

scene = Scene(fps=30)
rig = BObject("Rig", components=["A", "B", "C"])
scene.add(rig)
scene.play(CameraMove(scene.camera, location=(7, -7, 5), look_at=(0, 0, 0)), run_time=1)
scene.play(SplinePath(scene.camera, [(7, -7, 5), (0, -9, 2), (-7, -6, 4), (-6, 5, 6)], focus=rig),
           run_time=4)
scene.play(Zoom(scene.camera, 85), run_time=1)
scene.render("renders/flythrough.mp4")
```

## Fixed camera (no auto-framing)

```python
from axis3d import BObject, Camera, Scene

scene = Scene(fps=30)
scene.set_camera(Camera(location=(0, -12, 3), look_at=(0, 0, 1), focal_length=35))
rig = BObject("Rig", components=["A", "B"])
scene.add(rig)
scene.play(rig.fade_in(), run_time=1)
scene.render("renders/fixed.mp4")
```

Giving a camera an explicit `location` turns initial auto-framing off. Pass
`auto_frame=True` to keep it.

## HDRI lighting and a transparent still

```python
from pathlib import Path

from axis3d import BObject, Scene

scene = Scene(fps=30)
sky = Path("assets/studio.hdr")
if sky.exists():
    scene.set_environment(hdri=sky, strength=0.8)
rig = BObject("Rig", components=["A", "B"])
scene.add(rig)
scene.play(rig.explode(factor=1.8), run_time=1)
scene.render("renders/cutout.png", still_frame=31, transparent=True, quality="final")
```

## Fast iteration

```python
from axis3d import BObject, Scene

scene = Scene(fps=60)
rig = BObject("Rig", components=["A", "B"])
scene.add(rig)
scene.play(rig.fade_in(), run_time=2)
scene.play(rig.explode(), run_time=3)

scene.render("renders/check.mp4", quality="draft", frame_range=(100, 200))  # EEVEE, 25 %, frames 100-200 only
scene.render("renders/frame150.png", still_frame=150)                        # one preview frame
```

The same from the command line: `axis render script.py --quality draft
--range 100-200` and `axis render script.py --still 150`.

## WebM, an image sequence, a fixed engine

```python
from axis3d import BObject, Scene

scene = Scene(fps=24, resolution=(1280, 720), engine="EEVEE")
rig = BObject("Rig", components=["A"])
scene.add(rig)
scene.play(rig.fade_in())
scene.render("renders/web.webm")                         # VP9, chosen from the suffix
scene.render("renders/frames", fmt="PNG_SEQUENCE")      # renders/frames/frame_0001.png ...
scene.render("renders/final.mp4", quality="final", engine="CYCLES", samples=256, device="GPU")
```
