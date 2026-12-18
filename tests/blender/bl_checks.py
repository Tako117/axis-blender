"""In-Blender assertions for the runner (no rendering).

Run directly with any Blender (4.2 LTS or newer):

    blender --background --factory-startup --python tests/blender/bl_checks.py

or through pytest with AXIS_BLENDER set (tests/blender/test_blender.py).
Exits non-zero if any check fails. Prints one PASS/FAIL line per check.
"""
from __future__ import annotations

import math
import os
import sys
import traceback
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "axis3d", "rendering"))

import bpy
import runner as R
from mathutils import Vector

RESULTS: list[tuple[str, bool, str]] = []
DEPRECATIONS: list[str] = []


def _on_warning(message, category, filename, lineno, file=None, line=None):
    if issubclass(category, DeprecationWarning):
        DEPRECATIONS.append(f"{message} ({os.path.basename(filename)}:{lineno})")


warnings.simplefilter("always")
warnings.showwarning = _on_warning


def check(name):
    def deco(fn):
        try:
            R.clear_scene()
            R._SINGLE_USER.clear()
            fn()
            RESULTS.append((name, True, ""))
        except Exception as exc:
            RESULTS.append((name, False, f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"))
        return fn
    return deco


def close(a, b, tol=1e-3):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def scaled_assembly():
    """Empty root scaled x3 and rotated 90 deg about Z, with two cube children."""
    root = bpy.data.objects.new("Root", None)
    bpy.context.scene.collection.objects.link(root)
    root.scale = (3.0, 3.0, 3.0)
    root.rotation_euler = (0.0, 0.0, math.radians(90.0))
    kids = []
    shared = bpy.data.materials.new("shared")
    for i, x in enumerate((-1.0, 1.0)):
        bpy.ops.mesh.primitive_cube_add(size=0.5)
        c = bpy.context.active_object
        c.name = f"Kid{i}"
        c.data.materials.append(shared)
        c.parent = root
        c.location = (x, 0.0, 0.0)
        kids.append(c)
    bpy.context.view_layer.update()
    return root, kids, shared


def ctx_for(objs, cam=None):
    objmap = {o.name: o for o in objs}
    ctx = R.Ctx(objmap, cam)
    return ctx


def world_at(obj, frame):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    return obj.matrix_world.translation.copy()


@check("move_by on a component under a scaled+rotated parent moves by the world offset")
def _():
    root, kids, _ = scaled_assembly()
    ctx = ctx_for([root] + kids)
    before = world_at(kids[0], 1)
    R.apply_move_by({"type": "move_by", "target": "Kid0", "start_frame": 1, "end_frame": 10,
                     "params": {"offset": [0.0, 0.0, 2.0]}, "easing": "linear"}, ctx)
    after = world_at(kids[0], 10)
    d = after - before
    assert close(d, (0.0, 0.0, 2.0)), f"world delta {tuple(d)} != (0, 0, 2)"


@check("explode displaces parts in world space by (factor-1) x centroid offset")
def _():
    root, kids, _ = scaled_assembly()
    ctx = ctx_for([root] + kids)
    w0 = [world_at(k, 1) for k in kids]
    centroid = sum((R.world_center(k) for k in kids), Vector()) / len(kids)
    R.apply_explode({"type": "explode", "target": "Root", "start_frame": 1, "end_frame": 20,
                     "params": {"components": [], "factor": 2.0}, "easing": "linear"}, ctx)
    for k, p0 in zip(kids, w0):
        expected = (p0 - centroid) * 1.0
        got = world_at(k, 20) - p0
        assert close(got, expected), f"{k.name}: {tuple(got)} != {tuple(expected)}"


@check("disassemble offsets along world Z under a scaled parent")
def _():
    root, kids, _ = scaled_assembly()
    ctx = ctx_for([root] + kids)
    w0 = [world_at(k, 1) for k in kids]
    R.apply_disassemble({"type": "disassemble", "target": "Root", "start_frame": 1, "end_frame": 20,
                         "params": {"components": [], "order": [], "axis": "Z", "spacing": 1.0,
                                    "sequential": False, "stagger": 0.0}, "easing": "linear"}, ctx)
    deltas = sorted(round((world_at(k, 20) - p0).z, 3) for k, p0 in zip(kids, w0))
    assert deltas == [-0.5, 0.5], f"z deltas {deltas}"
    for k, p0 in zip(kids, w0):
        d = world_at(k, 20) - p0
        assert abs(d.x) < 1e-3 and abs(d.y) < 1e-3, f"{k.name} drifted off-axis: {tuple(d)}"


@check("fade on an Empty root keys every mesh descendant; shared material untouched")
def _():
    root, kids, shared = scaled_assembly()
    ctx = ctx_for([root] + kids)
    R.apply_fade({"type": "fade", "target": "Root", "start_frame": 1, "end_frame": 10,
                  "params": {"from": 0.0, "to": 1.0}, "easing": "linear"}, ctx)
    mats = [k.data.materials[0] for k in kids]
    assert mats[0] != mats[1], "parts still share one material"
    assert shared not in mats, "original shared material is still assigned (would be keyed)"
    assert shared.node_tree is None or shared.node_tree.animation_data is None, "original material got keyed"
    for k in kids:
        nt = k.data.materials[0].node_tree
        fcs = R._fcurves(nt.animation_data)
        assert fcs, f"{k.name}: no alpha F-curve"
        bpy.context.scene.frame_set(1)
        node = R._principled_node(k.data.materials[0])
        assert abs(node.inputs["Alpha"].default_value) < 1e-4, "alpha at start should be 0"


@check("easing is written onto the keys (layered or legacy actions)")
def _():
    root, kids, _ = scaled_assembly()
    ctx = ctx_for([root] + kids)
    R.apply_move_to({"type": "move_to", "target": "Kid1", "start_frame": 1, "end_frame": 30,
                     "params": {"location": [0, 0, 1]}, "easing": "expo_out"}, ctx)
    fcs = [fc for fc in R._fcurves(kids[1].animation_data) if fc.data_path == "location"]
    assert len(fcs) == 3, f"expected 3 location F-curves, got {len(fcs)}"
    for fc in fcs:
        kp = fc.keyframe_points[0]
        assert kp.interpolation == "EXPO" and kp.easing == "EASE_OUT", (kp.interpolation, kp.easing)


def _camera():
    data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (8, -8, 5)
    cam.rotation_euler = R.look_at_euler(cam.location, (0, 0, 0))
    bpy.context.scene.camera = cam
    return cam


def _seed(ctx, cam):
    ctx.set(cam.name, "location", list(cam.location))
    ctx.set(cam.name, "rotation_euler", [math.degrees(v) for v in cam.rotation_euler])
    ctx.set(cam.name, "lens", cam.data.lens)


@check("camera start key holds location and rotation (no re-aim at the start)")
def _():
    root, kids, _ = scaled_assembly()
    cam = _camera()
    ctx = ctx_for([root] + kids + [cam], cam)
    ctx.roots = ["Root"]
    _seed(ctx, cam)
    rot0 = tuple(cam.rotation_euler)
    R.apply_camera_pan({"type": "camera_pan", "target": "Cam", "start_frame": 10, "end_frame": 40,
                        "params": {"focus": "Kid0", "location": None, "distance": 3.0},
                        "easing": "linear"}, ctx)
    bpy.context.scene.frame_set(10)
    assert close(tuple(cam.rotation_euler), rot0), "camera re-aimed at the start key"
    assert close(tuple(cam.location), (8, -8, 5)), "camera moved at the start key"


@check("autoframe excludes axis_helper meshes and fits every corner inside 1/margin")
def _():
    root, kids, _ = scaled_assembly()
    bpy.ops.mesh.primitive_plane_add(size=500)
    floor = bpy.context.active_object
    floor.name = "axis_floor"
    floor["axis_helper"] = True
    floor.parent = root  # even as a descendant it must be ignored
    cam = _camera()
    ctx = ctx_for([root] + kids + [cam], cam)
    ctx.roots = ["Root"]
    _seed(ctx, cam)
    R.apply_camera_autoframe({"type": "camera_autoframe", "target": "Cam", "start_frame": 1,
                              "end_frame": 20, "params": {"targets": None, "margin": 1.1},
                              "easing": "linear"}, ctx)
    bpy.context.scene.frame_set(20)
    bpy.context.view_layer.update()
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    worst = 0.0
    for k in kids:
        for c in k.bound_box:
            p = world_to_camera_view(scene, cam, k.matrix_world @ Vector(c))
            assert p.z > 0, "corner behind the camera"
            worst = max(worst, abs(p.x - 0.5) * 2, abs(p.y - 0.5) * 2)
    assert worst <= 1 / 1.1 + 1e-3, f"corner outside the 1/margin frame: {worst:.3f}"
    assert worst >= 1 / 1.1 - 0.05, f"over-zoomed out: tightest extent {worst:.3f}"


@check("bpy probes: node trees, blended surface, EEVEE/Cycles engine switch, importer ops")
def _():
    m = bpy.data.materials.new("probe")
    assert R._principled_node(m) is not None
    R._set_blended(m)
    w = bpy.data.worlds.new("probeW")
    assert R._ensure_node_tree(w) is not None
    scene = bpy.context.scene
    assert R._set_engine(scene, "EEVEE") == "EEVEE"
    assert R._set_engine(scene, "CYCLES") == "CYCLES"
    for ext, ops in R.IMPORTERS.items():
        assert any(R._op(o) for o in ops), f"no importer for {ext}"


def main() -> int:
    width = max(len(n) for n, _, _ in RESULTS)
    print(f"Blender {bpy.app.version_string}")
    for name, ok, info in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}")
        if not ok:
            print(info)
    if DEPRECATIONS:
        print("FAIL  DeprecationWarnings fired:")
        for d in sorted(set(DEPRECATIONS)):
            print("      " + d)
    else:
        print("PASS  no DeprecationWarning fired")
    failed = sum(1 for _, ok, _ in RESULTS if not ok) + (1 if DEPRECATIONS else 0)
    print(f"{len(RESULTS) + 1 - failed} passed, {failed} failed")
    return 1 if failed else 0


sys.exit(main())
