"""Axis runner — executes INSIDE ``blender --background``.

    blender --background --factory-startup --python runner.py -- --spec spec.json [--frame N]

Reconstructs the scene from the JSON spec, lowers every timeline clip into
``bpy`` keyframes (geometric clips are solved here against live geometry), then
renders. This file is the ONLY place ``bpy`` is touched.
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import sys
import traceback
import warnings
import zlib

try:
    import bpy
    from mathutils import Euler, Matrix, Vector
except Exception:  # pragma: no cover - outside Blender
    bpy = None
    Euler = Matrix = Vector = None


# ---------------------------------------------------------------------------
# tiny logger (no axis import inside Blender)
# ---------------------------------------------------------------------------
def log(level: str, msg: str) -> None:
    """Print one ``[axis][level]`` line; the bridge parses these."""
    print(f"[axis][{level}] {msg}", flush=True)


def _install_warning_hook() -> None:
    """Report every Python warning (e.g. bpy DeprecationWarning) on one
    ``[axis][deprecation]`` line. With AXIS_WARNINGS=error they raise instead,
    which the probes below treat like a missing property."""
    mode = os.environ.get("AXIS_WARNINGS", "always").lower()
    warnings.simplefilter("error" if mode == "error" else "always", DeprecationWarning)

    def show(message, category, filename, lineno, file=None, line=None):
        print(f"[axis][deprecation] {category.__name__}: {message} ({os.path.basename(filename)}:{lineno})",
              flush=True)

    warnings.showwarning = show


# ---------------------------------------------------------------------------
# bpy probes: every version-dependent access goes through try/except here,
# never through a bpy.app.version check
# ---------------------------------------------------------------------------
def _try_set(obj, attr, value) -> bool:
    """Set ``obj.attr = value`` if the property exists and accepts the value."""
    if obj is None:
        return False
    try:
        if not hasattr(obj, attr):
            return False
        setattr(obj, attr, value)
        return True
    except Exception:
        return False


def _ensure_node_tree(idblock):
    """Node tree of a material/world. Blender 5.x always has one (``use_nodes``
    is deprecated); older versions need ``use_nodes = True`` first."""
    if getattr(idblock, "node_tree", None) is None:
        _try_set(idblock, "use_nodes", True)
    return getattr(idblock, "node_tree", None)


def _set_blended(mat) -> None:
    """Alpha-blended surface: surface_render_method (EEVEE Next, 4.2+), else
    the legacy blend_method."""
    if not _try_set(mat, "surface_render_method", "BLENDED"):
        _try_set(mat, "blend_method", "BLEND")


def _op(path):
    """Resolve an operator like ``"wm.obj_import"``; None if it doesn't exist."""
    mod, name = path.split(".")
    try:
        op = getattr(getattr(bpy.ops, mod), name)
        op.get_rna_type()  # raises if the operator is not registered
        return op
    except Exception:
        return None


def _call_first_op(paths, **kw):
    """Call the first registered operator from *paths*."""
    for path in paths:
        op = _op(path)
        if op is not None:
            return op(**kw)
    raise RuntimeError(f"none of these operators exist in this Blender: {', '.join(paths)}")


IMPORTERS = {
    ".glb": ("import_scene.gltf",),
    ".gltf": ("import_scene.gltf",),
    ".obj": ("wm.obj_import", "import_scene.obj"),
    ".stl": ("wm.stl_import", "import_mesh.stl"),
    ".fbx": ("import_scene.fbx",),
}


EASINGS = {
    "linear": ("LINEAR", "AUTO"),
    "ease_in": ("SINE", "EASE_IN"),
    "ease_out": ("SINE", "EASE_OUT"),
    "ease_in_out": ("SINE", "EASE_IN_OUT"),
    "smooth": ("BEZIER", "AUTO"),
    "quad_out": ("QUAD", "EASE_OUT"),
    "cubic_in_out": ("CUBIC", "EASE_IN_OUT"),
    "expo_out": ("EXPO", "EASE_OUT"),
    "back_out": ("BACK", "EASE_OUT"),
    "bounce_out": ("BOUNCE", "EASE_OUT"),
    "elastic_out": ("ELASTIC", "EASE_OUT"),
}
EPS = 1e-5
# separator in the names produced by BObject.part(): "<root>::part::<substring>"
PART_SEP = "::part::"

# output format -> Blender image file_format. Video formats render PNG frames;
# the authoring-side bridge muxes them (Blender never encodes video here).
_IMAGE_FORMATS = {
    "MP4": "PNG",
    "WEBM": "PNG",
    "MKV": "PNG",
    "PNG": "PNG",
    "PNG_SEQUENCE": "PNG",
    "JPEG": "JPEG",
    "EXR": "OPEN_EXR",
}
_VIDEO_FORMATS = ("MP4", "WEBM", "MKV")


# ===========================================================================
# scene reset / world / render
# ===========================================================================
def clear_scene() -> None:
    """Delete every object and orphaned datablock from the startup scene."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.curves):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def _studio_gradient(nt, bg, base) -> None:
    """Soft vertical gradient: dim below, a light band at the horizon, soft top."""
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    # remap the view direction so that the gradient's X runs 0 (down) .. 1 (up)
    mapping.inputs["Location"].default_value = (0.5, 0.0, 0.0)
    mapping.inputs["Rotation"].default_value = (0.0, math.radians(90.0), 0.0)
    mapping.inputs["Scale"].default_value = (0.5, 0.5, 0.5)
    grad = nt.nodes.new("ShaderNodeTexGradient")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    stops = ramp.color_ramp.elements
    stops[0].position, stops[1].position = 0.2, 1.0
    stops[0].color = (base[0] * 0.5, base[1] * 0.5, base[2] * 0.5, 1.0)
    stops[1].color = (base[0] + 0.22, base[1] + 0.23, base[2] + 0.26, 1.0)
    horizon = stops.new(0.55)
    horizon.color = (base[0] * 2.0 + 0.05, base[1] * 2.0 + 0.05, base[2] * 2.0 + 0.06, 1.0)
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])


def apply_world(world_spec: dict) -> None:
    """Set up the world: an HDRI if given and found, else a studio gradient."""
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    nt = _ensure_node_tree(world)
    bg = nt.nodes.get("Background")
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
        out = nt.nodes.get("World Output") or nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bg.inputs["Strength"].default_value = float(world_spec.get("strength", 1.0))

    hdri = world_spec.get("hdri")
    if hdri and os.path.exists(hdri):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        try:
            env.image = bpy.data.images.load(hdri, check_existing=True)
            nt.links.new(env.outputs["Color"], bg.inputs["Color"])
            return
        except Exception as exc:
            log("warn", f"HDRI load failed ({exc}); using studio gradient")
            nt.nodes.remove(env)
    elif hdri:
        log("warn", f"HDRI '{hdri}' not found; using studio gradient")
    c = world_spec.get("background", [0.02, 0.02, 0.03])
    bg.inputs["Color"].default_value = (c[0], c[1], c[2], 1.0)
    try:
        _studio_gradient(nt, bg, c)
    except Exception as exc:
        log("warn", f"studio world setup failed ({exc}); using flat background")


def _set_engine(scene, token: str) -> str:
    if str(token).upper() == "EEVEE":
        # 4.2-4.x call it BLENDER_EEVEE_NEXT, 5.x BLENDER_EEVEE again
        for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if _try_set(scene.render, "engine", name):
                return "EEVEE"
        log("warn", "EEVEE is not available; falling back to Cycles")
    scene.render.engine = "CYCLES"
    return "CYCLES"


GPU_BACKENDS = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")


def _setup_cycles_device(scene, wanted: str) -> str:
    """Use the first Cycles GPU backend that reports a device, else the CPU.
    Returns a short description of the device used (it is logged)."""
    if str(wanted).upper() == "CPU":
        scene.cycles.device = "CPU"
        return "CPU (requested)"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except Exception as exc:
        scene.cycles.device = "CPU"
        return f"CPU (no Cycles preferences: {exc})"
    for backend in GPU_BACKENDS:
        try:
            prefs.compute_device_type = backend
        except Exception:
            continue  # backend not compiled into this build / platform
        try:
            prefs.get_devices()
        except Exception:
            try:
                prefs.refresh_devices()
            except Exception:
                continue
        gpus = [d for d in prefs.devices if getattr(d, "type", "") == backend]
        if not gpus:
            continue
        for d in prefs.devices:
            d.use = d.type == backend
        try:
            scene.cycles.device = "GPU"
        except Exception:
            continue
        return f"GPU {backend}: " + ", ".join(d.name for d in gpus)
    try:
        prefs.compute_device_type = "NONE"
    except Exception:
        pass
    scene.cycles.device = "CPU"
    return "CPU (no GPU backend found: tried " + "/".join(GPU_BACKENDS) + ")"


def _setup_cycles(scene, rs: dict) -> None:
    samples = int(rs.get("samples", 12))
    denoise = bool(rs.get("denoise", False))
    scene.cycles.samples = samples
    _try_set(scene.cycles, "preview_samples", samples)
    _try_set(scene.render, "use_simplify", True)
    _try_set(scene.render, "simplify_subdivision_render", 0)
    # final-render denoising lives on scene.cycles; very old builds had it on the view layer
    if not _try_set(scene.cycles, "use_denoising", denoise):
        _try_set(getattr(bpy.context.view_layer, "cycles", None), "use_denoising", denoise)
    if denoise:
        _try_set(scene.cycles, "denoiser", "OPENIMAGEDENOISE")
    # adaptive sampling keeps low-sample previews fast
    _try_set(scene.cycles, "use_adaptive_sampling", True)
    log("info", f"cycles: {samples} samples, denoise={denoise}, device={_setup_cycles_device(scene, rs.get('device', 'AUTO'))}")


def _setup_eevee(scene, rs: dict) -> None:
    eevee = scene.eevee
    samples = int(rs.get("samples", 16))
    _try_set(eevee, "taa_render_samples", samples)
    # EEVEE Next (4.2+) gets AO and reflections from ray tracing; legacy EEVEE
    # (< 4.2) had use_gtao. Only touch whichever exists.
    if not _try_set(eevee, "use_raytracing", True):
        _try_set(eevee, "use_gtao", True)
    _try_set(eevee, "use_shadows", True)
    log("info", f"eevee: {samples} samples")


def apply_render(rs: dict, still: bool) -> dict | None:
    """Configure scene render settings.

    Returns the mux job (frames_dir, output, fps) for video formats; the
    bridge muxes the frames after Blender exits. None for stills/sequences.
    """
    scene = bpy.context.scene
    engine = _set_engine(scene, rs.get("engine", "CYCLES"))
    if engine == "CYCLES":
        _setup_cycles(scene, rs)
    else:
        _setup_eevee(scene, rs)

    res = rs.get("resolution", [1920, 1080])
    scene.render.resolution_x, scene.render.resolution_y = int(res[0]), int(res[1])
    scene.render.resolution_percentage = int(rs.get("resolution_percentage", 100))
    scene.render.fps = int(rs.get("fps", 24))
    scene.render.film_transparent = bool(rs.get("transparent_film", False))
    _try_set(scene.render, "use_file_extension", True)

    fmt = str(rs.get("format", "MP4")).upper()
    img = scene.render.image_settings
    # The bridge already resolved these against the caller's cwd; abspath is
    # only a guard for specs written by hand.
    output = os.path.abspath(rs.get("output") or "axis_out")
    frames_dir = os.path.abspath(rs.get("frames_dir") or os.path.dirname(output))

    if still:
        ext = os.path.splitext(output)[1].lower()
        img.file_format = {".jpg": "JPEG", ".jpeg": "JPEG", ".exr": "OPEN_EXR"}.get(ext, "PNG")
    else:
        img.file_format = _IMAGE_FORMATS.get(fmt, "PNG")
    if scene.render.film_transparent and img.file_format in ("PNG", "OPEN_EXR"):
        _try_set(img, "color_mode", "RGBA")
    else:
        _try_set(img, "color_mode", "RGB")

    if still:
        os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
        scene.render.filepath = output
        return None
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.filepath = os.path.join(frames_dir, "frame_")
    log("info", f"frames -> {frames_dir}")
    if fmt in _VIDEO_FORMATS:
        return {"frames_dir": frames_dir, "output": output, "fps": scene.render.fps}
    return None


# ===========================================================================
# geometry helpers
# ===========================================================================
def descendants(root):
    """All objects below *root* in the parent hierarchy (any depth)."""
    out, stack = [], list(root.children)
    while stack:
        o = stack.pop()
        out.append(o)
        stack.extend(o.children)
    return out


def mesh_descendants(root):
    """Mesh objects below *root*; *root* itself if it is a mesh with no mesh children."""
    md = [o for o in descendants(root) if o.type == "MESH"]
    if not md and root.type == "MESH":
        md = [root]
    return md


def world_center(obj) -> Vector:
    """World-space centre of *obj*'s bounding box (its origin for non-meshes)."""
    if obj.type == "MESH" and obj.data and len(obj.bound_box):
        local = sum((Vector(c) for c in obj.bound_box), Vector()) / 8.0
        return obj.matrix_world @ local
    return obj.matrix_world.translation.copy()


