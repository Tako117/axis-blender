# API reference

Generated from the docstrings of `axis3d` 0.3.0 by `tools/gen_api_docs.py`; do not edit by hand.

Everything below is importable from the top-level package: `from axis3d import Scene, FadeIn, ...`.

Contents: [Scene](#scene) · [Objects](#objects) · [Primitive animations](#primitive-animations) · [Geometric and material animations](#geometric-and-material-animations) · [Camera animations](#camera-animations) · [Groups](#groups) · [Base class](#base-class) · [Render settings](#render-settings) · [Exceptions](#exceptions)

## Constants

- `axis3d.__version__` = `'0.3.0'`
- `SUPPORTED_FORMATS` = `('.glb', '.gltf', '.obj', '.stl', '.fbx', '.blend')`
- `EASINGS`: `linear`, `ease_in`, `ease_out`, `ease_in_out`, `smooth`, `quad_out`, `cubic_in_out`, `expo_out`, `back_out`, `bounce_out`, `elastic_out`
- `QUALITY_PRESETS`:
  - `draft`: engine='EEVEE', samples=16, resolution_percentage=25, denoise=False
  - `preview`: samples=12, resolution_percentage=50, denoise=True
  - `final`: samples=96, resolution_percentage=100, denoise=True

## Scene

### `Scene`

```python
Scene(fps: int = 60, resolution: tuple[int, int] = (1920, 1080), engine: str = "CYCLES", samples: int = 128, background: Sequence[float] = (0.02, 0.02, 0.03), transparent_film: bool = False) -> None
```

Authoring root for an Axis animation.

Holds the objects, lights, camera and world, owns the timeline, and
renders through Blender.

Args:
    fps: Frames per second.
    resolution: Output size ``(width, height)`` at 100 %.
    engine: ``"CYCLES"`` or ``"EEVEE"``.
    samples: Default sample count (quality presets override it).
    background: World colour (RGB 0..1).
    transparent_film: Render with a transparent background.

Example:
    >>> scene = Scene(fps=30)
    >>> rig = BObject("Rig", components=["A", "B"])
    >>> _ = scene.add(rig).play(rig.fade_in(), run_time=1.0)
    >>> scene.timeline.duration_frames
    31

#### `add(*objs: BObject) -> Scene`

Add objects to the scene.

Raises:
    ValidationError: An argument is not a BObject, or its name is
        already used in this scene.

#### `add_light(light: Light) -> Scene`

Add a light (turns automatic illumination off).

Raises:
    ValidationError: If *light* is not a :class:`Light`.

#### `add_sun(direction: Sequence[float] = (4, 4, 12), energy: float = 3.0, target: Sequence[float] = (0, 0, 0)) -> Scene`

Add a sun placed at *direction*, shining toward *target*.

Args:
    direction: Where the sun sits relative to the target.
    energy: Strength in W/m².
    target: Point the sun aims at.

#### `bridge  (property)`

The :class:`RenderBridge` used by :meth:`render` (created on first use).

#### `cinematic_lighting(target: Sequence[float] = (0.0, 0.0, 0.0)) -> Scene`

Warm key, cool fill, bright rim and a soft sun: a moodier preset.

#### `play(*animations: Animation, run_time: float = 1.0, lag_ratio: float = 0.0) -> Scene`

Play animations together, starting at the playhead.

Args:
    *animations: Animations (or groups) to play.
    run_time: Seconds each animation lasts.
    lag_ratio: Stagger between them (0 = together).

Raises:
    ValidationError: An argument is not an Animation, or bad timing.

Example:
    >>> scene.play(FadeIn(engine), run_time=1.5)  # doctest: +SKIP

#### `render(output: str | None = None, engine: str | None = None, samples: int | None = None, denoise: bool | None = None, transparent: bool | None = None, fmt: str | None = None, still_frame: int | None = None, dry_run: bool = False, quality: str = "preview", frame_range: tuple[int, int] | None = None, device: str | None = None) -> str`

Render the timeline with Blender.

Args:
    output: Output path (video file, image, or frames folder). Relative
        paths resolve against the current working directory.
    engine: ``"CYCLES"`` or ``"EEVEE"``; overrides the preset.
    samples: Sample count; overrides the preset.
    denoise: Denoising on/off; overrides the preset.
    transparent: Transparent background.
    fmt: Output format, one of ``MP4 WEBM MKV PNG PNG_SEQUENCE JPEG EXR``.
        Inferred from the ``output`` extension when omitted.
    still_frame: Render only this frame, as an image.
    dry_run: Write the spec and print the Blender command; don't launch.
    quality: ``"draft"`` (EEVEE, 25 %), ``"preview"`` (12 samples,
        50 %) or ``"final"`` (96 samples, 100 %, denoised).
    frame_range: ``(start, end)`` inclusive frames to render.
    device: Cycles device, ``"AUTO"``, ``"GPU"`` or ``"CPU"``.

Returns:
    The rendered output path (the spec path for a dry run).

Raises:
    ValidationError: Invalid arguments.
    BlenderNotFoundError: Blender could not be found (and not a dry run).
    RenderError: Blender failed; the message quotes its last output lines.

Example:
    >>> scene.render("renders/out.mp4", quality="preview", dry_run=True)  # doctest: +SKIP

#### `set_camera(camera: Camera) -> Scene`

Replace the scene camera.

Raises:
    ValidationError: If *camera* is not a :class:`Camera`.

#### `set_environment(hdri: str | os.PathLike[str] | None = None, strength: float = 1.0, color: Sequence[float] | None = None) -> Scene`

Configure the world: an HDRI image and/or a background colour.

Args:
    hdri: Equirectangular image (.hdr, .exr, .png, .jpg). Relative
        paths resolve against the current directory.
    strength: World light strength (> 0).
    color: Background colour (RGB 0..1) used without an HDRI.

Raises:
    AssetError: The HDRI file does not exist.

#### `set_studio(floor: bool = True, floor_color: Sequence[float] = (0.05, 0.05, 0.06), roughness: float = 0.35) -> Scene`

Studio look: a slightly glossy ground plane and soft shadows.

The floor follows the lowest part (it sinks with exploded parts) and
is ignored by camera framing.

#### `setup_lighting(target: Sequence[float] = (0.0, 0.0, 0.0)) -> Scene`

Conventional three-point studio rig (key, fill, rim) aimed at *target*.

#### `to_dict() -> dict[str, Any]`

The scene spec the runner consumes (plain JSON-serializable data).

#### `wait(seconds: float = 1.0) -> Scene`

Hold for *seconds* (also extends the video if it is at the end).

## Objects

### `BObject`

```python
BObject(name: str, source: str | None = None, components: Iterable[str] | None = None, location: Sequence[float] = (0.0, 0.0, 0.0), rotation: Sequence[float] = (0.0, 0.0, 0.0), scale: Sequence[float] = (1.0, 1.0, 1.0), parent: BObject | None = None) -> None
```

A model, or a single component of one, addressable by name.

Args:
    name: Object name in the scene.
    source: Asset file (prefer :meth:`load`). ``None`` builds a procedural
        stand-in: one primitive per declared component, or a small engine
        when there are no components.
    components: Part names to address explicitly.
    location: World location ``(x, y, z)``.
    rotation: Euler rotation in degrees.
    scale: Scale ``(sx, sy, sz)``.
    parent: Owning assembly (set for component handles).

Example:
    >>> rig = BObject("Rig", components=["A", "B"])
    >>> rig["A"].name
    'A'

#### `component(name: str) -> BObject`

Same as ``obj[name]``.

#### `component_names() -> list[str]`

Names of the explicitly declared components.

#### `disassemble(axis: str = "Z", spacing: float = 1.5, sequential: bool = True, **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.transforms.Disassemble`.

#### `explode(factor: float = 2.0, origin: str = "centroid", **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.transforms.Explode`.

#### `fade_in(**kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.FadeIn`.

#### `fade_out(**kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.FadeOut`.

#### `highlight(focus: Focus = None, **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.transforms.Highlight`.

#### `is_component  (property)`

True for a part handle inside an assembly.

#### `known_names() -> list[str] | None`

Every addressable object name, if known without running Blender.

Known for procedural stand-ins, and for assets after :meth:`parts`
has inspected them; otherwise ``None``.

#### `load(path: str | os.PathLike[str], name: str | None = None, components: Iterable[str] | None = None, location: Sequence[float] = (0.0, 0.0, 0.0), rotation: Sequence[float] = (0.0, 0.0, 0.0), scale: Sequence[float] = (1.0, 1.0, 1.0), normalize: bool | None = None, fallback: bool = False) -> BObject`

Create a :class:`BObject` bound to an asset file.

Supported formats: GLB, GLTF, OBJ, STL, FBX, and Blender's own .blend.
The asset's hierarchy, pivots, parenting and materials are rebuilt by
the runner at render time. If ``components`` is omitted, geometric
animations discover the asset's mesh parts automatically.

Args:
    path: Asset file. Relative paths resolve against the current directory.
    name: Object name in the scene (default: the file stem).
    components: Part names to address explicitly (optional).
    location: World location of the asset.
    rotation: Euler rotation in degrees.
    scale: Scale. A non-default scale turns normalization off unless
        ``normalize=True``, in which case it multiplies the normalized size.
    normalize: Rescale the asset so its bounding sphere has radius ~2.2
        and is centred on ``location``. ``None`` (default) means on,
        unless an explicit ``scale`` is given; ``False`` keeps the
        asset's own size.
    fallback: If the file is missing, build a procedural stand-in
        instead of raising.

Returns:
    The new object handle.

Raises:
    ValidationError: Unsupported file extension or bad arguments.
    AssetError: The file does not exist (and ``fallback`` is False).

Example:
    >>> engine = BObject.load("assets/engine.glb", fallback=True)
    >>> engine.name
    'engine'

#### `move_by(offset: Sequence[float], **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.MoveBy`.

#### `move_to(location: Sequence[float], **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.MoveTo`.

#### `part(name_substring: str) -> BObject`

Handle to the part whose name contains *name_substring* (any case).

The match is made by the runner against the loaded asset's objects:
exact names win, then meshes, then natural sort order (so
``part("piston")`` is ``Piston_1``). Use :meth:`parts` to list names.

Args:
    name_substring: Case-insensitive substring of the part name.

Returns:
    A handle usable anywhere a part is expected.

Raises:
    ValidationError: Empty substring, or the parts are known and none
        contains it (the message suggests the closest names).

#### `parts(refresh: bool = False, bridge: RenderBridge | None = None) -> list[str]`

Names of the mesh parts that explode / disassemble / x-ray act on.

For a loaded asset this runs a lightweight inspection pass in Blender
(import only, no render) the first time and caches the result per
file. For procedural stand-ins no Blender is needed.

Args:
    refresh: Re-inspect even if a cached result exists.
    bridge: Bridge to use (default: a new :class:`RenderBridge`).

Returns:
    Part names in hierarchy order. For a component handle: the
    meshes under that component.

Raises:
    BlenderNotFoundError: The asset needs inspecting and Blender is missing.
    RenderError: Blender could not load the asset.

Example:
    >>> BObject("Rig", components=["A", "B"]).parts()
    ['A', 'B']

#### `root  (property)`

The top-level assembly this handle belongs to.

#### `rotate_to(euler_degrees: Sequence[float], **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.RotateTo`.

#### `scale_to(factor: float | Sequence[float], **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.primitives.ScaleTo`.

#### `to_dict() -> dict[str, Any]`

Serialize for the scene spec.

#### `wireframe(focus: Focus = None, **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.transforms.Wireframe`.

#### `xray(focus: Focus = None, opacity: float = 0.15, **kw: Any) -> Animation`

Shortcut for :class:`~axis3d.animation.transforms.XRay`.

### `Camera`

```python
Camera(name: str = "AxisCamera", location: Sequence[float] | None = None, focal_length: float = 50.0, look_at: Sequence[float] | None = (0.0, 0.0, 0.0), auto_frame: bool | None = None) -> None
```

The scene camera.

Initial auto-framing is on by default: the runner fits every subject into
the first frame. Giving a ``location`` (here or by assigning
``camera.location`` later) turns it off, unless ``auto_frame`` is given
explicitly.

Args:
    name: Camera name.
    location: Camera location; ``None`` = default and auto-framed.
    focal_length: Lens in millimetres.
    look_at: Point the camera aims at initially.
    auto_frame: Force initial auto-framing on or off.

#### `auto_frame  (property)`

Whether the runner fits the subjects into the first frame.

#### `location  (property)`

Camera location; assigning it turns initial auto-framing off.

#### `to_dict() -> dict[str, Any]`

Serialize, adding ``focal_length``, ``look_at`` and ``auto_frame``.

### `Light`

```python
Light(name: str, light_type: str = "AREA", location: Sequence[float] = (0.0, 0.0, 5.0), energy: float = 1000.0, size: float = 5.0, color: Sequence[float] = (1.0, 1.0, 1.0), look_at: Sequence[float] | None = (0.0, 0.0, 0.0)) -> None
```

A light (AREA / SUN / POINT / SPOT).

Args:
    name: Light name.
    light_type: One of :data:`LIGHT_TYPES`.
    location: Light location.
    energy: Power in watts (W/m² for SUN).
    size: Emitter size (AREA) or soft radius (POINT/SPOT).
    color: RGB colour, 0..1.
    look_at: Point the light aims at.

#### `to_dict() -> dict[str, Any]`

Serialize, adding the light parameters.

## Primitive animations

### `FadeIn`

```python
FadeIn(target: Target, easing: str = "ease_out") -> None
```

Fade *target* from invisible to fully opaque.

Fading an assembly (an Empty root) fades every mesh under it.

Args:
    target: Object to fade in.
    easing: Easing name (default ``"ease_out"``).

Example:
    >>> scene.play(FadeIn(engine))  # doctest: +SKIP

### `FadeOut`

```python
FadeOut(target: Target, easing: str = "ease_in") -> None
```

Fade *target* from its current opacity to invisible.

Args:
    target: Object to fade out.
    easing: Easing name (default ``"ease_in"``).

### `MoveTo`

```python
MoveTo(target: Target, location: Sequence[float], easing: str = "ease_in_out") -> None
```

Move *target* to an absolute location (in its parent's space).

Args:
    target: Object to move.
    location: Destination ``(x, y, z)``.
    easing: Easing name.

### `MoveBy`

```python
MoveBy(target: Target, offset: Sequence[float], easing: str = "ease_in_out") -> None
```

Move *target* by an offset.

For a component (an object inside an assembly) the offset is a world-space
displacement, even under scaled or rotated parents.

Args:
    target: Object to move.
    offset: ``(dx, dy, dz)``.
    easing: Easing name.

### `RotateTo`

```python
RotateTo(target: Target, euler_degrees: Sequence[float], easing: str = "ease_in_out") -> None
```

Rotate to an absolute Euler orientation, given in degrees.

Args:
    target: Object to rotate.
    euler_degrees: ``(rx, ry, rz)`` in degrees (XYZ order).
    easing: Easing name.

### `ScaleTo`

```python
ScaleTo(target: Target, factor: float | Sequence[float], easing: str = "ease_in_out") -> None
```

Scale to an absolute factor (uniform or per axis).

Args:
    target: Object to scale.
    factor: A positive number, or ``(sx, sy, sz)``.
    easing: Easing name.

## Geometric and material animations

### `Explode`

```python
Explode(target: Target, factor: float = 2.0, origin: str = "centroid", strength: float | None = None, easing: str = "ease_out") -> None
```

Push every component radially away from the assembly centroid.

The runner computes per-part centres and moves each part along the vector
from the assembly centroid, in world space. ``1.0`` = assembled,
``2.0`` = twice as far from the centroid.

Args:
    target: The assembly.
    factor: Separation factor (> 0).
    origin: Explosion origin; only ``"centroid"`` is supported.
    strength: Alias for ``factor`` (wins if given).
    easing: Easing name.

Example:
    >>> scene.play(engine.explode(factor=2.5))  # doctest: +SKIP

### `Disassemble`

```python
Disassemble(target: Target, axis: str = "Z", spacing: float = 1.5, order: Sequence[Target] | None = None, sequential: bool = True, stagger: float = 0.35, easing: str = "ease_in_out") -> None
```

Separate components along an axis, sequentially or simultaneously.

Parts are offset along ``axis`` with even ``spacing`` (world units), in
world space. ``sequential=True`` peels them off one after another;
``sequential=False`` moves them at once.

Args:
    target: The assembly.
    axis: ``"X"``, ``"Y"`` or ``"Z"``.
    spacing: Distance between neighbouring parts (may be negative).
    order: Explicit part order (names); default follows the layout.
    sequential: Stagger the parts.
    stagger: Fraction of the window over which starts are spread (0..1).
    easing: Easing name.

### `XRay`

```python
XRay(target: Target, focus: Focus = None, opacity: float = 0.15, highlight: bool = False, wireframe: bool = False, restore: bool = True, easing: str = "ease_in_out", highlight_strength: float = 1.5, highlight_color: Sequence[float] = (1.0, 0.75, 0.35)) -> None
```

Make the non-focused components translucent to reveal the internals.

Each part gets a private copy of its material before anything is keyed,
so the original materials are never modified (``restore=True``). Focused
parts stay opaque and, with ``highlight=True``, glow; ``wireframe=True``
grows a wireframe overlay on the dimmed parts.

Args:
    target: The assembly.
    focus: Part(s) to keep opaque.
    opacity: Opacity of the other parts (0..1).
    highlight: Emissive highlight on the focused parts.
    wireframe: Wireframe overlay on the dimmed parts.
    restore: Keep the original materials untouched (always the case;
        kept for API compatibility).
    easing: Easing name.
    highlight_strength: Emission strength of the highlight (>= 0).
    highlight_color: Highlight colour (RGB 0..1).

Example:
    >>> scene.play(engine.xray(focus=engine.part("piston"), highlight=True))  # doctest: +SKIP

### `Highlight`

```python
Highlight(target: Target, focus: Focus = None, color: Sequence[float] = (1.0, 0.75, 0.35), strength: float = 1.5, easing: str = "ease_out") -> None
```

Emissive-highlight selected components (the rest are untouched).

Args:
    target: The assembly (or a single part).
    focus: Part(s) to highlight; default all components.
    color: Emission colour (RGB 0..1).
    strength: Emission strength (>= 0).
    easing: Easing name.

### `Wireframe`

```python
Wireframe(target: Target, focus: Focus = None, thickness: float = 0.02, color: Sequence[float] = (0.1, 0.9, 1.0), easing: str = "ease_out") -> None
```

Grow a wireframe overlay on components (a Wireframe modifier).

Args:
    target: The assembly (or a single part).
    focus: Part(s) to wire; default all components.
    thickness: Wire thickness in world units (> 0).
    color: Wire colour (RGB 0..1).
    easing: Easing name.

## Camera animations

### `CameraMove`

```python
CameraMove(camera: Target, location: Sequence[float] | None = None, look_at: LookTarget | None = None, focus: Target | None = None, distance: float | None = None, zoom: float | None = None, easing: str = "ease_in_out") -> None
```

General camera move: reposition, re-aim and/or change focal length.

Provide any subset of ``location``, ``look_at`` (a point or an object),
``focus`` + ``distance`` (place the camera that far from a target along
the current view direction) and ``zoom`` (target focal length in mm).

Args:
    camera: The camera (usually ``scene.camera``).
    location: New camera location.
    look_at: Point or object to aim at.
    focus: Object to aim at / measure ``distance`` from.
    distance: Distance from ``focus``.
    zoom: Target focal length in millimetres.
    easing: Easing name.

Example:
    >>> scene.play(CameraMove(scene.camera, focus=piston, distance=3, zoom=70))  # doctest: +SKIP

### `PanTo`

```python
PanTo(camera: Target, focus: Target | None = None, location: Sequence[float] | None = None, distance: float | None = None, easing: str = "ease_in_out") -> None
```

Glide the camera to frame ``focus``, keeping it aimed at the target.

Args:
    camera: The camera.
    focus: Object to aim at (default: the origin).
    location: Explicit end location.
    distance: End distance from ``focus`` along the current view direction.
    easing: Easing name.

### `LookAt`

```python
LookAt(camera: Target, target: LookTarget, easing: str = "ease_in_out") -> None
```

Re-aim the camera at a point or object without moving it.

Args:
    camera: The camera.
    target: Point ``(x, y, z)`` or object to aim at.
    easing: Easing name.

### `Dolly`

```python
Dolly(camera: Target, focus: Target, distance: float, easing: str = "ease_in_out") -> None
```

Track the camera toward (+) or away from (−) ``focus`` along its view axis.

Args:
    camera: The camera.
    focus: Object to dolly toward.
    distance: Units to move; positive moves closer.
    easing: Easing name.

### `Zoom`

```python
Zoom(camera: Target, focal_length: float, easing: str = "ease_in_out") -> None
```

Animate the camera focal length (lens), in millimetres.

Args:
    camera: The camera.
    focal_length: Target focal length in mm (> 0).
    easing: Easing name.

### `Follow`

```python
Follow(camera: Target, focus: Target, distance: float | None = None, easing: str = "ease_in_out") -> None
```

Keep the camera aimed at a (moving) object for the length of the clip.

Uses a Track-To constraint that is active only during the clip; afterwards
the camera keeps the last aim. With ``distance`` the camera also moves to
that distance from the target.

Args:
    camera: The camera.
    focus: Object to follow.
    distance: Optional end distance from the target.
    easing: Easing name.

### `FocusOn`

```python
FocusOn(camera: Target, focus: Target, margin: float = 1.25, easing: str = "ease_in_out") -> None
```

Move the camera so ``focus`` fills the frame (frustum fit).

Args:
    camera: The camera.
    focus: Object to frame.
    margin: Breathing room; the object fills ``1/margin`` of the frame.
    easing: Easing name.

### `AutoFrame`

```python
AutoFrame(camera: Target, targets: Target | Sequence[Target] | None = None, margin: float = 1.1, easing: str = "ease_in_out") -> None
```

Frame a set of targets, or every subject in the scene.

The fit is a frustum projection with the camera's real lens, sensor and
render aspect: every bounding-box corner lands inside ``1/margin`` of the
frame. Helper geometry such as the studio floor is never measured.

Args:
    camera: The camera.
    targets: Object or list of objects; default all scene objects.
    margin: Breathing room (the single framing knob; > 0).
    easing: Easing name.

Example:
    >>> scene.play(engine.explode(), AutoFrame(scene.camera, margin=1.1))  # doctest: +SKIP

### `OrbitAround`

```python
OrbitAround(camera: Target, focus: Target, degrees: float = 360.0, radius: float | None = None, height: float | None = None, samples: int = 48, easing: str = "linear") -> None
```

Sweep the camera around ``focus`` on a horizontal circle.

Args:
    camera: The camera.
    focus: Object to orbit (an assembly orbits the centre of its meshes).
    degrees: Sweep angle; negative goes clockwise.
    radius: Horizontal radius (default: the current distance).
    height: Height above the focus (default: the current height).
    samples: Keyframes along the arc (>= 2).
    easing: Easing name (default ``"linear"``).

### `SplinePath`

```python
SplinePath(camera: Target, points: Sequence[Sequence[float]], focus: Target | None = None, samples: int = 64, easing: str = "ease_in_out") -> None
```

Fly the camera through control points along a Catmull-Rom spline.

Args:
    camera: The camera.
    points: Two or more ``(x, y, z)`` control points.
    focus: Object to keep aimed at (default: look along the path).
    samples: Keyframes along the path (>= 2).
    easing: Easing name.

## Groups

### `AnimationGroup`

```python
AnimationGroup(*animations: Animation, lag_ratio: float = 0.0) -> None
```

Play several animations within one ``play()`` window.

``lag_ratio`` controls the stagger, exactly as in Manim:

* ``0.0``: all members start at the same frame (parallel).
* ``1.0``: each member starts when the previous one ends (sequential).
* in between: an overlapping cascade.

Args:
    *animations: Member animations (groups may be nested).
    lag_ratio: Stagger between members, 0..1.

Raises:
    ValidationError: No members, a member that is not an Animation, or a
        ``lag_ratio`` outside 0..1.

Example:
    >>> scene.play(AnimationGroup(FadeIn(a), FadeIn(b), lag_ratio=0.5))  # doctest: +SKIP

### `LaggedStart`

```python
LaggedStart(*animations: Animation, lag_ratio: float = 0.15) -> None
```

A cascade where members start shortly after one another.

Args:
    *animations: Member animations.
    lag_ratio: Stagger between members (default 0.15).

### `Succession`

```python
Succession(*animations: Animation) -> None
```

Members play strictly one after another (``lag_ratio=1``).

Args:
    *animations: Member animations.

## Base class

### `Animation`

```python
Animation(target: Target, easing: str = "ease_in_out") -> None
```

Base class: one animation of one target.

Args:
    target: The object to animate (a BObject or its name).
    easing: Easing name; see :data:`axis3d.core.easing.EASINGS`.

Raises:
    ValidationError: Unknown easing or a target of the wrong type.

#### `target_name  (property)`

Name of the animated object.

## Render settings

### `RenderSettings`

```python
RenderSettings(resolution: tuple[int, int] = (1920, 1080), fps: int = 60, engine: str = "CYCLES", samples: int = 128, denoise: bool = True, device: str = "AUTO", transparent_film: bool = False, output: str = "render/axis_out.mp4", format: str = "MP4", quality: str = "HIGH", resolution_percentage: int = 100, soft_shadows: bool = False, frame_start: int | None = None, frame_end: int | None = None, preset: str | None = None) -> None
```

Validated, serializable render settings.

Attributes:
    resolution: Output size in pixels at 100 %.
    fps: Frames per second.
    engine: ``"CYCLES"`` or ``"EEVEE"`` (aliases accepted).
    samples: Render samples per pixel.
    denoise: Enable the Cycles denoiser.
    device: ``"AUTO"`` (GPU if one is found, else CPU), ``"GPU"`` or ``"CPU"``.
    transparent_film: Render with a transparent background.
    output: Output path; relative paths resolve against the caller's cwd.
    format: One of :data:`OUTPUT_FORMATS`.
    quality: FFmpeg quality for muxed video (``"LOW"``, ``"MEDIUM"``, ``"HIGH"``).
    resolution_percentage: Scale applied to ``resolution``; set by the preset.
    soft_shadows: Widen light sources for softer shadows.
    frame_start: First frame of an optional render range (inclusive).
    frame_end: Last frame of an optional render range (inclusive).
    preset: Name of the quality preset that produced these settings.

#### `container  (property)`

Video container extension (``"mp4"``…) or None for image output.

#### `is_sequence  (property)`

True when the output is an image sequence rather than a video.

#### `to_dict() -> dict[str, Any]`

Serialize for the scene spec.

## Exceptions

### `AxisError`

```python
AxisError
```

Base class for all Axis errors.

### `ValidationError`

```python
ValidationError
```

An argument or scene configuration is invalid.

Also a :class:`ValueError`, so generic ``except ValueError`` handlers work.

### `AssetError`

```python
AssetError
```

An asset could not be located, imported, or reconstructed.

### `GeometryError`

```python
GeometryError
```

A geometry operation could not be performed.

### `MaterialError`

```python
MaterialError
```

A material operation failed.

### `TimelineError`

```python
TimelineError
```

Invalid timeline or animation scheduling.

### `RenderError`

```python
RenderError
```

Rendering failed (Blender exited non-zero or could not start).

### `BlenderNotFoundError`

```python
BlenderNotFoundError
```

No Blender executable could be located.
