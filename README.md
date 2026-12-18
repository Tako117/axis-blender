# Axis

**Manim-style 3D animation for Blender.** Describe an explainer animation in a
few lines of plain Python: fade a model in, explode it into its parts, X-ray
everything except the piston, fly the camera in. Axis turns that into
keyframes, lighting, camera framing and a `blender --background` render.

![An engine fades in, explodes into its parts, goes X-ray with one piston highlighted, and the camera pushes in](https://raw.githubusercontent.com/Tako117/axis-blender/main/docs/axis_demo.gif)

```python
from axis3d import Scene, BObject, AutoFrame, FocusOn

scene = Scene(fps=30)
scene.cinematic_lighting()
scene.set_studio()

engine = BObject.load("engine.glb")              # .glb .gltf .obj .stl .fbx .blend
scene.add(engine)
piston = engine.part("piston")                   # case-insensitive name match

scene.play(engine.fade_in(), run_time=1)
scene.play(engine.explode(factor=2.5), AutoFrame(scene.camera), run_time=2)
scene.play(engine.xray(focus=piston, highlight=True), run_time=1)
scene.play(FocusOn(scene.camera, piston), run_time=1.5)

scene.render("renders/engine.mp4")               # quality="draft" | "preview" | "final"
```

> **Beta (0.3.0).** The API is stable and every feature has been rendered on
> Blender 5.2 on Windows (see [docs/status.md](docs/status.md)). Blender 4.2,
> macOS and Linux have not been verified end to end yet.

## Install

```bash
pip install axis-blender
axis doctor
```

The PyPI package is **`axis-blender`**. You import it as **`axis3d`**,
because `axis` on PyPI is a different, unrelated library. The command-line
tool is `axis`.

You also need **[Blender](https://www.blender.org/download/) 4.2 LTS or
newer**. Axis drives it from the outside, so nothing is installed into
Blender. Axis finds Blender in this order:

1. the `AXIS_BLENDER` environment variable;
2. `blender` on your `PATH`;
3. the usual install folders (Program Files, `/Applications`, `/usr/bin`,
   snap, flatpak, Steam).

If `axis doctor` can't find it, set the variable:

| Shell | Command |
|---|---|
| PowerShell | `$env:AXIS_BLENDER = "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"` |
| cmd.exe | `set AXIS_BLENDER=C:\Program Files\Blender Foundation\Blender 4.2\blender.exe` |
| macOS | `export AXIS_BLENDER=/Applications/Blender.app/Contents/MacOS/Blender` |
| Linux | `export AXIS_BLENDER=/usr/bin/blender` (or your snap/flatpak/tarball path) |

Video encoding uses the ffmpeg binary that the `imageio-ffmpeg` dependency
ships. No separate ffmpeg install is needed.

## Quickstart

```bash
axis render my_scene.py --dry-run     # check the script, print the Blender command; no Blender needed
axis render my_scene.py --quality draft --range 1-60    # fast look at the first 60 frames
axis render my_scene.py --quality final                 # the real thing
axis render my_scene.py --still 120 -o shot.png         # one frame as an image
axis inspect engine.glb                # list the parts you can address with engine.part("...")
```

`axis render` renders the `Scene` returned by a `build()` function in your
script, or a module-level `scene`. Scripts that call `scene.render()`
themselves work too, as do plain `python my_scene.py` runs.

## What you can animate

| | |
|---|---|
| **Objects** | `FadeIn` `FadeOut` `MoveTo` `MoveBy` `RotateTo` `ScaleTo`. Each also exists as a method (`obj.fade_in()`, `obj.move_to(...)`, …). |
| **Assemblies** | `Explode` (pushes parts out from the centroid), `Disassemble` (lays parts out along X/Y/Z, one after another or all at once), `XRay` (fades everything except the focus, with optional highlight and wireframe), `Highlight`, `Wireframe` |
| **Camera** | `CameraMove` `PanTo` `LookAt` `Dolly` `Zoom` `Follow` `FocusOn` `AutoFrame` `OrbitAround` `SplinePath` |
| **Timing** | `scene.play(a, b, run_time=…, lag_ratio=…)`, `scene.wait(s)`, `AnimationGroup`, `LaggedStart`, `Succession` (nest them freely). Easings: `linear` `ease_in` `ease_out` `ease_in_out` `smooth` `quad_out` `cubic_in_out` `expo_out` `back_out` `bounce_out` `elastic_out` |
| **Look** | `setup_lighting()` (three-point), `cinematic_lighting()`, `add_sun()`, `set_environment(hdri=…)`, `set_studio()` (floor and soft shadows). With no lights, the scene is lit automatically. |

The camera frames your model automatically on the first frame. `AutoFrame`
and `FocusOn` re-fit it during the animation, using a true perspective fit,
so exploded parts stay in shot.

## Formats

- **Models in:** `.glb` `.gltf` `.obj` (+ `.mtl`) `.stl` `.fbx` `.blend`.
  Hierarchy and materials are kept. Models are normalized to a common size
  unless you pass `normalize=False`, and loading the same file twice reuses
  the import. Use `BObject.load(path, fallback=True)` to render a stand-in
  when the file is missing.
- **Video out:** `.mp4` (H.264), `.webm` (VP9), `.mkv`. The format is chosen
  from the output file suffix.
- **Images out:** `.png` / `.jpg` / `.exr` stills, PNG/JPEG/EXR sequences
  (`fmt="PNG_SEQUENCE"`), and a transparent background
  (`transparent=True`).

## Quality presets

| `quality=` | Engine | Samples | Resolution | Denoise | Use it for |
|---|---|---|---|---|---|
| `draft` | EEVEE | 16 | 25 % | no | checking timing; seconds per frame |
| `preview` *(default)* | as the Scene (Cycles) | 12 | 50 % | yes | checking the look |
| `final` | as the Scene (Cycles) | 96 | 100 % | yes | the deliverable |

Explicit arguments win: `scene.render(..., quality="final", samples=256,
engine="EEVEE")`. Cycles uses a GPU when it finds one (OptiX, CUDA, HIP,
Metal, oneAPI) and the CPU otherwise. The log says which. Every render
prints `frame N / total, ETA` and the path of a full Blender log.

## OS notes

- **Windows:** tested on Windows 10 with Blender 5.2. Paths with spaces and
  non-ASCII characters work. Characters the console can't show are escaped
  in log output, not crashed on.
- **macOS:** Blender is looked up in `/Applications` and `~/Applications`.
  Not yet verified with real renders.
- **Linux:** `/usr/bin`, `/usr/local/bin`, snap, flatpak and `/opt/blender*`
  are searched. Not yet verified with real renders. Headless servers work
  because Blender runs with `--background`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `BlenderNotFoundError` | Run `axis doctor`, then set `AXIS_BLENDER` as shown above. |
| "no part matches 'X'" warning | Run `axis inspect model.glb` for the real part names. `part()` matches substrings, case-insensitively. |
| Render is slow | Use `--quality draft`, `--range A-B`, or `--still N`. The default preview preset is Cycles at 50 %. |
| Blender failed | The error quotes Blender's last 30 lines plus the log file path. Set `AXIS_LOG=DEBUG` for every runner message. |
| Video missing, PNG frames present | ffmpeg failed. The frames are kept and a warning names the folder. Set `AXIS_FFMPEG` to another ffmpeg if needed. |

More in [docs/troubleshooting.md](docs/troubleshooting.md).

## Limitations

- One camera per scene. No physics, rigging or character animation: Axis
  moves whole objects and parts.
- XRay `restore=True` keeps your original materials untouched, but there is
  no automatic "un-x-ray". Fade parts back with `FadeIn`.
- `Highlight` brightness is multiplied by the part's opacity, so a part
  dimmed by XRay barely glows.
- Rendering needs a local Blender. There is no cloud rendering.
- Verified on Blender 5.2 / Windows only so far; see
  [docs/status.md](docs/status.md) for the honest per-feature table.

## Documentation

- [Concepts](docs/concepts.md): how Axis works (two processes, clips, the
  spec).
- [API reference](docs/api.md): every public class and method.
- [Cookbook](docs/cookbook.md): recipes for common shots.
- [Extending](docs/extending.md): add your own animation.
- [Troubleshooting](docs/troubleshooting.md) and [Feature status](docs/status.md).
- [`examples/`](examples): nine runnable scripts, each with its expected
  output, plus `demo.py`.

## Contributing and licence

See [CONTRIBUTING.md](CONTRIBUTING.md). Axis is MIT-licensed
([LICENSE](LICENSE)). No third-party models are distributed. `demo.py
--download` fetches the Khronos *2 Cylinder Engine* sample on request (see
[assets/README.txt](assets/README.txt) for its attribution). The animation
above shows Axis's own procedural stand-in engine.
