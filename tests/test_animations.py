"""params() output, validation and compile() of every animation."""
from __future__ import annotations

import pytest

from axis3d import (
    AutoFrame,
    BObject,
    Camera,
    CameraMove,
    Disassemble,
    Dolly,
    Explode,
    FadeIn,
    FadeOut,
    FocusOn,
    Follow,
    Highlight,
    LookAt,
    MoveBy,
    MoveTo,
    Orbit,
    OrbitAround,
    PanTo,
    RotateTo,
    ScaleTo,
    SplinePath,
    ValidationError,
    Wireframe,
    XRay,
    Zoom,
)
from axis3d.animation.base import Animation, target_name
from axis3d.core.easing import EASINGS, resolve


@pytest.fixture
def rig() -> BObject:
    return BObject("Rig", components=["A", "B", "C"])


@pytest.fixture
def cam() -> Camera:
    return Camera()


# -- primitives ---------------------------------------------------------------
def test_primitive_params(rig):
    assert FadeIn(rig).params() == {"from": 0.0, "to": 1.0}
    assert FadeIn(rig).easing == "ease_out"
    assert FadeOut(rig).params() == {"from": None, "to": 0.0}
    assert FadeOut(rig).easing == "ease_in"
    assert MoveTo(rig, (1, 2, 3)).params() == {"location": [1.0, 2.0, 3.0]}
    assert MoveBy(rig, [0, 0, 1]).params() == {"offset": [0.0, 0.0, 1.0]}
    assert RotateTo(rig, (0, 0, 90)).params() == {"euler_degrees": [0.0, 0.0, 90.0]}
    assert ScaleTo(rig, 2).params() == {"scale": [2.0, 2.0, 2.0]}
    assert ScaleTo(rig, (1, 2, 3)).params() == {"scale": [1.0, 2.0, 3.0]}


def test_clip_types(rig, cam):
    expected = {
        FadeIn(rig): "fade", FadeOut(rig): "fade", MoveTo(rig, (0, 0, 0)): "move_to",
        MoveBy(rig, (0, 0, 0)): "move_by", RotateTo(rig, (0, 0, 0)): "rotate_to", ScaleTo(rig, 1): "scale_to",
        Explode(rig): "explode", Disassemble(rig): "disassemble", XRay(rig): "xray",
        Highlight(rig): "highlight", Wireframe(rig): "wireframe",
        CameraMove(cam): "camera_move", PanTo(cam): "camera_pan", LookAt(cam, (0, 0, 0)): "camera_look_at",
        Dolly(cam, rig, 1): "camera_dolly", Zoom(cam, 35): "camera_zoom", Follow(cam, rig): "camera_follow",
        FocusOn(cam, rig): "camera_focus", AutoFrame(cam): "camera_autoframe",
        OrbitAround(cam, rig): "camera_orbit", SplinePath(cam, [(0, 0, 0), (1, 1, 1)]): "camera_spline",
    }
    for anim, clip_type in expected.items():
        assert anim.clip_type == clip_type
        (clip,) = anim.compile(1, 11)
        assert clip.type == clip_type and clip.start_frame == 1 and clip.end_frame == 11


@pytest.mark.parametrize("make", [
    lambda r: MoveTo(r, (1, 2)),
    lambda r: MoveTo(r, "abc"),
    lambda r: MoveBy(r, (1, "x", 2)),
    lambda r: RotateTo(r, None),
    lambda r: ScaleTo(r, 0),
    lambda r: ScaleTo(r, -1),
    lambda r: ScaleTo(r, (1, 1)),
    lambda r: MoveTo(r, (float("nan"), 0, 0)),
])
def test_primitive_validation(rig, make):
    with pytest.raises(ValidationError):
        make(rig)


