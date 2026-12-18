"""Scene API, to_dict schema, render settings and quality presets."""
from __future__ import annotations

import json

import pytest

from axis3d import (
    QUALITY_PRESETS,
    AssetError,
    BObject,
    Camera,
    FadeIn,
    Light,
    RenderSettings,
    Scene,
    ValidationError,
)
from axis3d.core.scene import SPEC_VERSION
from axis3d.rendering.settings import OUTPUT_FORMATS, resolve_quality


class RecordingBridge:
    """Stands in for RenderBridge: records the spec instead of running Blender."""

    def __init__(self):
        self.calls = []

    def render(self, spec, still_frame=None, dry_run=False):
        self.calls.append((spec, still_frame, dry_run))
        return "rendered"


@pytest.fixture
def scene() -> Scene:
    s = Scene(fps=10, resolution=(640, 360))
    s.bridge = RecordingBridge()
    rig = BObject("Rig", components=["A", "B"])
    s.add(rig)
    s.play(FadeIn(rig), run_time=1.0)
    return s


def last_spec(scene: Scene) -> dict:
    return scene.bridge.calls[-1][0]


# -- schema -------------------------------------------------------------------
def test_to_dict_schema(scene):
    d = scene.to_dict()
    assert set(d) == {"version", "world", "render", "studio", "camera", "lights", "objects", "timeline"}
    assert d["version"] == SPEC_VERSION
    assert set(d["world"]) == {"background", "hdri", "strength", "auto_illuminate"}
    assert d["world"]["auto_illuminate"] is True
    assert d["studio"] is None and d["lights"] == []
    assert set(d["camera"]) >= {"name", "kind", "location", "look_at", "focal_length", "auto_frame"}
    (obj,) = d["objects"]
    assert set(obj) >= {"name", "kind", "source", "location", "rotation", "scale", "components", "normalize"}
    assert obj["components"] == ["A", "B"]
    assert set(d["timeline"]) == {"fps", "duration_frames", "clips"}
    assert set(d["render"]) >= {"resolution", "fps", "engine", "samples", "denoise", "device", "output", "format",
                                "is_sequence", "container", "resolution_percentage", "frame_start", "frame_end"}
    assert json.loads(json.dumps(d)) == d  # plain JSON


def test_lighting_presets_and_environment(scene, tmp_path):
    scene.setup_lighting()
    assert [light.name for light in scene.lights] == ["Key", "Fill", "Rim"]
    scene.cinematic_lighting(target=(0, 0, 1))
    assert len(scene.lights) == 4
    scene.add_sun(energy=2)
    assert scene.lights[-1].light_type == "SUN"
    assert scene.to_dict()["world"]["auto_illuminate"] is False
    hdr = tmp_path / "sky.hdr"
    hdr.write_bytes(b"#?RADIANCE")
    scene.set_environment(hdri=hdr, strength=0.5, color=(0.1, 0.1, 0.1))
    w = scene.to_dict()["world"]
    assert w["hdri"] == str(hdr) and w["strength"] == 0.5 and w["background"] == [0.1, 0.1, 0.1]
    with pytest.raises(AssetError, match="HDRI not found"):
        scene.set_environment(hdri=tmp_path / "missing.hdr")
    with pytest.raises(ValidationError):
        scene.set_environment(strength=0)


def test_studio(scene):
    scene.set_studio(floor_color=(0.2, 0.2, 0.2), roughness=3)
    st = scene.to_dict()["studio"]
    assert st == {"floor": True, "floor_color": [0.2, 0.2, 0.2], "roughness": 1.0}
    assert scene.settings.soft_shadows is True


def test_add_validation(scene):
    with pytest.raises(ValidationError, match="BObject"):
        scene.add("engine.glb")
    with pytest.raises(ValidationError, match="add_light"):
        scene.add(Light("L"))
    with pytest.raises(ValidationError, match="already in the scene"):
        scene.add(BObject("Rig"))
    with pytest.raises(ValidationError):
        scene.add_light(BObject("x"))
    with pytest.raises(ValidationError):
        scene.set_camera("cam")
    cam = Camera(location=(1, 1, 1))
    assert scene.set_camera(cam).camera is cam
    assert scene.add_light(Light("L")).lights[-1].name == "L"


def test_constructor_validation():
    with pytest.raises(ValidationError):
        Scene(fps=0)
    with pytest.raises(ValidationError):
        Scene(fps=12.5)
    with pytest.raises(ValidationError):
        Scene(engine="LUXCORE")
    with pytest.raises(ValidationError):
        Scene(resolution=(0, 100))
    with pytest.raises(ValidationError):
        Scene(background=(1, 1))
    assert Scene(engine="eevee_next").settings.engine == "EEVEE"


