# Troubleshooting

Start with **`axis doctor`**. It checks Python, the runner file, Blender
(found, and version ≥ 4.2), ffmpeg and the work directory, and prints a fix
for each failure.

## Blender is not found

`BlenderNotFoundError: Blender not found. Set AXIS_BLENDER …`

Axis looks for Blender in this order: `AXIS_BLENDER`, then `blender` on
`PATH`, then common install folders (newest version first). Point it at the
executable itself:

| Shell | Command |
|---|---|
| PowerShell (this session) | `$env:AXIS_BLENDER = "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"` |
| cmd.exe (this session) | `set AXIS_BLENDER=C:\Program Files\Blender Foundation\Blender 4.2\blender.exe` |
| Windows (permanent) | `setx AXIS_BLENDER "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"`, then open a new terminal |
| macOS | `export AXIS_BLENDER=/Applications/Blender.app/Contents/MacOS/Blender` |
| Linux (tarball) | `export AXIS_BLENDER=$HOME/blender-4.2-linux-x64/blender` |
| Linux (snap / flatpak) | `/snap/bin/blender` / `/var/lib/flatpak/exports/bin/org.blender.Blender` (found automatically) |

On macOS, point to `…/Blender.app/Contents/MacOS/Blender`, not the `.app`
folder. A warning appears if `AXIS_BLENDER` names a missing file. Axis then
keeps searching.

## The render failed

`RenderError: Blender render failed (exit code 1). Last 30 lines: … Full log: …`

- Read the quoted lines. A Python traceback from `runner.py` means a bug,
  so please report it together with the log file.
- `Error: File format is not supported` / an importer error: the model file
  is damaged or uses an extension Blender lacks. Re-export it as `.glb`.
- Out of memory on large scenes: use `quality="draft"`, or lower
  `resolution` or `samples`.

Run with `AXIS_LOG=DEBUG` to see every `[axis][…]` message from inside
Blender as it happens.

## A clip did nothing

The log shows `clip 'xray' on 'Engine' (frames 120-180) failed: …` or
`no part matches 'pistn'; did you mean 'Piston_1'?`.

- One failing clip doesn't stop the render. Its error is in the log with
  the clip type, target and frames.
- **Part names:** run `axis inspect model.glb` to see the real tree.
  `obj.part("text")` matches case-insensitive substrings. `obj["Name"]`
  needs the exact name, and once Axis knows the names, a typo raises
  `ValidationError` with suggestions.

## The camera framing looks wrong

- Initial auto-framing is on unless you give the camera a `location`.
  `Camera(location=..., auto_frame=True)` forces it on.
- `AutoFrame(scene.camera)` with no targets frames every object, but never
  helpers such as the studio floor. Pass targets to frame a subset. Raise
  `margin` (default 1.1) for more breathing room.
- `FocusOn` keeps the current viewing direction and only changes distance.
  Combine it with `CameraMove(..., location=...)` to change the angle.

## The video is missing but frames exist

`muxing failed, frames kept in …_frames`

The frames rendered but ffmpeg failed. Axis uses `AXIS_FFMPEG`, then
imageio-ffmpeg's bundled binary, then `ffmpeg` on `PATH`. Reinstall with
`pip install --force-reinstall imageio-ffmpeg`, or point `AXIS_FFMPEG` at a
working ffmpeg. You can mux the kept frames yourself:

```bash
ffmpeg -framerate 30 -i renders/out_frames/frame_%04d.png -c:v libx264 -pix_fmt yuv420p renders/out.mp4
```

## Rendering is slow

- `quality="draft"`: EEVEE at 25 %, usually well under a second per frame.
- `frame_range=(a, b)` (`--range a-b`) or `still_frame=n` (`--still n`):
  render only what you're checking.
- Cycles uses the GPU when one is available. The log line `cycles: … device=…`
  shows what was used. `device="CPU"` forces the CPU.

## Text looks garbled in the console (Windows)

Paths with characters your console code page can't show are printed with
`\xNN` escapes instead of crashing. The files themselves are named
correctly. `chcp 65001` switches the console to UTF-8.

## Two renders at once

Safe. Each process writes its own `scene_spec_<pid>.json` and mux job into
the work directory. Give each render a different output path.

## Still stuck?

Open an issue with the output of `axis doctor`, your script (or a minimal
version), and the Blender log file whose path is printed at the start of
the render.