def bounding_sphere(objs):
    """(centre, radius) of a sphere through the bounding-box corners of *objs*."""
    pts = []
    for o in objs:
        if o.type == "MESH" and len(o.bound_box):
            pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
        else:
            pts.append(o.matrix_world.translation)
    if not pts:
        return Vector((0, 0, 0)), 1.0
    center = sum(pts, Vector()) / len(pts)
    radius = max((p - center).length for p in pts)
    return center, max(radius, 0.1)


def look_at_euler(eye, target, prev=None):
    """Euler aiming -Z from *eye* at *target*. With *prev* (radians), pick the
    equivalent angles closest to it so interpolation never spins the long way."""
    d = Vector(target) - Vector(eye)
    if d.length < EPS:
        return tuple(prev) if prev is not None else (0.0, 0.0, 0.0)
    quat = d.to_track_quat("-Z", "Y")
    if prev is None:
        return tuple(quat.to_euler())
    return tuple(quat.to_euler("XYZ", Euler(prev, "XYZ")))


def fib_dir(i: int, n: int) -> Vector:
    """Unit vector *i* of *n* spread evenly over the sphere (Fibonacci lattice)."""
    n = max(n, 1)
    y = 1 - (i / max(n - 1, 1)) * 2 if n > 1 else 0.0
    r = math.sqrt(max(0.0, 1 - y * y))
    phi = i * math.pi * (3 - math.sqrt(5))
    return Vector((math.cos(phi) * r, math.sin(phi) * r, y))


def catmull_rom(points, t):
    """Sample a Catmull-Rom spline through *points* at t in [0, 1]."""
    n = len(points)
    if n == 1:
        return points[0].copy()
    if n == 2:
        return points[0].lerp(points[1], t)
    seg = t * (n - 1)
    i = min(int(seg), n - 2)
    f = seg - i
    p0 = points[max(i - 1, 0)]
    p1 = points[i]
    p2 = points[i + 1]
    p3 = points[min(i + 2, n - 1)]
    f2, f3 = f * f, f * f * f
    return 0.5 * (
        (2 * p1)
        + (-p0 + p2) * f
        + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f2
        + (-p0 + 3 * p1 - 3 * p2 + p3) * f3
    )


