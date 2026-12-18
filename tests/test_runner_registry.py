"""The in-Blender runner, imported without bpy, must agree with the authoring side."""
from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
from pathlib import Path

import axis3d
import axis3d.animation as animation_pkg
from axis3d.animation.base import Animation
from axis3d.core import easing
from axis3d.core.bobject import ENGINE_STANDIN_PARTS, PART_SEP, SUPPORTED_FORMATS
from axis3d.rendering import runner


def all_animation_classes() -> set[type[Animation]]:
    out: set[type[Animation]] = set()
    for mod in pkgutil.iter_modules(animation_pkg.__path__, "axis3d.animation."):
        m = importlib.import_module(mod.name)
        for _, obj in inspect.getmembers(m, inspect.isclass):
            if issubclass(obj, Animation) and obj.clip_type:
                out.add(obj)
    return out


def test_runner_imports_without_bpy():
    assert runner.bpy is None


def test_every_clip_type_has_an_applier():
    produced = {cls.clip_type for cls in all_animation_classes()}
    assert produced, "no animation classes found"
    assert produced <= set(runner.APPLIERS), produced - set(runner.APPLIERS)


def test_no_orphan_appliers():
    produced = {cls.clip_type for cls in all_animation_classes()}
    assert set(runner.APPLIERS) <= produced, set(runner.APPLIERS) - produced


def test_easing_tables_in_sync():
    assert runner.EASINGS == easing.EASINGS


def test_engine_parts_in_sync():
    assert tuple(runner.ENGINE_PARTS) == tuple(ENGINE_STANDIN_PARTS)


def test_part_separator_in_sync():
    assert runner.PART_SEP == PART_SEP


def test_importers_cover_formats():
    assert set(runner.IMPORTERS) | {".blend"} == set(SUPPORTED_FORMATS)


def test_runner_parse_args():
    a = runner.parse_args(["blender", "--background", "--", "--spec", "s.json", "--frame", "3"])
    assert a.spec == "s.json" and a.frame == 3
    b = runner.parse_args(["blender", "--", "--inspect", "x.glb", "--out", "o.json"])
    assert b.inspect == "x.glb" and b.out == "o.json"


def test_runner_is_stdlib_only_outside_blender():
    """runner.py runs on Blender's Python: it may not import axis3d or third-party packages."""
    tree = ast.parse(Path(runner.__file__).read_text(encoding="utf-8"))
    allowed_third_party = {"bpy", "mathutils", "bpy_extras"}
    import sys

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [n.name.split(".")[0] for n in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "runner.py must not use relative imports"
            names = [(node.module or "").split(".")[0]]
        else:
            continue
        for name in names:
            assert name in allowed_third_party or name in sys.stdlib_module_names, name


def test_public_all_resolves():
    for name in axis3d.__all__:
        assert hasattr(axis3d, name), name
    assert axis3d.__version__ == "0.3.0"
