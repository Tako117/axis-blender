# Extending Axis

New animations need two halves: an authoring class that records *what*
should happen, and a runner function that keys it in Blender. They are
linked by a string, the **clip type**.

## 1. The authoring class

Subclass `axis3d.animation.base.Animation`, set `clip_type`, validate your
arguments in `__init__`, and return plain JSON-serializable data from
`params()`:

```python
from typing import Any

from axis3d import Animation
from axis3d.core.validation import positive


class Bounce(Animation):
    """Hop up and land again.

    Args:
        target: Object to bounce.
        height: Peak height in scene units.
        easing: Easing name.
    """

    clip_type = "bounce"

    def __init__(self, target, height: float = 1.0, easing: str = "ease_out") -> None:
        super().__init__(target, easing)          # validates target and easing
        self.height = positive(height, "height")  # raises ValidationError with a clear message

    def params(self) -> dict[str, Any]:
        return {"height": self.height}
```

`scene.play(Bounce(obj, 2.0), run_time=1)` now compiles to this clip:

```json
{"type": "bounce", "target": "obj", "start_frame": 1, "end_frame": 61,
 "params": {"height": 2.0}, "easing": "ease_out"}
```

To expand into several clips (for example one per part), override
`compile(start_frame, end_frame)` and return a list of
`axis3d.core.timeline.Clip`.

## 2. The runner applier

`axis3d/rendering/runner.py` runs inside Blender. It may import only the
standard library and `bpy`/`mathutils`, never `axis3d`. Add a function
taking `(clip, ctx)` and register it in `APPLIERS`:

```python
def apply_bounce(clip, ctx):
    """``bounce`` clip: up to ``height`` at mid-clip, back down at the end."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    start = ctx.get(obj.name, "location", list(obj.location))
    peak = [start[0], start[1], start[2] + clip["params"]["height"]]
    mid = (s + e) // 2
    key_transform(obj, "location", s, start, ez)
    key_transform(obj, "location", mid, peak, ez)
    key_transform(obj, "location", e, start, ez)
    ctx.set(obj.name, "location", start)


APPLIERS["bounce"] = apply_bounce   # or add it to the APPLIERS dict literal
```

Conventions the built-in appliers follow:

- **Start from `ctx`, not from the object.** `ctx.get(name, channel,
  default)` returns the value the previous clip ended on. Clips are keyed in
  timeline order, but Blender's current frame is not.
- **Key start and end.** The start key holds the previous value, so nothing
  drifts before your clip begins. Call `ctx.set(...)` with the final value.
- **Use the helpers:** `key_transform`, `key_alpha`, `key_emission`,
  `key_lens`, `principled(obj)` (makes a private material copy first),
  `mesh_descendants`, `world_center`, `bounding_sphere`, and `_obj(ctx, name)`
  (looks up the clip's target and logs a warning when it's missing;
  `obj.part(...)` names are already resolved by the time appliers run).
- **Probe Blender APIs** with `_try_set`, `_op`, `_fcurves` and
  `_ensure_node_tree`, rather than checking `bpy.app.version`. They keep one
  code path working on Blender 4.2 and 5.x.
- **Camera clips** must use a type starting with `camera_`. They run after
  all object clips, so they see final part positions.
- An exception inside an applier is caught. Axis logs it with the clip type,
  target and frames, and the render goes on.

This exact applier was checked in Blender 5.2: keyed over frames 1–61, the
object is at z = 0, 2, 0 on frames 1, 31 and 61.

## 3. Tests

- `tests/test_runner_registry.py` fails if a `clip_type` has no applier, or
  an applier has no authoring class. You get this check for free.
- Add a `params()` test like those in `tests/test_animations.py`.
- For geometry, add a check to `tests/blender/bl_checks.py` (runs inside
  Blender), or an example script with an expected-output header.

## New easings

Add the name to `EASINGS` in `axis3d/core/easing.py` **and** to the copy in
`runner.py`. The values are `(Keyframe.interpolation, Keyframe.easing)`
enum pairs. A unit test checks that the two tables match.

## New output formats

Add the format to `OUTPUT_FORMATS` in `axis3d/rendering/settings.py` as
`(Blender image format, video container or None)`. Video containers are
muxed by `build_mux_command` in `axis3d/rendering/bridge.py`.