# ===========================================================================
# material library (caching + emission + restoration)
# ===========================================================================
def _principled_node(mat):
    """The material's Principled BSDF, created and wired up if missing."""
    nt = _ensure_node_tree(mat)
    if nt is None:
        return None
    node = nt.nodes.get("Principled BSDF") or next(
        (n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if node is None:
        node = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) \
            or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(node.outputs["BSDF"], out.inputs["Surface"])
    return node


def _emission_sockets(node):
    color = node.inputs.get("Emission Color") or node.inputs.get("Emission")
    strength = node.inputs.get("Emission Strength")
    return color, strength


class MatLib:
    """Caches generated materials and remembers originals for restoration."""

    def __init__(self) -> None:
        self.cache: dict = {}
        self.originals: dict = {}

    def remember(self, obj) -> None:
        """Record *obj*'s current materials (once) so they can be restored."""
        if obj.data and obj.name not in self.originals:
            self.originals[obj.name] = list(obj.data.materials)

    def restore(self, obj) -> None:
        """Put back the materials recorded by :meth:`remember`."""
        if obj.name in self.originals and obj.data:
            obj.data.materials.clear()
            for m in self.originals[obj.name]:
                obj.data.materials.append(m)

    def emissive(self, color, strength=1.5):
        """Cached emissive material for *color* / *strength*."""
        key = ("emis", tuple(round(c, 3) for c in color), round(strength, 2))
        if key in self.cache:
            return self.cache[key]
        mat = bpy.data.materials.new("axis_emissive")
        bsdf = _principled_node(mat)
        cs, ss = _emission_sockets(bsdf)
        if cs:
            cs.default_value = (color[0], color[1], color[2], 1.0)
        if ss:
            ss.default_value = strength
        self.cache[key] = mat
        return mat

    def floor(self, color, roughness):
        """Cached studio-floor material."""
        key = ("floor", tuple(round(c, 3) for c in color), round(roughness, 2))
        if key in self.cache:
            return self.cache[key]
        mat = bpy.data.materials.new("axis_floor")
        bsdf = _principled_node(mat)
        bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        self.cache[key] = mat
        return mat


MATLIB = MatLib()


_SINGLE_USER = set()  # object names already given private mesh/materials


def _make_single_user(obj):
    """Alpha/emission are keyed per object, so meshes and materials that
    imported assets share between parts are copied once per object. The
    originals are remembered in MATLIB so restoration still works."""
    if obj.name in _SINGLE_USER:
        return
    _SINGLE_USER.add(obj.name)
    MATLIB.remember(obj)  # before any copy, so the shared originals are kept
    if obj.type == "MESH" and obj.data.users > 1:
        obj.data = obj.data.copy()
    mats = obj.data.materials
    if not len(mats):
        mats.append(bpy.data.materials.new(f"{obj.name}_mat"))
    for i, m in enumerate(list(mats)):
        if m is None:
            mats[i] = bpy.data.materials.new(f"{obj.name}_mat{i}")
        else:
            # always a private copy, even for the last user of a shared
            # material: keys must never land on the remembered original
            c = m.copy()
            c.use_fake_user = False
            mats[i] = c


def principled(obj):
    """Principled BSDF of the object's first (private) material, set up for
    alpha blending. Materials are made single-user first, so keying alpha or
    emission on one part never leaks into parts that shared the material."""
    if obj.data is None or not hasattr(obj.data, "materials"):
        return None
    _make_single_user(obj)
    mat = obj.data.materials[0]
    _set_blended(mat)
    return _principled_node(mat)


# ===========================================================================
# keyframing
# ===========================================================================
def _fcurves(anim_data):
    """F-curves of the action assigned to *anim_data*.

    Blender 4.4+ stores them in layered actions (layers -> strips ->
    channelbags, one per slot); 5.x removed ``Action.fcurves``. Probe the
    layered API first so 4.4+ never touches the deprecated proxy."""
    if not anim_data or not anim_data.action:
        return []
    action = anim_data.action
    layers = getattr(action, "layers", None)
    if layers is not None and len(layers):
        slot = getattr(anim_data, "action_slot", None)
        out = []
        for layer in layers:
            for strip in layer.strips:
                bag = None
                if slot is not None:
                    try:
                        bag = strip.channelbag(slot)
                    except Exception:
                        bag = None
                bags = [bag] if bag is not None else list(getattr(strip, "channelbags", []))
                for b in bags:
                    out.extend(b.fcurves)
        return out
    try:
        return list(action.fcurves)  # legacy actions (< 4.4)
    except Exception:
        return []


def _set_easing(anim_data, frame, easing, data_path=None):
    """Apply *easing* to the keys at *frame* (optionally only on *data_path*)."""
    interp, ease = EASINGS.get(easing, EASINGS["ease_in_out"])
    for fc in _fcurves(anim_data):
        if data_path is not None and fc.data_path != data_path:
            continue
        for kp in fc.keyframe_points:
            if abs(kp.co.x - frame) < 0.5:
                _try_set(kp, "interpolation", interp)
                _try_set(kp, "easing", ease)


def key_transform(obj, channel, frame, value, easing):
    """Key *channel* (location/rotation_euler [degrees]/scale) at *frame* with *easing*."""
    if channel == "rotation_euler":
        obj.rotation_mode = "XYZ"
        value = [math.radians(v) for v in value]
    setattr(obj, channel, value)
    obj.keyframe_insert(channel, frame=frame)
    _set_easing(obj.animation_data, frame, easing, channel)


def key_alpha(obj, frame, value, easing):
    """Key the alpha of *obj*'s private material at *frame*."""
    node = principled(obj)
    if node is None:
        return
    socket = node.inputs["Alpha"]
    socket.default_value = value
    socket.keyframe_insert("default_value", frame=frame)
    _set_easing(obj.data.materials[0].node_tree.animation_data, frame, easing, socket.path_from_id("default_value"))


def key_emission(obj, frame, color, strength, easing):
    """Key the emission colour and strength of *obj*'s private material at *frame*."""
    node = principled(obj)
    if node is None:
        return
    cs, ss = _emission_sockets(node)
    if cs:
        cs.default_value = (color[0], color[1], color[2], 1.0)
        cs.keyframe_insert("default_value", frame=frame)
    if ss:
        ss.default_value = strength
        ss.keyframe_insert("default_value", frame=frame)
    _set_easing(obj.data.materials[0].node_tree.animation_data, frame, easing)  # both sockets


def key_lens(cam, frame, value, easing):
    """Key the camera focal length at *frame*."""
    cam.data.lens = value
    cam.data.keyframe_insert("lens", frame=frame)
    _set_easing(cam.data.animation_data, frame, easing, "lens")


# ===========================================================================
# clip context
# ===========================================================================
class Ctx:
    """Per-render state: object lookup, the camera, and the last keyed value of each channel."""
    def __init__(self, objmap, camera):
        self.objmap = objmap
        self.camera = camera
        self.state: dict = {}
        self.roots: list = []  # spec object root names (subjects)

    def get(self, name, channel, default):
        """Last keyed value of (*name*, *channel*), or *default*."""
        return self.state.get((name, channel), default)

    def set(self, name, channel, value):
        """Record the last keyed value of (*name*, *channel*)."""
        self.state[(name, channel)] = list(value) if isinstance(value, (list, tuple)) else value


def _obj(ctx, name):
    o = ctx.objmap.get(name)
    if o is None:
        log("warn", f"object '{name}' not found; skipping clip")
    return o


def resolve_components(ctx, clip):
    """Objects a geometric clip acts on: declared components, else the target's meshes."""
    names = clip["params"].get("components") or []
    objs = [ctx.objmap[n] for n in names if ctx.objmap.get(n)]
    if objs:
        return objs
    root = ctx.objmap.get(clip["target"])
    if root is None:
        return []
    md = mesh_descendants(root)
    for o in md:
        ctx.objmap.setdefault(o.name, o)
    return md


# ===========================================================================
# transform / visibility appliers
# ===========================================================================
def apply_move_to(clip, ctx):
    """``move_to`` clip: key location from the current value to the target location."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    frm = ctx.get(obj.name, "location", list(obj.location))
    to = clip["params"]["location"]
    key_transform(obj, "location", s, frm, ez)
    key_transform(obj, "location", e, to, ez)
    ctx.set(obj.name, "location", to)


def world_delta_to_local(obj, delta):
    """Convert a world-space displacement into obj.location's (parent-local) space."""
    if obj.parent is not None:
        m = obj.parent.matrix_world @ obj.matrix_parent_inverse
    else:
        m = Matrix.Identity(4)
    return m.to_3x3().inverted_safe() @ Vector(delta)


def apply_move_by(clip, ctx):
    """``move_by`` clip: key a world-space offset (converted to parent space)."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    frm = ctx.get(obj.name, "location", list(obj.location))
    off = clip["params"]["offset"]
    if obj.parent is not None:  # component: the offset is a world displacement
        off = world_delta_to_local(obj, off)
    to = [frm[i] + off[i] for i in range(3)]
    key_transform(obj, "location", s, frm, ez)
    key_transform(obj, "location", e, to, ez)
    ctx.set(obj.name, "location", to)


def apply_rotate_to(clip, ctx):
    """``rotate_to`` clip: key an absolute Euler rotation in degrees."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    frm = ctx.get(obj.name, "rotation_euler", [math.degrees(v) for v in obj.rotation_euler])
    to = clip["params"]["euler_degrees"]
    key_transform(obj, "rotation_euler", s, frm, ez)
    key_transform(obj, "rotation_euler", e, to, ez)
    ctx.set(obj.name, "rotation_euler", to)


def apply_scale_to(clip, ctx):
    """``scale_to`` clip: key an absolute scale."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    frm = ctx.get(obj.name, "scale", list(obj.scale))
    to = clip["params"]["scale"]
    key_transform(obj, "scale", s, frm, ez)
    key_transform(obj, "scale", e, to, ez)
    ctx.set(obj.name, "scale", to)


def apply_fade(clip, ctx):
    """``fade`` clip: key alpha on the target's meshes (an Empty fans out to its meshes)."""
    obj = _obj(ctx, clip["target"])
    if not obj:
        return
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    p = clip["params"]
    to = p["to"]
    # an Empty (root assembly) has no material: fade the meshes under it
    keyed = 0
    for o in (mesh_descendants(obj) if obj.data is None else [obj]):
        frm = p["from"] if p["from"] is not None else ctx.get(o.name, "alpha", [1.0])[0]
        key_alpha(o, s, frm, ez)
        key_alpha(o, e, to, ez)
        ctx.set(o.name, "alpha", [to])
        if o.data and len(o.data.materials):
            keyed += 1
            for mat in o.data.materials:
                if mat is not None:
                    _set_blended(mat)
    log("info", f"fade: alpha keys set on {keyed} mesh(es) for '{clip['target']}'")


# ===========================================================================
# geometric appliers (real algorithms)
# ===========================================================================
def apply_explode(clip, ctx):
    """``explode`` clip: move each part away from the assembly centroid, in world space."""
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    objs = resolve_components(ctx, clip)
    if not objs:
        return
    factor = clip["params"]["factor"]
    centroid = sum((world_center(o) for o in objs), Vector()) / len(objs)
    max_disp = 0.0
    for i, o in enumerate(objs):
        vec = world_center(o) - centroid
        delta = vec * (factor - 1.0)
        if delta.length < EPS:
            # central part: nudge along a deterministic outward direction
            delta = fib_dir(i, len(objs)) * (factor - 1.0)
        max_disp = max(max_disp, delta.length)
        delta = world_delta_to_local(o, delta)
        frm = ctx.get(o.name, "location", list(o.location))
        to = [frm[0] + delta.x, frm[1] + delta.y, frm[2] + delta.z]
        key_transform(o, "location", s, frm, ez)
        key_transform(o, "location", e, to, ez)
        ctx.set(o.name, "location", to)
    log("info", f"explode: {len(objs)} components, centroid={tuple(round(v, 3) for v in centroid)}, "
                f"max world displacement={max_disp:.3f} (factor {factor})")


def apply_disassemble(clip, ctx):
    """``disassemble`` clip: spread parts along an axis, optionally staggered."""
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    objs = resolve_components(ctx, clip)
    if not objs:
        return
    by_name = {o.name: o for o in objs}
    order = [by_name[n] for n in clip["params"].get("order", []) if n in by_name] or objs
    axis = clip["params"]["axis"]
    spacing = clip["params"]["spacing"]
    stagger = clip["params"]["stagger"]
    axis_vec = {"X": Vector((1, 0, 0)), "Y": Vector((0, 1, 0)), "Z": Vector((0, 0, 1))}[axis]
    if not clip["params"].get("order"):
        # discovered parts: follow their layout so they don't pass through each other
        order = sorted(order, key=lambda o: (round(world_center(o).dot(axis_vec), 4), o.name))
    n = len(order)
    span = max(e - s, 1)
    for i, o in enumerate(order):
        offset = world_delta_to_local(o, axis_vec * ((i - (n - 1) / 2.0) * spacing))
        frm = ctx.get(o.name, "location", list(o.location))
        to = [frm[0] + offset.x, frm[1] + offset.y, frm[2] + offset.z]
        cs = s + int(round(span * stagger * (i / max(n - 1, 1)))) if stagger else s
        key_transform(o, "location", cs, frm, ez)
        key_transform(o, "location", e, to, ez)
        ctx.set(o.name, "location", to)


HIGHLIGHT_TINT = [1.0, 0.75, 0.35]  # warm, keeps surface detail visible
HIGHLIGHT_STRENGTH = 1.5


def apply_xray(clip, ctx):
    """``xray`` clip: fade non-focused parts, highlight / wireframe as requested."""
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    objs = resolve_components(ctx, clip)
    if not objs:
        return
    focus = set(clip["params"].get("focus") or [])
    opacity = clip["params"]["opacity"]
    do_highlight = clip["params"].get("highlight", False)
    do_wire = clip["params"].get("wireframe", False)
    hl_strength = clip["params"].get("highlight_strength", HIGHLIGHT_STRENGTH)
    hl_color = clip["params"].get("highlight_color") or HIGHLIGHT_TINT
    for o in objs:
        MATLIB.remember(o)
        focused = o.name in focus
        frm = ctx.get(o.name, "alpha", [1.0])[0]
        to = 1.0 if focused else opacity
        key_alpha(o, s, frm, ez)
        key_alpha(o, e, to, ez)
        ctx.set(o.name, "alpha", [to])
        if focused and do_highlight:
            key_emission(o, s, hl_color, 0.0, ez)
            key_emission(o, e, hl_color, hl_strength, ez)
        if (not focused) and do_wire:
            _key_wireframe(ctx, o, s, e, max(ctx.get(o.name, "wire", 0.0), 0.015), [0.4, 0.8, 1.0], ez)


def apply_highlight(clip, ctx):
    """``highlight`` clip: key emission on the focused parts."""
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    focus = set(clip["params"].get("focus") or [])
    objs = [o for o in resolve_components(ctx, clip) if o.name in focus] or resolve_components(ctx, clip)
    params = clip["params"]
    color = params.get("color") or HIGHLIGHT_TINT
    strength = params.get("strength", HIGHLIGHT_STRENGTH)
    for o in objs:
        key_emission(o, s, color, 0.0, ez)
        key_emission(o, e, color, strength, ez)
        ctx.set(o.name, "emission", strength)


def _ensure_wireframe(obj, thickness, color):
    """The object's Axis wireframe modifier (an emissive overlay that keeps the
    original surface), created on first use. Its mesh/materials are made
    private first so the extra material slot never leaks to other objects."""
    mod = obj.modifiers.get("axis_wire")
    if mod is None:
        if obj.type == "MESH":
            _make_single_user(obj)
        mod = obj.modifiers.new("axis_wire", "WIREFRAME")
        mod.use_replace = False
        mod.thickness = 0.0
        wire_mat = MATLIB.emissive(color, 4.0)
        if obj.data and wire_mat.name not in [m.name for m in obj.data.materials]:
            obj.data.materials.append(wire_mat)
            mod.material_offset = len(obj.data.materials) - 1
    return mod


def _key_wireframe(ctx, obj, s, e, thickness, color, easing):
    """Grow the wireframe overlay from its current thickness (0 before any
    wireframe clip, so nothing shows earlier) to *thickness* over [s, e]."""
    mod = _ensure_wireframe(obj, thickness, color)
    dp = f'modifiers["{mod.name}"].thickness'
    frm = ctx.get(obj.name, "wire", 0.0)
    mod.thickness = frm
    obj.keyframe_insert(dp, frame=s)
    mod.thickness = thickness
    obj.keyframe_insert(dp, frame=e)
    _set_easing(obj.animation_data, s, easing, dp)
    _set_easing(obj.animation_data, e, easing, dp)
    ctx.set(obj.name, "wire", thickness)


def apply_wireframe(clip, ctx):
    """``wireframe`` clip: grow a wireframe overlay on the focused parts."""
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    objs = resolve_components(ctx, clip)
    focus = set(clip["params"].get("focus") or [])
    if focus:
        objs = [o for o in objs if o.name in focus] or objs
    thickness = clip["params"]["thickness"]
    color = clip["params"]["color"]
    for o in objs:
        _key_wireframe(ctx, o, s, e, thickness, color, ez)


# ===========================================================================
# camera appliers
# ===========================================================================
def _eval_at(frame):
    """Evaluate the scene at *frame* so world positions/bounds are current.
    (Overwrites live transforms with animated values: camera appliers must read
    their 'from' values from ctx.state, never from the live camera.)"""
    try:
        bpy.context.scene.frame_set(int(frame))
        bpy.context.view_layer.update()
    except Exception as exc:
        log("warn", f"could not evaluate frame {frame}: {exc}")


def _cam_lens(ctx):
    cam = ctx.camera
    return ctx.get(cam.name, "lens", cam.data.lens)


def _key_lens(cam, ctx, frame, value, easing):
    key_lens(cam, frame, value, easing)
    ctx.set(cam.name, "lens", value)


def _focus_center(ctx, name):
    """Where the camera should look for *name*: a mesh's bounding-box centre,
    or for an assembly (Empty) the centre of its meshes' combined box."""
    if not name:
        return Vector((0, 0, 0))
    o = ctx.objmap.get(name)
    if o is None:
        return Vector((0, 0, 0))
    if o.type != "MESH":
        meshes = [m for m in mesh_descendants(o) if m.type == "MESH" and not m.get("axis_helper")]
        if meshes:
            return _box_sphere(meshes)[0]
    return world_center(o)


def _cam_loc(ctx):
    cam = ctx.camera
    return Vector(ctx.get(cam.name, "location", list(cam.location)))


def _cam_rot(ctx):
    cam = ctx.camera
    return ctx.get(cam.name, "rotation_euler", [math.degrees(v) for v in cam.rotation_euler])


def _key_camera_hold(cam, ctx, frame, loc, easing):
    """Start-frame key: move to *loc* but keep the current rotation (no re-aim),
    because Blender holds the first keyframe all the way back to frame 1."""
    rot = _cam_rot(ctx)
    key_transform(cam, "location", frame, list(loc), easing)
    key_transform(cam, "rotation_euler", frame, rot, easing)
    ctx.set(cam.name, "location", list(loc))
    ctx.set(cam.name, "rotation_euler", rot)


def _key_camera(cam, ctx, frame, loc, target, easing):
    key_transform(cam, "location", frame, list(loc), easing)
    if target is not None:
        prev = [math.radians(v) for v in _cam_rot(ctx)]
        rot = [math.degrees(a) for a in look_at_euler(loc, target, prev)]
        key_transform(cam, "rotation_euler", frame, rot, easing)
        ctx.set(cam.name, "rotation_euler", rot)
    ctx.set(cam.name, "location", list(loc))


def _half_fov(cam, lens=None):
    """Half FOV across the narrower image side (cam.data.angle spans the longer)."""
    res_x = bpy.context.scene.render.resolution_x
    res_y = bpy.context.scene.render.resolution_y
    if lens is None:
        angle = cam.data.angle
    else:
        angle = 2.0 * math.atan(cam.data.sensor_width / (2.0 * lens))
    return math.atan(math.tan(angle / 2.0) * min(res_x, res_y) / max(res_x, res_y))


def apply_camera_move(clip, ctx):
    """``camera_move`` clip: reposition / re-aim / zoom the camera."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    p = clip["params"]
    cur = _cam_loc(ctx)
    center = _focus_center(ctx, p.get("focus"))

    look = p.get("look_at")
    if isinstance(look, (list, tuple)):
        target = Vector(look)
    elif isinstance(look, str):
        target = _focus_center(ctx, look)
    elif p.get("focus"):
        target = center
    else:
        target = None

    if p.get("location") is not None:
        end = Vector(p["location"])
    elif p.get("distance") is not None and p.get("focus"):
        d = cur - center
        if d.length < EPS:
            d = Vector((1, -1, 0.6))
        end = center + d.normalized() * p["distance"]
    else:
        end = cur

    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, end, target, ez)
    if p.get("zoom") is not None:
        _key_lens(cam, ctx, s, _cam_lens(ctx), ez)
        _key_lens(cam, ctx, e, p["zoom"], ez)


def apply_camera_pan(clip, ctx):
    """``camera_pan`` clip: glide to frame *focus*, aimed at it."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    p = clip["params"]
    center = _focus_center(ctx, p.get("focus"))
    cur = _cam_loc(ctx)
    if p.get("location") is not None:
        end = Vector(p["location"])
    elif p.get("distance") is not None:
        d = cur - center
        if d.length < EPS:
            d = Vector((1, -1, 0.6))
        end = center + d.normalized() * p["distance"]
    else:
        end = cur
    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, end, center, ez)


