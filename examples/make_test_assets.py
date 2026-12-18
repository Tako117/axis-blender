"""Generate tiny test assets with Blender itself (nothing is downloaded).

Expected output: examples/assets/gizmo.{glb,gltf,obj,stl,fbx,blend} — a small
"Gizmo" hierarchy (Base box, Shaft cylinder, Cap sphere, Ring torus) with
coloured materials, exported to every format Axis can load.

Run inside Blender:
    blender --background --factory-startup --python examples/make_test_assets.py -- [OUT_DIR]
or let examples/08_assets.py call it for you.
"""
from __future__ import annotations

import os
import sys

import bpy


def out_dir() -> str:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(argv[0]) if argv else os.path.join(here, "assets")


def material(name: str, rgb: tuple[float, float, float]):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:  # Blender < 5 needs use_nodes
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.4
    return mat


def build():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    root = bpy.data.objects.new("Gizmo", None)
    bpy.context.scene.collection.objects.link(root)
    parts = [
        ("Base", lambda: bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.25), scale=(1.6, 1.0, 0.5)),
         (0.25, 0.27, 0.30)),
        ("Shaft", lambda: bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=1.4, location=(0, 0, 1.2)),
         (0.75, 0.76, 0.78)),
        ("Cap", lambda: bpy.ops.mesh.primitive_uv_sphere_add(radius=0.32, location=(0, 0, 2.0)),
         (0.85, 0.45, 0.15)),
        ("Ring", lambda: bpy.ops.mesh.primitive_torus_add(major_radius=0.45, minor_radius=0.08, location=(0, 0, 1.0)),
         (0.15, 0.55, 0.85)),
    ]
    for name, make, rgb in parts:
        make()
        o = bpy.context.active_object
        o.name = name
        o.data.name = name
        o.data.materials.append(material(f"{name}_mat", rgb))
        o.parent = root
    return root


def select_all():
    for o in bpy.data.objects:
        o.select_set(True)


def export(folder: str) -> None:
    os.makedirs(folder, exist_ok=True)
    base = os.path.join(folder, "gizmo")
    select_all()
    bpy.ops.export_scene.gltf(filepath=base + ".glb", export_format="GLB")
    bpy.ops.export_scene.gltf(filepath=base + ".gltf", export_format="GLTF_SEPARATE")
    bpy.ops.wm.obj_export(filepath=base + ".obj")
    if hasattr(bpy.ops.wm, "stl_export"):
        bpy.ops.wm.stl_export(filepath=base + ".stl")
    else:  # pragma: no cover - Blender < 4.1
        bpy.ops.export_mesh.stl(filepath=base + ".stl")
    bpy.ops.export_scene.fbx(filepath=base + ".fbx")
    bpy.ops.wm.save_as_mainfile(filepath=base + ".blend", copy=True)
    for ext in ("glb", "gltf", "obj", "stl", "fbx", "blend"):
        path = f"{base}.{ext}"
        print(f"[assets] {'ok ' if os.path.exists(path) else 'MISSING'} {path}")


if __name__ == "__main__":
    build()
    export(out_dir())
