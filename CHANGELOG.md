# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.3.0] - unreleased (first PyPI release, beta)

### ⚠ Breaking changes
- **Import name is now `axis3d`** (distribution `axis-blender`). The name
  `axis` on PyPI belongs to an unrelated, widely installed package, so
  `import axis` would clash. Migrate with a one-line change:

  ```python
  import axis3d as axis          # or: from axis3d import Scene, BObject, ...
  ```

  The public API itself (`Scene`, `BObject`, `FadeIn`, `scene.play(...)`,
  `CameraMove`, …) is unchanged. The command-line tool is still called `axis`.
- **Stricter validation.** Bad arguments now raise `axis3d.ValidationError`
  (a subclass of both `AxisError` and `ValueError`) at authoring time instead
  of failing later inside Blender: non-numeric or wrong-length vectors,
  non-positive `run_time`/`margin`/`samples`, unknown easings (the message
  lists all valid names), unknown components or parts (with "did you mean"),
  unsupported asset formats, `scene.play(obj)` with an object instead of an
  animation, booleans where numbers are expected.
- **Missing assets raise `AssetError`** with the absolute path and supported
  formats. Pass `fallback=True` to `BObject.load` to keep the old behaviour of
  rendering a procedural stand-in.
- **A trailing `scene.wait()` now extends the video.** Previously a wait at the
  end of the timeline was silently dropped from `duration_frames`.
- **Quality presets control resolution.** `scene.render()` defaults to
  `quality="preview"` (12 samples, 50 % resolution, denoised). Use
  `quality="final"` for full-resolution output.
- `AutoFrame` default margin is 1.1 (was effectively 1.15 × an extra 1.15).

### Added
- `axis` command line: `axis render SCRIPT`, `axis doctor`, `axis inspect ASSET`,
  `axis version` (also `python -m axis3d`).
- `BObject.parts()` and `BObject.part("substring")` with case-insensitive
  matching, backed by a cached Blender inspection of the asset.
- Quality presets `draft` / `preview` / `final`; `frame_range=(a, b)`
  (`--range A-B` in the demo and CLI); `device="AUTO"|"GPU"|"CPU"`.
- Output formats MP4, WEBM, MKV (muxed with ffmpeg), PNG/JPEG/EXR stills and
  PNG sequences. Format is inferred from the output suffix.
- Progress lines `frame N / total, ETA mm:ss`; every Blender run writes a log
  file into the work directory and its path is printed.
- Cycles GPU detection (OptiX, CUDA, HIP, Metal, oneAPI) with CPU fallback.
- `BObject.load(..., normalize=None|True|False)`; repeated loads of the same
  file are duplicated instead of re-imported.
- `py.typed`: the package ships type information.
- `examples/` (nine self-contained scripts, each with its expected output),
  `docs/`, a pytest suite and in-Blender checks under `tests/blender/`.

### Fixed
- AutoFrame / FocusOn over-zoomed: frustum-projection fit, helper meshes
  (studio floor) excluded, aim at the projected centre.
- Output paths resolve against the caller's working directory, never Blender's.
- Video muxing happens on the authoring side only (Blender 5.x has no FFMPEG
  output); failures keep the frames and warn instead of crashing.
- Blender 5.x support: layered actions/channelbags, auto node trees, new
  importer operators, EEVEE property changes, `surface_render_method`; no
  deprecation warnings on 5.2.
- `MoveBy`/`Explode`/`Disassemble` under scaled or rotated parents move in
  world space.
- Materials are always made single-user before keying, so shared materials
  of other objects (and the original asset materials) are never animated.
- `Follow` no longer stays attached after its clip ends.
- XRay's wireframe overlay is animated in instead of visible from frame 1.
- Orbit/Pan around an Empty aim at its meshes' centre, not its origin.
- Procedural part colours are deterministic between runs.
- Failing clips are logged with their type, target and frame range and the
  render continues; a Blender crash raises `RenderError` quoting the last 30
  lines of output and the log path.
- Concurrent renders no longer overwrite each other's spec / mux-job files.

### Removed
- The bundled third-party engine model. `python demo.py --download` fetches
  it (see `assets/README.txt`); without it the demo renders a procedural
  stand-in.

## [0.2.0]
- Internal pre-release (not published).