def apply_camera_look_at(clip, ctx):
    """``camera_look_at`` clip: re-aim without moving."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    t = clip["params"]["target"]
    target = Vector(t) if isinstance(t, (list, tuple)) else _focus_center(ctx, t)
    cur = _cam_loc(ctx)
    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, cur, target, ez)


def apply_camera_dolly(clip, ctx):
    """``camera_dolly`` clip: move along the view axis toward/away from *focus*."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    p = clip["params"]
    center = _focus_center(ctx, p.get("focus"))
    cur = _cam_loc(ctx)
    d = cur - center
    if d.length < EPS:
        d = Vector((1, -1, 0.6))
    end = cur - d.normalized() * p["distance"]  # +distance = move toward target
    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, end, center, ez)


def apply_camera_zoom(clip, ctx):
    """``camera_zoom`` clip: key the focal length."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _key_lens(cam, ctx, s, _cam_lens(ctx), ez)
    _key_lens(cam, ctx, e, clip["params"]["focal_length"], ez)


def _view_dir(ctx):
    """Current camera forward direction, from the tracked rotation in ctx.state."""
    rot = [math.radians(v) for v in _cam_rot(ctx)]
    d = Euler(rot, "XYZ").to_matrix() @ Vector((0, 0, -1))
    return d.normalized() if d.length > EPS else Vector((-1, 1, -0.6)).normalized()


def _frustum_halves(cam, lens):
    """Half-extent of the frame at unit depth (x, y), honouring sensor_width,
    lens and the render aspect ratio (sensor_width spans the longer side)."""
    r = bpy.context.scene.render
    aspect = r.resolution_x / max(r.resolution_y, 1)
    half_long = cam.data.sensor_width / (2.0 * lens)
    return (half_long, half_long / aspect) if aspect >= 1.0 else (half_long * aspect, half_long)


def _project_fit(cam, lens, fwd, meshes, margin):
    """Frustum fit: place the camera along view direction *fwd* so every
    world-space bounding-box corner of *meshes* projects inside +-(1/margin)
    of the frame (real lens, sensor_width and render aspect) and lies in
    front of the camera. The distance is binary-searched over
    [radius*0.5, radius*20]; the camera aims at the centre of the projected
    box, not the 3D centre, so the subject is centred on screen.
    Returns (location, aim point, distance)."""
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector([min(p[i] for p in corners) for i in range(3)])
    hi = Vector([max(p[i] for p in corners) for i in range(3)])
    center = (lo + hi) / 2.0
    radius = max(max((p - center).length for p in corners), 0.1)
    fwd = Vector(fwd).normalized()
    hx, hy = _frustum_halves(cam, lens)
    limit = 1.0 / max(margin, 1e-3)

    def project(loc, aim):
        rot = Euler(look_at_euler(loc, aim), "XYZ").to_matrix()
        inv = rot.inverted()
        pts = []
        for p in corners:
            q = inv @ (p - loc)
            depth = -q.z
            if depth <= EPS:
                return None
            pts.append((q.x / depth / hx, q.y / depth / hy))
        return pts

    def attempt(dist):
        loc = center - fwd * dist
        pts = project(loc, center)
        if pts is None:
            return False, loc, center
        # aim at the middle of the projected box rather than the 3D centre
        cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2.0
        cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2.0
        rot = Euler(look_at_euler(loc, center), "XYZ").to_matrix()
        aim = loc + rot @ Vector((cx * hx * dist, cy * hy * dist, -dist))
        pts = project(loc, aim)
        ok = pts is not None and all(abs(u) <= limit and abs(v) <= limit for u, v in pts)
        return ok, loc, aim

    lo_d, hi_d = radius * 0.5, radius * 20.0
    for _ in range(30):
        mid = (lo_d + hi_d) / 2.0
        if attempt(mid)[0]:
            hi_d = mid
        else:
            lo_d = mid
    _, loc, aim = attempt(hi_d)
    return loc, aim, hi_d


def _helper_count():
    return sum(1 for o in bpy.data.objects if o.type == "MESH" and o.get("axis_helper"))


def apply_camera_focus(clip, ctx):
    """``camera_focus`` clip: frustum-fit the camera to one object."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    p = clip["params"]
    target = ctx.objmap.get(p.get("focus"))
    if not target:
        return
    meshes = [o for o in mesh_descendants(target) if not o.get("axis_helper")]
    if not meshes:
        return
    cur = _cam_loc(ctx)
    end, aim, _dist = _project_fit(cam, _cam_lens(ctx), _view_dir(ctx), meshes, p["margin"])
    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, end, aim, ez)