# -- geometric ----------------------------------------------------------------
def test_explode_params(rig):
    assert Explode(rig, factor=2.5).params() == {"components": ["A", "B", "C"], "factor": 2.5, "origin": "centroid"}
    assert Explode(rig, strength=3.0).factor == 3.0
    assert Explode(BObject("Solo")).params()["components"] == []
    with pytest.raises(ValidationError):
        Explode(rig, factor=0)
    with pytest.raises(ValidationError):
        Explode(rig, origin="corner")


def test_disassemble_params(rig):
    p = Disassemble(rig, axis="x", spacing=-1, sequential=True, stagger=0.5).params()
    assert p == {"components": ["A", "B", "C"], "order": ["A", "B", "C"], "axis": "X", "spacing": -1.0,
                 "sequential": True, "stagger": 0.5}
    p = Disassemble(rig, order=[rig["C"], "A"], sequential=False).params()
    assert p["order"] == ["C", "A"] and p["stagger"] == 0.0
    with pytest.raises(ValidationError, match="axis"):
        Disassemble(rig, axis="W")
    with pytest.raises(ValidationError):
        Disassemble(rig, stagger=2)


def test_xray_params(rig):
    p = XRay(rig, focus=rig["B"], opacity=0.2, highlight=True, wireframe=True).params()
    assert p == {
        "components": ["A", "B", "C"], "focus": ["B"], "opacity": 0.2, "highlight": True, "wireframe": True,
        "restore": True, "highlight_strength": 1.5, "highlight_color": [1.0, 0.75, 0.35],
    }
    assert XRay(rig, focus=["A", rig["C"]]).params()["focus"] == ["A", "C"]
    assert XRay(rig).params()["focus"] == []
    with pytest.raises(ValidationError):
        XRay(rig, opacity=1.5)
    with pytest.raises(ValidationError):
        XRay(rig, focus=42)


def test_highlight_and_wireframe_params(rig):
    p = Highlight(rig, focus="A", color=(1, 0, 0), strength=3).params()
    assert p == {"components": ["A", "B", "C"], "focus": ["A"], "color": [1.0, 0.0, 0.0], "strength": 3.0}
    assert Highlight(rig).params()["focus"] == ["A", "B", "C"]  # default: all components
    p = Wireframe(rig, focus=rig["C"], thickness=0.05).params()
    assert p == {"components": ["A", "B", "C"], "focus": ["C"], "thickness": 0.05, "color": [0.1, 0.9, 1.0]}
    with pytest.raises(ValidationError):
        Wireframe(rig, thickness=0)
    with pytest.raises(ValidationError):
        Highlight(rig, strength=-1)


# -- camera -------------------------------------------------------------------
def test_camera_move_params(cam, rig):
    assert CameraMove(cam, location=(1, 2, 3), look_at=(0, 0, 1), zoom=70).params() == {
        "location": [1.0, 2.0, 3.0], "look_at": [0.0, 0.0, 1.0], "focus": None, "distance": None, "zoom": 70.0}
    p = CameraMove(cam, look_at=rig["A"], focus=rig, distance=3).params()
    assert p["look_at"] == "A" and p["focus"] == "Rig" and p["distance"] == 3.0
    with pytest.raises(ValidationError):
        CameraMove(cam, zoom=0)
    with pytest.raises(ValidationError):
        CameraMove(cam, location=(1, 2))


def test_pan_look_dolly_zoom_follow_focus(cam, rig):
    assert PanTo(cam, focus=rig, distance=8).params() == {"focus": "Rig", "location": None, "distance": 8.0}
    assert PanTo(cam).params() == {"focus": None, "location": None, "distance": None}
    assert LookAt(cam, (0, 0, 0)).params() == {"target": [0.0, 0.0, 0.0]}
    assert LookAt(cam, rig["B"]).params() == {"target": "B"}
    with pytest.raises(ValidationError):
        LookAt(cam, None)
    assert Dolly(cam, rig, -2).params() == {"focus": "Rig", "distance": -2.0}
    assert Zoom(cam, 85).params() == {"focal_length": 85.0}
    with pytest.raises(ValidationError):
        Zoom(cam, -5)
    assert Follow(cam, rig["A"], distance=7).params() == {"focus": "A", "distance": 7.0}
    assert Follow(cam, "A").params() == {"focus": "A", "distance": None}
    assert FocusOn(cam, rig, margin=1.4).params() == {"focus": "Rig", "margin": 1.4}
    with pytest.raises(ValidationError):
        FocusOn(cam, rig, margin=0)


