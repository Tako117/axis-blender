# Feature status

What has actually been rendered and inspected, and on which Blender. Every
"verified" row was rendered by the listed example (or check script) on the
listed Blender, and its frames were looked at, not just "exited 0".

Test machine: Windows 10, Python 3.11, **Blender 5.2.0 LTS**, CPU only (no
CUDA/OptiX/HIP/oneAPI device present). Settings: EEVEE draft (25 %) or Cycles
preview (12 samples, 50 %, denoised).

Legend: ✅ verified on Blender 5.2 · ⚠️ partly verified (see note) · ❌ not verified

| Area | Feature | Status | Verified by | Notes |
|---|---|---|---|---|
| Primitives | FadeIn / FadeOut | ✅ 5.2 | `examples/01_primitives.py` | Fading an Empty root fans out to every mesh under it. |
| Primitives | MoveTo, MoveBy, RotateTo, ScaleTo | ✅ 5.2 | `examples/01_primitives.py`, `tests/blender/bl_checks.py` | MoveBy on a component under a scaled + rotated parent moves by the *world* offset (asserted). |
| Geometry | Explode (`factor` / `strength`) | ✅ 5.2 | `examples/02_explode_disassemble.py`, `bl_checks.py` | World displacement = (factor − 1) × offset from the centroid, also under scaled parents (asserted). |
| Geometry | Disassemble sequential / simultaneous, X / Y / Z | ✅ 5.2 | `examples/02_explode_disassemble.py`, `bl_checks.py` | `stagger` cascade verified on Y. |
| Materials | XRay: focus, opacity, highlight, wireframe | ✅ 5.2 | `examples/03_xray_highlight_wireframe.py` | The wireframe overlay grows during the clip and is invisible before it. |
| Materials | XRay `restore=True` | ⚠️ 5.2 | `bl_checks.py` | Original materials are never keyed (each part gets a private copy, asserted). There is no separate "un-x-ray" animation; fade parts back with `FadeIn`. `restore=False` behaves the same. |
| Materials | Highlight | ✅ 5.2 | `examples/03_xray_highlight_wireframe.py` | Emission is multiplied by alpha, so highlighting a part that XRay has dimmed barely shows. |
| Materials | Wireframe | ✅ 5.2 | `examples/03_xray_highlight_wireframe.py` | |
| Camera | CameraMove, PanTo, LookAt, Dolly, Zoom | ✅ 5.2 | `examples/04_camera_moves.py` | The start key holds position and rotation (asserted in `bl_checks.py`). |
| Camera | Follow | ✅ 5.2 | `examples/05_camera_paths.py` | Track-To is active only during its clip, then hands over to keyed rotation. |
| Camera | FocusOn, AutoFrame | ✅ 5.2 | `examples/05_camera_paths.py`, `examples/02_…`, `bl_checks.py` | Frustum fit; every corner lies within 1/margin (asserted); the studio floor is excluded. |
| Camera | OrbitAround, SplinePath | ✅ 5.2 | `examples/05_camera_paths.py` | Orbiting an assembly aims at the centre of its meshes. |
| Camera | Initial auto-framing (on by default, off with an explicit location) | ✅ 5.2 | every example; `demo.py` | |
| Timeline | AnimationGroup, LaggedStart, Succession, nested groups, `lag_ratio` | ✅ 5.2 | `examples/06_groups.py`, `tests/test_manager.py` | |
| Lighting | `setup_lighting`, `cinematic_lighting`, `add_sun` | ✅ 5.2 | `examples/07_lighting.py` | |
| Lighting | `set_environment(hdri=...)` | ⚠️ 5.2 | `examples/07_lighting.py` | Verified with a small generated Radiance `.hdr`; not tested with a real HDRI or an `.exr` environment. |
| Lighting | Auto-illumination, studio floor + soft shadows | ✅ 5.2 | `examples/07_lighting.py`, `examples/05_camera_paths.py` | |
| Assets | GLB, GLTF (separate), OBJ (+MTL), STL, FBX, .blend | ✅ 5.2 | `examples/08_assets.py` (assets made by `examples/make_test_assets.py`) | STL carries no materials. Hierarchy and materials survive for the others. |
| Assets | Procedural fallback (`fallback=True`, or no `source`) | ✅ 5.2 | `examples/08_assets.py`, `examples/01…06` | |
| Assets | Same file loaded twice is duplicated, not re-imported | ✅ 5.2 | `examples/08_assets.py` | The log shows "reused already imported". |
| Assets | Normalization to radius ~2.2 (default), `normalize=False`, explicit `scale`, `normalize=True` + `scale` | ✅ 5.2 | ad-hoc run on `gizmo.glb` (Blender log) | default → radius 2.2 centred; `normalize=False` → native 1.495; `scale=2` → native×2; `normalize=True, scale=2` → radius 4.4 centred. |
| Render | Cycles, EEVEE | ✅ 5.2 | `examples/09_render_options.py` | The engine was confirmed from the Blender log. |
| Render | Transparent background | ✅ 5.2 | `examples/09_render_options.py` | RGBA PNG with alpha 0–255. |
| Render | PNG sequence, JPEG sequence, EXR sequence | ✅ 5.2 | `examples/09_render_options.py`, ad-hoc run | |
| Render | MP4 / MKV (H.264), WEBM (VP9) via the bridge's ffmpeg mux | ✅ 5.2 | `examples/09_render_options.py`, ad-hoc run | Uses imageio-ffmpeg's binary. |
| Render | Still frames, `--range` / `frame_range` | ✅ 5.2 | `examples/09_render_options.py`, `demo.py --range 1-12` | A range muxes exactly its frames (`-start_number` / `-frames:v`). |
| Render | Quality presets draft / preview / final | ✅ 5.2 | examples (draft, preview); ad-hoc `final` still | draft = EEVEE 25 %; preview = Cycles 12 spp 50 % denoised; final = 96 spp 100 % denoised (log: `cycles: 96 samples, denoise=True`). |
| Render | Cycles GPU (OPTIX / CUDA / HIP / METAL / ONEAPI) | ⚠️ 5.2 | Blender log | Only the CPU fallback was exercised (no GPU on the test machine). The log line reports which device was used. |
| Progress | `frame N / total, ETA` from Blender's `Saved:` lines | ✅ 5.2 | every render | 5.x prefixes the line with a timestamp; both forms are parsed (unit-tested). |
| Errors | Applier failure logged and render continues; RenderError with the last 30 lines + log path | ✅ 5.2 | manual run, `tests/test_bridge.py` | |
| CLI | `axis inspect`, `axis doctor`, `axis render`, `axis version` | ✅ 5.2 | `tests/test_cli.py`, `tests/blender/test_blender.py`, manual runs | Installed from the built wheel and sdist into clean venvs and run from outside the source tree. |
| Paths | Spaces and non-ASCII characters in asset, working-directory and output paths | ✅ 5.2 (Windows) | manual render | A legacy console code page escapes characters it can't show instead of crashing. |
| Compatibility | Blender 4.2 LTS | ❌ | `tests/blender/bl_checks.py`, `tests/blender/run_examples.py` | Blender 4.2 was not installed on the test machine. Every version-dependent call is a try/except probe with a 4.x fallback, but none of it has been run on 4.2. |
| Compatibility | macOS, Linux | ❌ | CI (unit tests only) | Blender discovery paths for both are unit-tested; no render was run. |
| Compatibility | No DeprecationWarning on 5.2 | ✅ 5.2 | `bl_checks.py`, `AXIS_WARNINGS=error` demo still | |
