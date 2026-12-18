"""BObject.load name inference and format handling, parts, Camera and Light."""
from __future__ import annotations

from pathlib import Path

import pytest

from axis3d import SUPPORTED_FORMATS, AssetError, BObject, Camera, Light, ValidationError
from axis3d.core import bobject as bobject_mod
from axis3d.core.bobject import ENGINE_STANDIN_PARTS


@pytest.fixture
def asset(tmp_path: Path):
    def make(name: str) -> Path:
        p = tmp_path / name
        p.write_bytes(b"fake model")
        return p
    return make


@pytest.mark.parametrize("ext", SUPPORTED_FORMATS)
def test_load_infers_name_from_stem(asset, ext):
    p = asset(f"Turbo Engine{ext.upper() if ext == '.glb' else ext}")
    obj = BObject.load(p)
    assert obj.name == "Turbo Engine"
    assert obj.source == str(p)
    assert obj.to_dict()["source"] == str(p)


def test_load_explicit_name_and_transform(asset):
    obj = BObject.load(str(asset("m.obj")), name="Thing", location=(1, 2, 3), rotation=(0, 0, 90), scale=(2, 2, 2))
    d = obj.to_dict()
    assert d["name"] == "Thing" and d["location"] == [1.0, 2.0, 3.0]
    assert d["rotation"] == [0.0, 0.0, 90.0] and d["scale"] == [2.0, 2.0, 2.0]
    assert d["normalize"] is None and d["kind"] == "bobject"


def test_load_normalize_flag(asset):
    assert BObject.load(asset("m.glb"), normalize=False).to_dict()["normalize"] is False
    assert BObject.load(asset("m.glb"), normalize=True).normalize is True
    with pytest.raises(ValidationError):
        BObject.load(asset("m.glb"), normalize="yes")


def test_load_missing_asset_is_clear(tmp_path):
    with pytest.raises(AssetError) as err:
        BObject.load(tmp_path / "missing.glb")
    msg = str(err.value)
    assert "missing.glb" in msg and "Supported formats" in msg and ".fbx" in msg and "fallback=True" in msg


def test_load_missing_with_fallback(tmp_path):
    obj = BObject.load(tmp_path / "missing.glb", components=["A", "B"], fallback=True)
    assert obj.parts() == ["A", "B"]


@pytest.mark.parametrize("bad", ["model.dae", "model", "model.glb.txt"])
def test_load_unsupported_format(bad):
    with pytest.raises(ValidationError, match="Supported formats"):
        BObject.load(bad)


@pytest.mark.parametrize("bad", [None, 42, ""])
def test_load_rejects_non_paths(bad):
    with pytest.raises(ValidationError):
        BObject.load(bad)


def test_constructor_validation():
    with pytest.raises(ValidationError):
        BObject("")
    with pytest.raises(ValidationError, match="list of names"):
        BObject("X", components="AB")
    with pytest.raises(ValidationError):
        BObject("X", components=["A", ""])
    with pytest.raises(ValidationError):
        BObject("X", source=12)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        BObject("X", location=(1, 2))


def test_components_and_handles():
    rig = BObject("Rig", components=["A", "B"])
    assert rig["A"] is rig["A"] and rig["A"].parent is rig and rig["A"].is_component
    assert rig.component("B") is rig["B"]
    assert rig.component_names() == ["A", "B"]
    assert not rig.is_component
    assert rig["A"].root is rig


def test_procedural_parts_and_suggestions():
    rig = BObject("Rig", components=["Piston", "Crank"])
    assert rig.parts() == ["Piston", "Crank"]
    assert rig["Piston"].parts() == ["Piston"]
    with pytest.raises(ValidationError, match="Did you mean 'Piston'"):
        rig["Pistn"]
    with pytest.raises(ValidationError, match="Did you mean 'Crank'"):
        rig.part("crnk")
    assert rig.part("PIST").name == "Rig::part::PIST"
    engine = BObject("Engine")
    assert engine.parts() == list(ENGINE_STANDIN_PARTS)
    assert engine["Block"].name == "Block"
    with pytest.raises(ValidationError, match="Piston"):
        engine.part("pistn")


def test_part_rejects_empty():
    with pytest.raises(ValidationError):
        BObject("Rig").part("")
    with pytest.raises(ValidationError):
        BObject("Rig")[""]


def test_asset_parts_use_inspection_and_cache(asset):
    calls = []

    class FakeBridge:
        def inspect(self, path):
            calls.append(path)
            return {"objects": [
                {"name": "Root", "type": "EMPTY", "parent": None, "depth": 0},
                {"name": "Group", "type": "EMPTY", "parent": "Root", "depth": 1},
                {"name": "Piston.001", "type": "MESH", "parent": "Group", "depth": 2},
                {"name": "Rod", "type": "MESH", "parent": "Group", "depth": 2},
                {"name": "Block", "type": "MESH", "parent": "Root", "depth": 1},
            ]}

    bobject_mod._INSPECTION_CACHE.clear()
    obj = BObject.load(asset("engine.glb"))
    assert obj.known_names() is None  # not inspected yet: lookups are lenient
    assert obj["Anything"].name == "Anything"
    assert obj.parts(bridge=FakeBridge()) == ["Piston.001", "Rod", "Block"]
    assert obj.parts(bridge=FakeBridge()) == ["Piston.001", "Rod", "Block"]
    assert len(calls) == 1  # cached
    assert obj["Group"].parts() == ["Piston.001", "Rod"]
    assert obj["Block"].parts() == ["Block"]
    assert obj["Root"].parts() == ["Piston.001", "Rod", "Block"]
    with pytest.raises(ValidationError, match="Did you mean 'Rod'"):
        obj["Rodd"]
    with pytest.raises(ValidationError):
        obj.part("valve")
    assert obj.part("piston").name.endswith("::part::piston")
    obj.parts(refresh=True, bridge=FakeBridge())
    assert len(calls) == 2


def test_repr():
    assert repr(BObject("Rig")) == "BObject('Rig')"
    assert "source=" in repr(BObject("Rig", source="x.glb"))


def test_camera_auto_frame_rules():
    assert Camera().auto_frame is True
    assert Camera(location=(1, 2, 3)).auto_frame is False
    assert Camera(location=(1, 2, 3), auto_frame=True).auto_frame is True
    cam = Camera()
    cam.location = (5, 5, 5)
    assert cam.auto_frame is False and cam.location == [5.0, 5.0, 5.0]
    cam.auto_frame = True
    assert cam.auto_frame is True
    d = Camera(focal_length=35, look_at=None).to_dict()
    assert d["focal_length"] == 35.0 and d["look_at"] is None and d["kind"] == "camera"
    with pytest.raises(ValidationError):
        Camera(focal_length=0)


def test_light_validation_and_dict():
    d = Light("Key", "area", energy=500, size=2, color=(1, 0.9, 0.8)).to_dict()
    assert d["light_type"] == "AREA" and d["energy"] == 500.0 and d["color"] == [1.0, 0.9, 0.8]
    with pytest.raises(ValidationError, match="SPOT"):
        Light("X", "SPOTLIGHT")
    with pytest.raises(ValidationError):
        Light("X", energy=-1)
