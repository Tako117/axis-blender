# Concepts

## Two processes

Axis splits work between two Python interpreters:

```
your script (CPython)                      blender --background (Blender's Python)
──────────────────────                     ───────────────────────────────────────
Scene, BObject, FadeIn …                   axis3d/rendering/runner.py
scene.play(...)  → Clips on a Timeline     rebuilds the scene with bpy
scene.render()   → JSON spec ───────────▶  keys every clip, renders PNG frames
RenderBridge     ◀── exit code, log ─────  writes a mux job next to the spec
ffmpeg mux → .mp4 / .webm / .mkv
```

- **Authoring** never imports `bpy`. You can write, test and dry-run scenes
  on a machine without Blender (`scene.render(..., dry_run=True)` or
  `axis render script.py --dry-run`).
- **Execution** happens in `blender --background --factory-startup`, so your
  Blender preferences and add-ons don't change the result. The runner is a
  single standard-library-only file shipped inside the package. It does not
  import `axis3d`.

## Objects and parts

`BObject.load("engine.glb")` doesn't read the file in your process. It
records the path and settings, and Blender imports the model at render time.
Parts are addressed by name:

- `engine["Piston_1"]`: the exact object name. If the names are known (see
  below), a typo raises `ValidationError` with "did you mean".
- `engine.part("piston")`: a case-insensitive substring. The runner picks
  the best match (an exact name, then the shortest name containing the
  text).
- `engine.parts()` lists the mesh parts. For a real file this runs a quick
  Blender inspection (cached per file and modification time). Running
  `axis inspect engine.glb` shows the same tree.

When there's no file (`BObject("Rig", components=["A", "B"])`, or `fallback=True`
with a missing file), the runner builds a procedural stand-in: one coloured
primitive per component. With no components, it builds an inline-four
engine with the parts `Block, CylinderHead, Camshaft, Crankshaft, Flywheel,
Piston_1..4`.

Imported models are **normalized**: centred and scaled to a radius of about
2.2 units, so lighting and camera defaults fit any model. Pass
`normalize=False` to keep the file's size, or `scale=` for an explicit size.

## Animations, clips and the timeline

An `Animation` (`FadeIn(obj)`, `obj.explode()`, `CameraMove(cam, ...)`)
changes nothing when created. `scene.play(*animations, run_time=1.0,
lag_ratio=0.0)` compiles each one into a `Clip`, a plain record holding the
type, target, start and end frame, params and easing. Then it advances the
playhead.

- Animations in one `play` call run **together**. `lag_ratio` staggers their
  starts by a fraction of `run_time`.
- Successive `play` calls run **one after another**.
- `scene.wait(s)` moves the playhead. At the end of the timeline it extends
  the video.
- Groups compose: `Succession(a, AnimationGroup(b, c))`, `LaggedStart(*parts,
  lag_ratio=0.2)`.

Each clip becomes just two keyframes in Blender, with the easing set on the
F-curve (`ease_in_out` → SINE/EASE_IN_OUT, and so on). Nothing is sampled
per frame, except camera orbits and splines, which key `samples` points
along the path.

## Clips that measure geometry

Some clips can only be solved once the meshes exist, so the runner works
them out against live geometry, in timeline order:

- **Explode / Disassemble:** part offsets from the assembly's world-space
  centroid and bounding boxes. They're converted into each part's parent
  space, so scaled or rotated hierarchies move correctly.
- **AutoFrame / FocusOn:** a perspective-correct fit. The camera keeps its
  view direction and moves back (binary search) until every bounding-box
  corner projects within the frame divided by `margin`. Helper objects such
  as the studio floor are ignored.
- **XRay / Highlight / Wireframe:** each affected part gets a private copy
  of its material before anything is keyed. Your original materials, and
  other objects sharing them, are never modified.

Object clips are applied first and camera clips second. That way the camera
sees where the parts actually are at each moment.

## Rendering

`scene.render(output, quality="preview")` merges a quality preset into the
scene's `RenderSettings`, resolves every path against **your** working
directory, and runs Blender. Blender always writes images: video output is
rendered as PNG frames into `<output>_frames/` and then muxed by ffmpeg in
your process. If muxing fails, the frames are kept and the path is returned.

Each run writes `scene_spec_<pid>.json` and a timestamped Blender log into
the work directory (`AXIS_WORKDIR`, default `<temp>/axis`).

## Environment variables

| Variable | Meaning |
|---|---|
| `AXIS_BLENDER` | Path to the Blender executable (checked first) |
| `AXIS_FFMPEG` | ffmpeg to use for muxing (default: imageio-ffmpeg's, then `PATH`) |
| `AXIS_WORKDIR` | Where specs, mux jobs and Blender logs go |
| `AXIS_LOG` | Log level: `DEBUG`, `INFO` (default), `WARNING` |
| `AXIS_WARNINGS=error` | Turn Blender Python DeprecationWarnings into errors (for testing new Blender versions) |
| `AXIS_DRY_RUN=1` | Make every `scene.render()` a dry run (set by `axis render --dry-run`) |