def apply_camera_autoframe(clip, ctx):
    """``camera_autoframe`` clip: frustum-fit the targets (default: every subject, never helpers)."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    _eval_at(e)  # fit the final framing
    names = clip["params"].get("targets")
    if names:
        objs = []
        for n in names:
            r = ctx.objmap.get(n)
            if r:
                objs += mesh_descendants(r)
    else:
        # no targets: only the subjects (descendants of the spec's roots)
        objs = []
        for n in ctx.roots:
            r = ctx.objmap.get(n)
            if r:
                objs += mesh_descendants(r)
    seen = set()
    meshes = []
    for o in objs:
        if o.type == "MESH" and not o.get("axis_helper") and o.name not in seen:
            seen.add(o.name)
            meshes.append(o)
    if not meshes:
        return
    cur = _cam_loc(ctx)
    end, aim, dist = _project_fit(cam, _cam_lens(ctx), _view_dir(ctx), meshes, clip["params"]["margin"])
    log("info", f"autoframe: targets={len(meshes)} meshes, dist={dist:.3f}, helpers_excluded={_helper_count()}")
    _key_camera_hold(cam, ctx, s, cur, ez)
    _key_camera(cam, ctx, e, end, aim, ez)


def _key_constant(obj, data_path, frame, value_setter, value):
    value_setter(value)
    obj.keyframe_insert(data_path, frame=frame)
    for fc in _fcurves(obj.animation_data):
        if fc.data_path == data_path:
            for kp in fc.keyframe_points:
                _try_set(kp, "interpolation", "CONSTANT")


def apply_camera_follow(clip, ctx):
    """Track *focus* with a Track-To constraint, only during the clip: its
    influence is keyed 1 on [start, end] and 0 elsewhere, and the final aim is
    baked into the rotation keys so later camera clips continue smoothly."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    p = clip["params"]
    target = ctx.objmap.get(p.get("focus"))
    if not target:
        log("warn", f"follow: target '{p.get('focus')}' not found; skipping")
        return
    con = cam.constraints.new("TRACK_TO")
    con.name = f"axis_follow_{s}_{e}"
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    dp = f'constraints["{con.name}"].influence'

    def set_influence(v):
        con.influence = v

    if s > 1:
        _key_constant(cam, dp, s - 1, set_influence, 0.0)
    _key_constant(cam, dp, s, set_influence, 1.0)
    _key_constant(cam, dp, e, set_influence, 1.0)
    _key_constant(cam, dp, e + 1, set_influence, 0.0)

    cur = _cam_loc(ctx)
    end = cur
    if p.get("distance") is not None:
        _eval_at(s)
        center = world_center(target)
        d = cur - center
        if d.length < EPS:
            d = Vector((1, -1, 0.6))
        _eval_at(e)
        end = world_center(target) + d.normalized() * p["distance"]
    _key_camera_hold(cam, ctx, s, cur, ez)
    _eval_at(e)
    # bake the aim at the end so the hand-off to keyed rotation is seamless
    _key_camera(cam, ctx, e, end, world_center(target), ez)