def test_autoframe_params(cam, rig):
    assert AutoFrame(cam).params() == {"targets": None, "margin": 1.1}
    assert AutoFrame(cam, rig).params() == {"targets": ["Rig"], "margin": 1.1}
    assert AutoFrame(cam, [rig["A"], "B"], margin=1.3).params() == {"targets": ["A", "B"], "margin": 1.3}
    with pytest.raises(ValidationError):
        AutoFrame(cam, margin=-1)


def test_orbit_and_spline(cam, rig):
    assert Orbit is OrbitAround
    o = OrbitAround(cam, rig, degrees=-180, radius=5, height=2, samples=12)
    assert o.params() == {"focus": "Rig", "degrees": -180.0, "radius": 5.0, "height": 2.0, "samples": 12}
    assert o.easing == "linear"
    assert OrbitAround(cam, rig).params()["radius"] is None
    with pytest.raises(ValidationError):
        OrbitAround(cam, rig, samples=1)
    sp = SplinePath(cam, [(0, 0, 0), (1, 2, 3), [4, 5, 6]], focus=rig, samples=8)
    assert sp.params() == {"points": [[0.0, 0.0, 0.0], [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], "focus": "Rig",
                           "samples": 8}
    with pytest.raises(ValidationError, match="at least 2"):
        SplinePath(cam, [(0, 0, 0)])
    with pytest.raises(ValidationError):
        SplinePath(cam, [(0, 0, 0), (1, 1)])


# -- base ---------------------------------------------------------------------
def test_unknown_easing_lists_valid_names(rig):
    with pytest.raises(ValidationError) as err:
        FadeIn(rig, easing="ease_inout")
    msg = str(err.value)
    assert "ease_in_out" in msg and "Did you mean" in msg
    for name in EASINGS:
        assert name in msg


@pytest.mark.parametrize("name", list(EASINGS))
def test_every_easing_is_accepted(rig, name):
    assert MoveTo(rig, (0, 0, 0), easing=name).compile(1, 2)[0].easing == name
    assert resolve(name) == EASINGS[name]


def test_resolve_default():
    assert resolve(None) == EASINGS["ease_in_out"]


def test_targets_must_be_objects_or_names(rig):
    assert target_name("Cube") == "Cube"
    assert target_name(rig) == "Rig"
    for bad in (None, 3, "", object()):
        with pytest.raises(ValidationError):
            FadeIn(bad)


def test_base_needs_clip_type(rig):
    class Nothing(Animation):
        pass

    with pytest.raises(NotImplementedError):
        Nothing(rig).compile(1, 2)
    assert Nothing(rig).params() == {}
    assert repr(FadeIn(rig)) == "FadeIn('Rig')"


def test_bobject_shortcuts(rig):
    assert isinstance(rig.fade_in(), FadeIn)
    assert isinstance(rig.fade_out(), FadeOut)
    assert isinstance(rig.move_to((0, 0, 1)), MoveTo)
    assert isinstance(rig.move_by((0, 0, 1)), MoveBy)
    assert isinstance(rig.rotate_to((0, 0, 1)), RotateTo)
    assert isinstance(rig.scale_to(2), ScaleTo)
    assert rig.explode(factor=3).factor == 3.0
    assert rig.disassemble(axis="Y").axis == "Y"
    assert rig.xray(focus="A").params()["focus"] == ["A"]
    assert rig.highlight(focus="B").params()["focus"] == ["B"]
    assert rig.wireframe(focus="C").params()["focus"] == ["C"]