def test_bridge_is_lazy(no_blender):
    s = Scene()
    assert s._bridge is None
    assert s.bridge.blender is None


# -- render arguments ---------------------------------------------------------
def test_render_defaults_to_preview(scene):
    assert scene.render("out.mp4") == "rendered"
    r = last_spec(scene)["render"]
    assert r["preset"] == "preview" and r["samples"] == 12 and r["resolution_percentage"] == 50
    assert r["format"] == "MP4" and r["container"] == "mp4"


@pytest.mark.parametrize("quality", list(QUALITY_PRESETS))
def test_quality_presets_applied(scene, quality):
    scene.render("out.mp4", quality=quality)
    r = last_spec(scene)["render"]
    for key, value in QUALITY_PRESETS[quality].items():
        assert r[key] == value
    assert r["preset"] == quality


def test_explicit_overrides_beat_preset(scene):
    scene.render("out.mp4", quality="draft", engine="CYCLES", samples=7, denoise=True)
    r = last_spec(scene)["render"]
    assert (r["engine"], r["samples"], r["denoise"], r["resolution_percentage"]) == ("CYCLES", 7, True, 25)
    scene.render("out.mp4", quality="draft")
    assert last_spec(scene)["render"]["engine"] == "EEVEE"  # override did not stick


@pytest.mark.parametrize("output,fmt,container", [
    ("v.webm", "WEBM", "webm"), ("v.mkv", "MKV", "mkv"), ("v.mp4", "MP4", "mp4"),
])
def test_format_inferred_from_suffix(scene, output, fmt, container):
    scene.render(output)
    r = last_spec(scene)["render"]
    assert r["format"] == fmt and r["container"] == container


def test_explicit_format_sequence(scene):
    scene.render("frames/shot", fmt="PNG_SEQUENCE")
    r = last_spec(scene)["render"]
    assert r["is_sequence"] is True and r["container"] is None


def test_still_frame_range_device_transparent(scene):
    scene.render("still.png", still_frame=5, transparent=True, device="CPU")
    spec, still, dry = scene.bridge.calls[-1]
    assert still == 5 and dry is False
    assert spec["render"]["transparent_film"] is True and spec["render"]["device"] == "CPU"
    scene.render("clip.mp4", frame_range=(3, 8), dry_run=True)
    spec, still, dry = scene.bridge.calls[-1]
    assert (spec["render"]["frame_start"], spec["render"]["frame_end"]) == (3, 8) and dry is True


def test_axis_dry_run_env_forces_dry_run(scene, monkeypatch):
    monkeypatch.setenv("AXIS_DRY_RUN", "1")
    scene.render("out.mp4")
    assert scene.bridge.calls[-1][2] is True


@pytest.mark.parametrize("kwargs", [
    {"quality": "ultra"}, {"still_frame": 0}, {"frame_range": (5, 2)}, {"frame_range": (0, 3)},
    {"frame_range": "1-3"}, {"fmt": "GIF"}, {"device": "TPU"}, {"samples": 0},
])
def test_render_validation(scene, kwargs):
    with pytest.raises(ValidationError):
        scene.render("out.mp4", **kwargs)


def test_quality_error_suggests(scene):
    with pytest.raises(ValidationError, match="Did you mean 'final'"):
        scene.render("out.mp4", quality="finale")


# -- RenderSettings -----------------------------------------------------------
def test_render_settings_validation():
    for bad in ({"engine": "X"}, {"format": "AVI"}, {"device": "TPU"}, {"resolution": (1,)},
                {"resolution": (100, -1)}, {"fps": 0}):
        with pytest.raises(ValidationError):
            RenderSettings(**bad)
    rs = RenderSettings(engine="blender_eevee_next", device="gpu")
    assert rs.engine == "EEVEE" and rs.device == "GPU"


def test_output_formats_table():
    for fmt, (_image, container) in OUTPUT_FORMATS.items():
        rs = RenderSettings(format=fmt.lower())
        assert rs.format == fmt and rs.container == container
        assert rs.is_sequence is (container is None)
        assert rs.to_dict()["container"] == container
    assert RenderSettings(format="PNG_SEQUENCE").is_sequence is True
    assert RenderSettings(format="MP4").is_sequence is False


def test_resolve_quality_direct():
    rs = RenderSettings()
    with pytest.raises(ValidationError):
        resolve_quality(rs, "ultra")
    with pytest.raises(ValidationError):
        resolve_quality(rs, "final", samples=-3)
    out = resolve_quality(rs, "final")
    assert out is not rs and out.samples == 96 and out.preset == "final"
    assert rs.samples == 128 and rs.preset is None  # input untouched