def apply_camera_spline(clip, ctx):
    """``camera_spline`` clip: key samples along a Catmull-Rom path."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    p = clip["params"]
    pts = [Vector(pt) for pt in p["points"]]
    if len(pts) < 2:
        return
    n = max(int(p.get("samples", 64)), 2)
    span = max(e - s, 1)
    for k in range(n + 1):
        t = k / n
        pos = catmull_rom(pts, t)
        frame = s + int(round(span * k / n))
        if p.get("focus"):
            _eval_at(frame)  # focus may be animated
            target = _focus_center(ctx, p.get("focus"))
        else:
            target = catmull_rom(pts, min(1.0, t + 1.0 / n))
        if k == 0:
            _key_camera_hold(cam, ctx, frame, pos, ez)
        else:
            _key_camera(cam, ctx, frame, pos, target, ez)


def apply_camera_orbit(clip, ctx):
    """``camera_orbit`` clip: key samples on a horizontal circle around *focus*."""
    cam = ctx.camera
    s, e, ez = clip["start_frame"], clip["end_frame"], clip["easing"]
    p = clip["params"]
    _eval_at(s)
    center = _focus_center(ctx, p.get("focus"))
    cur = _cam_loc(ctx)
    rel = cur - center
    radius = p.get("radius") or max(math.hypot(rel.x, rel.y), 0.1)
    height = p.get("height") if p.get("height") is not None else rel.z
    a0 = math.atan2(rel.y, rel.x)
    n = max(int(p.get("samples", 48)), 2)
    span = max(e - s, 1)
    for k in range(n + 1):
        theta = a0 + math.radians(p["degrees"]) * (k / n)
        frame = s + int(round(span * k / n))
        if p.get("focus"):
            _eval_at(frame)  # focus may be animated
            center = _focus_center(ctx, p.get("focus"))
        pos = center + Vector((radius * math.cos(theta), radius * math.sin(theta), height))
        if k == 0:
            _key_camera_hold(cam, ctx, frame, pos, ez)
        else:
            _key_camera(cam, ctx, frame, pos, center, ez)


APPLIERS = {
    "move_to": apply_move_to,
    "move_by": apply_move_by,
    "rotate_to": apply_rotate_to,
    "scale_to": apply_scale_to,
    "fade": apply_fade,
    "explode": apply_explode,
    "disassemble": apply_disassemble,
    "xray": apply_xray,
    "highlight": apply_highlight,
    "wireframe": apply_wireframe,
    "camera_move": apply_camera_move,
    "camera_pan": apply_camera_pan,
    "camera_look_at": apply_camera_look_at,
    "camera_dolly": apply_camera_dolly,
    "camera_zoom": apply_camera_zoom,
    "camera_focus": apply_camera_focus,
    "camera_autoframe": apply_camera_autoframe,
    "camera_follow": apply_camera_follow,
    "camera_spline": apply_camera_spline,
    "camera_orbit": apply_camera_orbit,
}


# ===========================================================================
# asset loading (GLB/GLTF/OBJ/STL/FBX/.blend + procedural fallback)
# ===========================================================================
_PRIMS = ["cube", "cylinder", "ico_sphere", "cone", "torus"]


def get_collection(name):
    """The scene collection called *name*, created and linked if missing."""
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _color_for(name):
    # zlib.crc32, not hash(): str hashes are salted per process
    h = zlib.crc32(name.encode("utf-8"))
    return ((h % 97) / 97.0, (h // 97 % 89) / 89.0, (h // 9701 % 83) / 83.0, 1.0)


def _new_primitive(kind, name, location):
    ops = {
        "cube": lambda: bpy.ops.mesh.primitive_cube_add(size=0.7, location=location),
        "cylinder": lambda: bpy.ops.mesh.primitive_cylinder_add(radius=0.32, depth=0.8, location=location),
        "ico_sphere": lambda: bpy.ops.mesh.primitive_ico_sphere_add(radius=0.4, location=location),
        "cone": lambda: bpy.ops.mesh.primitive_cone_add(radius1=0.4, depth=0.8, location=location),
        "torus": lambda: bpy.ops.mesh.primitive_torus_add(major_radius=0.35, minor_radius=0.13, location=location),
    }
    ops[kind]()
    obj = bpy.context.active_object
    obj.name = name
    node = principled(obj)
    if node:
        node.inputs["Base Color"].default_value = _color_for(name)
        node.inputs["Roughness"].default_value = 0.4
        try:
            node.inputs["Metallic"].default_value = 0.6
        except Exception:
            pass
    return obj


def procedural_assembly(name, comps, transform):
    """Stand-in assembly: an Empty with one coloured primitive per component name."""
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=transform["location"])
    parent = bpy.context.active_object
    parent.name = name
    col = get_collection(f"axis_{name}")
    objmap = {name: parent}
    n = max(len(comps), 1)
    for i, cname in enumerate(comps):
        d = fib_dir(i, n) * 2.2
        child = _new_primitive(_PRIMS[i % len(_PRIMS)], cname, (d.x, d.y, d.z))
        child.parent = parent
        child.matrix_parent_inverse = parent.matrix_world.inverted()
        objmap[cname] = child
    for o in objmap.values():
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    return objmap


def _engine_part(kind, name, location, size, color):
    """One part of the stand-in engine. *size* is (x, y, z) for a box, or
    (radius, length, axis) for a cylinder; the origin stays at the part centre."""
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        shape = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    else:
        radius, length, axis = size
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=radius, depth=length)
        shape = Matrix.Rotation(math.radians(90.0), 4, "Y") if axis == "X" else Matrix.Identity(4)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.transform(shape)
    obj.data.update()
    obj.location = location
    node = principled(obj)
    if node:
        node.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        node.inputs["Metallic"].default_value = 1.0
        node.inputs["Roughness"].default_value = 0.32
    return obj


# Part names of the stand-in engine; mirrored by axis3d.core.bobject.ENGINE_STANDIN_PARTS
ENGINE_PARTS = ("Block", "CylinderHead", "Camshaft", "Crankshaft", "Flywheel",
                "Piston_1", "Piston_2", "Piston_3", "Piston_4")


def engine_assembly(name):
    """Inline-four stand-in used when there is no asset and no declared parts."""
    steel, alloy = (0.56, 0.57, 0.58), (0.77, 0.78, 0.80)
    iron, brass = (0.20, 0.21, 0.23), (0.80, 0.58, 0.25)
    parts = [
        ("box", "Block", (0.0, 0.0, 0.0), (3.3, 1.3, 1.3), iron),
        ("box", "CylinderHead", (0.0, 0.0, 0.88), (3.3, 1.3, 0.42), alloy),
        ("cylinder", "Camshaft", (0.0, 0.0, 1.22), (0.1, 3.5, "X"), steel),
        ("cylinder", "Crankshaft", (0.1, 0.0, -0.92), (0.18, 3.8, "X"), steel),
        ("cylinder", "Flywheel", (2.12, 0.0, -0.92), (0.8, 0.22, "X"), iron),
    ]
    # 1/4 slightly above 2/3; high enough in the block that explode() frees them
    for i, z in enumerate((0.5, 0.42, 0.42, 0.5)):
        parts.append(("cylinder", f"Piston_{i + 1}", (-1.2 + 0.8 * i, 0.0, z), (0.32, 0.6, "Z"), brass))

    bpy.ops.object.empty_add(type="PLAIN_AXES")
    parent = bpy.context.active_object
    parent.name = name
    col = get_collection(f"axis_{name}")
    objmap = {name: parent}
    for kind, pname, location, size, color in parts:
        child = _engine_part(kind, pname, location, size, color)
        child.parent = parent
        objmap[child.name] = child
    for o in objmap.values():
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    return objmap


_ASSET_CACHE = {}  # absolute asset path -> objects of the first import's hierarchy


def _read_asset(path):
    """Import *path* into the current scene; return the new objects."""
    ext = os.path.splitext(path)[1].lower()
    before = set(bpy.data.objects)
    if ext == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None and o.type not in ("CAMERA",):
                bpy.context.scene.collection.objects.link(o)
    elif ext in IMPORTERS:
        _call_first_op(IMPORTERS[ext], filepath=path)
    else:
        raise RuntimeError(f"unsupported asset format '{ext}'")
    new = [o for o in bpy.data.objects if o not in before]
    # an imported camera would fight the Axis camera; drop it
    for o in [o for o in new if o.type == "CAMERA"]:
        new.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
    return new


def _duplicate_hierarchy(objs):
    """Linked duplicates (shared mesh data) of *objs*, parents remapped."""
    copies = {}
    for o in objs:
        c = o.copy()
        copies[o] = c
        bpy.context.scene.collection.objects.link(c)
    for o, c in copies.items():
        if o.parent in copies:
            c.parent = copies[o.parent]
            c.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    return list(copies.values())


def _import_asset(path, name, comps):
    key = os.path.normcase(os.path.abspath(path))
    try:
        cached = [o for o in _ASSET_CACHE.get(key, []) if o.name in bpy.data.objects]
        if cached:
            new = _duplicate_hierarchy(cached)
            log("info", f"reused already imported '{os.path.basename(path)}' for '{name}' (no re-import)")
        else:
            new = _read_asset(path)
    except Exception as exc:
        log("warn", f"import failed for {path}: {exc}")
        return None
    if not new:
        return None
    objmap = {}
    roots = [o for o in new if o.parent is None or o.parent not in new]
    parent = next((o for o in new if o.name == name), None)
    if parent is None:
        if len(roots) == 1:
            parent = roots[0]
            parent.name = name
        else:
            parent = bpy.data.objects.new(name, None)
            bpy.context.scene.collection.objects.link(parent)
            for r in roots:
                r.parent = parent
                r.matrix_parent_inverse = parent.matrix_world.inverted()
            new.append(parent)
    objmap[name] = parent
    for o in new:
        objmap.setdefault(o.name, o)
    for c in comps:
        match = next((o for o in new if o.name == c), None)
        if match:
            objmap[c] = match
    col = get_collection(f"axis_{name}")
    for o in new:
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        col.objects.link(o)
    _ASSET_CACHE.setdefault(key, [parent] + descendants(parent))
    return objmap


def load_object(spec):
    """Import (or build) one spec object; returns name -> object for it and its parts."""
    name, src, comps = spec["name"], spec.get("source"), spec.get("components") or []
    transform = {
        "location": spec.get("location", [0, 0, 0]),
        "rotation": spec.get("rotation", [0, 0, 0]),
        "scale": spec.get("scale", [1, 1, 1]),
    }
    objmap = None
    imported = False
    if src and os.path.exists(src):
        objmap = _import_asset(src, name, comps)
        imported = bool(objmap)
        if not objmap:
            log("warn", f"asset '{src}' produced no objects; using procedural fallback")
    elif src:
        log("warn", f"asset '{src}' not found; using procedural fallback")
    if not objmap:
        if not comps and not (src and os.path.exists(src)):
            objmap = engine_assembly(name)
        else:
            objmap = procedural_assembly(name, comps, transform)

    parent = objmap[name]
    parent.location = transform["location"]
    parent.rotation_euler = [math.radians(v) for v in transform["rotation"]]
    parent.scale = transform["scale"]
    # normalize: None = default (on unless an explicit scale was given),
    # True = always (explicit scale multiplies the normalized size), False = never
    normalize = spec.get("normalize")
    explicit_scale = list(transform["scale"]) != [1, 1, 1]
    if imported and (normalize is True or (normalize is None and not explicit_scale)):
        parent.scale = (1.0, 1.0, 1.0)
        _normalize_asset(parent, transform["location"])
        if explicit_scale:  # normalize=True + scale: scale the normalized asset about its centre
            k = [float(v) for v in transform["scale"]]
            loc = Vector(transform["location"])
            pivot = parent.location.copy()
            parent.scale = [parent.scale[i] * k[i] for i in range(3)]
            parent.location = [loc[i] + (pivot[i] - loc[i]) * k[i] for i in range(3)]
            bpy.context.view_layer.update()
    elif imported:
        log("info", f"asset '{name}' kept at its own size (normalize={normalize}, scale={transform['scale']})")
    return objmap


ASSET_RADIUS = 2.2
NORMALIZED = []  # (name, original radius, scale factor) per normalized asset


def _normalize_asset(parent, location):
    """Scale/offset an imported asset so its bounding sphere is centred on
    *location* (the origin by default) with radius ASSET_RADIUS."""
    bpy.context.view_layer.update()  # world matrices must be current
    meshes = mesh_descendants(parent)
    if not meshes:
        return
    center, radius = _box_sphere(meshes)
    if radius < EPS:
        return
    k = ASSET_RADIUS / radius
    loc = Vector(location)
    parent.scale = [v * k for v in parent.scale]
    parent.location = loc - (center - loc) * k
    bpy.context.view_layer.update()
    NORMALIZED.append((parent.name, radius, k))
    log("info", f"normalized asset '{parent.name}': radius {radius:.3f} -> {ASSET_RADIUS} (x{k:.4f})")


# ===========================================================================
# lights & camera
# ===========================================================================
def build_light(spec):
    """Create a light object from its spec."""
    ltype = spec.get("light_type", "AREA").upper()
    data = bpy.data.lights.new(spec["name"], type=ltype)
    data.energy = spec.get("energy", 1000.0)
    data.color = spec.get("color", [1, 1, 1])
    if ltype == "AREA" and hasattr(data, "size"):
        data.size = spec.get("size", 5.0)
    elif ltype == "SUN" and hasattr(data, "angle"):
        data.angle = math.radians(2.0)
    elif ltype in ("POINT", "SPOT") and hasattr(data, "shadow_soft_size"):
        data.shadow_soft_size = spec.get("size", 0.5)
    obj = bpy.data.objects.new(spec["name"], data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = spec.get("location", [0, 0, 5])
    if spec.get("look_at"):
        obj.rotation_euler = look_at_euler(obj.location, spec["look_at"])
    return obj


def auto_illuminate():
    """Add a three-light rig sized to the scene (used when no lights are given)."""
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    center, radius = bounding_sphere(objs) if objs else (Vector((0, 0, 0)), 3.0)
    d = max(radius * 2.5, 4.0)
    for nm, off, energy, size in (
        ("AutoKey", Vector((d, -d, d)), 1400, 6),
        ("AutoFill", Vector((-d, -d * 0.5, d * 0.6)), 500, 8),
        ("AutoRim", Vector((0, d, d)), 900, 4),
    ):
        data = bpy.data.lights.new(nm, type="AREA")
        data.energy = energy
        if hasattr(data, "size"):
            data.size = size
        obj = bpy.data.objects.new(nm, data)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = center + off
        obj.rotation_euler = look_at_euler(obj.location, center)


def build_camera(spec):
    """Create the scene camera from its spec."""
    cam_data = bpy.data.cameras.new(spec["name"])
    cam_data.lens = spec.get("focal_length", 50.0)
    cam = bpy.data.objects.new(spec["name"], cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = spec.get("location", [8, -8, 5])
    if spec.get("look_at"):
        cam.rotation_euler = look_at_euler(cam.location, spec["look_at"])
    bpy.context.scene.camera = cam
    return cam


# ===========================================================================
# part-name resolution
# ===========================================================================
def _natural_key(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name.lower())]


def _find_part(roots, query):
    """Case-insensitive substring lookup; exact names and meshes win."""
    q = query.lower()
    hits = [o for r in roots for o in descendants(r) if q in o.name.lower()]
    if not hits:
        hits = [r for r in roots if q in r.name.lower()]
    if not hits:
        return None
    return min(hits, key=lambda o: (o.name.lower() != q, o.type != "MESH", _natural_key(o.name)))


def resolve_names(clips, objmap, root_names):
    """Rewrite part() handles, and names that match no object exactly, into the
    names of the discovered objects."""
    roots = [objmap[n] for n in root_names if n in objmap]

    def one(name):
        if not isinstance(name, str) or name in objmap:
            return name
        base, *queries = name.split(PART_SEP)
        if queries:
            found = objmap.get(base) or _find_part(roots, base)
            for query in queries:
                found = _find_part([found], query) if found else None
        else:
            found = _find_part(roots, name)
        if found is None:
            pool = sorted({o.name for r in roots for o in [r, *descendants(r)]})
            query = (queries[-1] if queries else name)
            close = difflib.get_close_matches(query, pool, n=3, cutoff=0.5) or \
                difflib.get_close_matches(query.lower(), [p.lower() for p in pool], n=3, cutoff=0.5)
            hint = f"; did you mean {', '.join(repr(c) for c in close)}?" if close else ""
            log("warn", f"no part matches '{name.replace(PART_SEP, ' / ')}'{hint} (run 'axis inspect <asset>' to list parts)")
            return name
        objmap.setdefault(found.name, found)
        return found.name

    for clip in clips:
        clip["target"] = one(clip["target"])
        params = clip["params"]
        for key in ("focus", "look_at", "target", "targets", "components", "order"):
            value = params.get(key)
            if isinstance(value, str):
                params[key] = one(value)
            elif isinstance(value, list):
                names = [one(v) for v in value]
                if key == "focus":
                    # xray/highlight/wireframe match meshes: expand group nodes
                    names = [
                        m for n in names
                        for m in ([o.name for o in mesh_descendants(objmap[n])] or [n]
                                  if n in objmap else [n])
                    ]
                params[key] = names


# ===========================================================================
# opening frame & studio
# ===========================================================================
def _box_sphere(objs):
    """Sphere around the combined bounding box, centred on the box."""
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    center = (lo + hi) / 2.0
    return center, max(max((p - center).length for p in pts), 0.1)


def subject_meshes(objmap, root_names):
    """Meshes under the spec's object roots, minus helper geometry."""
    out, seen = [], set()
    for name in root_names:
        root = objmap.get(name)
        if root is None:
            continue
        for o in mesh_descendants(root):
            if o.name not in seen and not o.get("axis_helper"):
                seen.add(o.name)
                out.append(o)
    return out


def auto_frame_camera(cam, meshes, margin=1.15):
    """Initial framing: frustum-fit the subjects along the camera's current
    view direction (its default location -> look_at)."""
    if not meshes:
        return None
    bpy.context.view_layer.update()
    fwd = cam.matrix_world.to_3x3() @ Vector((0, 0, -1))
    loc, aim, dist = _project_fit(cam, cam.data.lens, fwd, meshes, margin)
    cam.location = loc
    cam.rotation_euler = look_at_euler(loc, aim)
    bpy.context.view_layer.update()
    log("info", f"initial auto-frame: {len(meshes)} meshes, dist={dist:.3f}")
    return loc


def soften_shadows():
    """Larger emitters give wider penumbrae (light power is unchanged)."""
    for obj in bpy.data.objects:
        if obj.type != "LIGHT":
            continue
        data = obj.data
        if data.type == "AREA":
            data.size *= 1.8
        elif data.type == "SUN":
            data.angle = math.radians(12.0)
        else:
            data.shadow_soft_size = max(data.shadow_soft_size, 1.0)
    eevee = bpy.context.scene.eevee
    for attr in ("use_shadows", "use_soft_shadows"):
        try:
            setattr(eevee, attr, True)
        except Exception:
            pass


def _keep_lights_above(floor_z):
    """An area light that reaches through the floor cuts a hard edge across it;
    shrink any that would (power is unchanged)."""
    for obj in bpy.data.objects:
        if obj.type != "LIGHT" or obj.data.type != "AREA" or obj.location.z <= floor_z:
            continue
        axes = obj.rotation_euler.to_matrix()
        reach = abs(axes[2][0]) + abs(axes[2][1])  # height covered per half size
        if reach > EPS:
            obj.data.size = min(obj.data.size, 1.5 * (obj.location.z - floor_z) / reach)


def build_floor(studio, last_frame, transparent_film, key_frames=()):
    """Ground plane just under the lowest mesh point. It is keyed to sink along
    with exploded or disassembled parts, so they never pass through it.

    Objects only change direction at clip boundaries (two keys per move), so
    the lowest point is sampled there, not on every frame."""
    scene = bpy.context.scene
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.get("axis_helper")]
    if not meshes:
        return
    frames = sorted({1, last_frame, *(f for f in key_frames if 1 <= f <= last_frame)})
    lows, radius = [], 1.0
    for frame in frames:
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        lows.append(min((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box))
        radius = max(radius, _box_sphere(meshes)[1])
    _keep_lights_above(max(lows) - 0.02)
    bpy.ops.mesh.primitive_plane_add(size=max(radius * 40.0, 100.0))
    floor = bpy.context.active_object
    floor.name = "axis_floor"
    floor["axis_helper"] = True
    floor.data.materials.append(MATLIB.floor(studio["floor_color"], studio["roughness"]))
    for i, frame in enumerate(frames):
        # include both neighbours so the floor stays below between samples
        floor.location.z = min(lows[max(i - 1, 0):i + 2]) - 0.02
        floor.keyframe_insert("location", index=2, frame=frame)
    if transparent_film:
        # keep only the shadows for compositing
        try:
            floor.is_shadow_catcher = True
        except Exception:
            pass


# ===========================================================================
# main
# ===========================================================================
def parse_args(argv):
    """Parse the runner's arguments (everything after Blender's ``--``)."""
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(prog="runner.py")
    p.add_argument("--spec", help="scene spec JSON written by the bridge")
    p.add_argument("--frame", type=int, default=None, help="render only this frame as a still")
    p.add_argument("--inspect", metavar="ASSET", help="print an asset's object hierarchy instead of rendering")
    p.add_argument("--out", metavar="JSON", help="with --inspect: write the hierarchy here")
    args = p.parse_args(argv)
    if not args.spec and not args.inspect:
        p.error("one of --spec or --inspect is required")
    return args


def inspect_asset(path, out_path=None):
    """Import *path* and report every object: name, type, parent, depth."""
    clear_scene()
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise RuntimeError(f"asset not found: {path}")
    new = _read_asset(path)
    rows = []

    def walk(o, depth):
        rows.append({"name": o.name, "type": o.type,
                     "parent": o.parent.name if o.parent else None, "depth": depth})
        for c in sorted(o.children, key=lambda c: _natural_key(c.name)):
            if c in new_set:
                walk(c, depth + 1)

    new_set = set(new)
    for root in sorted((o for o in new if o.parent not in new_set), key=lambda o: _natural_key(o.name)):
        walk(root, 0)
    data = {"source": path, "objects": rows}
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
    for r in rows:
        print(f"[axis][inspect] {'  ' * r['depth']}{r['name']} ({r['type']})", flush=True)
    log("info", f"inspected {len(rows)} objects in {path}")
    return data


def run(spec, still_frame, spec_path):
    """Build the scene from *spec*, key every clip, and render."""
    still = still_frame is not None
    clear_scene()
    apply_world(spec.get("world", {}))
    mux_job = apply_render(spec["render"], still)

    objmap = {}
    for obj_spec in spec.get("objects", []):
        try:
            objmap.update(load_object(obj_spec))
        except Exception as exc:
            log("error", f"failed to load object '{obj_spec.get('name')}': {exc}")

    for light_spec in spec.get("lights", []):
        try:
            build_light(light_spec)
        except Exception as exc:
            log("warn", f"failed to build light: {exc}")

    if spec.get("world", {}).get("auto_illuminate"):
        auto_illuminate()
    if spec["render"].get("soft_shadows"):
        soften_shadows()

    camera = build_camera(spec["camera"])
    objmap[spec["camera"]["name"]] = camera

    clips = sorted(spec["timeline"]["clips"], key=lambda c: c["start_frame"])
    root_names = [o.get("name") for o in spec.get("objects", [])]
    resolve_names(clips, objmap, root_names)
    framed = None
    if spec["camera"].get("auto_frame", True):
        try:
            framed = auto_frame_camera(camera, subject_meshes(objmap, root_names))
        except Exception as exc:
            log("warn", f"could not auto-frame the opening shot: {exc}")
    else:
        log("info", "camera placed explicitly; initial auto-framing is off")

    all_meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    sphere_c, sphere_r = _box_sphere(all_meshes) if all_meshes else (Vector((0, 0, 0)), 3.0)
    camera.data.clip_start = 0.01
    camera.data.clip_end = max(1000.0, sphere_r * 50.0)
    log("info", f"bounding sphere: center={tuple(round(v, 3) for v in sphere_c)} radius={sphere_r:.3f}")
    log("info", f"camera location: {tuple(round(v, 3) for v in camera.location)} (auto_frame={framed is not None})")
    log("info", f"asset normalization applied: {bool(NORMALIZED)}")

    ctx = Ctx(objmap, camera)
    ctx.roots = root_names

    def apply_clip(clip):
        applier = APPLIERS.get(clip["type"])
        if applier is None:
            log("error", f"clip '{clip['type']}' on '{clip.get('target')}' skipped: unknown clip type")
            return
        try:
            # bring matrix_world up to date with the keys inserted so far
            bpy.context.scene.frame_set(clip["start_frame"])
            bpy.context.view_layer.update()
        except Exception as exc:
            log("warn", f"scene update before '{clip['type']}' failed: {exc}")
        try:
            applier(clip, ctx)
        except Exception as exc:
            log("error", f"clip '{clip['type']}' on '{clip.get('target')}' "
                         f"(frames {clip.get('start_frame')}-{clip.get('end_frame')}) failed: "
                         f"{type(exc).__name__}: {exc}")
            traceback.print_exc()

    # Pass 1: object clips. Pass 2: camera clips, which never change object
    # transforms and so see the fully keyed object animation.
    object_clips = [c for c in clips if not c["type"].startswith("camera_")]
    camera_clips = [c for c in clips if c["type"].startswith("camera_")]
    for clip in object_clips:
        apply_clip(clip)
    # camera channels live in ctx.state; seed them from the un-animated camera
    bpy.context.scene.frame_set(1)
    ctx.set(camera.name, "location", list(camera.location))
    ctx.set(camera.name, "rotation_euler", [math.degrees(v) for v in camera.rotation_euler])
    ctx.set(camera.name, "lens", camera.data.lens)
    for clip in camera_clips:
        apply_clip(clip)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = max(spec["timeline"].get("duration_frames", 1), 1)

    studio = spec.get("studio")
    if studio and studio.get("floor"):
        try:
            bounds = {f for c in object_clips for f in (c["start_frame"], c["end_frame"])}
            build_floor(studio, scene.frame_end, scene.render.film_transparent, bounds)
        except Exception as exc:
            log("warn", f"failed to build studio floor: {exc}")

    if not still:
        fs, fe = spec["render"].get("frame_start"), spec["render"].get("frame_end")
        if fs is not None and fe is not None:
            fs, fe = max(int(fs), scene.frame_start), min(int(fe), scene.frame_end)
            if fs <= fe:
                scene.frame_start, scene.frame_end = fs, fe
                log("info", f"rendering frame range {fs}-{fe}")
            else:
                log("warn", "frame range is outside the timeline; rendering everything")
    if still:
        scene.frame_set(still_frame)
        bpy.ops.render.render(write_still=True)
    else:
        bpy.ops.render.render(animation=True)

    if mux_job is not None:
        mux_job["frame_start"], mux_job["frame_end"] = scene.frame_start, scene.frame_end
        # <spec stem>.mux.json: unique per spec, so concurrent renders never share a job file
        job_path = os.path.splitext(os.path.abspath(spec_path))[0] + ".mux.json"
        with open(job_path, "w", encoding="utf-8") as fh:
            json.dump(mux_job, fh, ensure_ascii=False)
        log("info", f"frames written to {mux_job['frames_dir']}; mux job -> {job_path}")
    else:
        log("info", f"render complete: {scene.render.filepath}")


def main():
    """Runner entry point (inside Blender)."""
    _install_warning_hook()
    args = parse_args(sys.argv)
    log("info", f"Blender {bpy.app.version_string}")
    if args.inspect:
        inspect_asset(args.inspect, args.out)
        return
    with open(args.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    run(spec, args.frame, args.spec)


__all__ = ["APPLIERS", "EASINGS", "IMPORTERS", "ENGINE_PARTS", "run", "main", "inspect_asset", "parse_args"]


if __name__ == "__main__":
    if bpy is None:
        print("runner.py must be executed inside Blender (bpy unavailable).", file=sys.stderr)
        sys.exit(1)
    main()
