"""Axis: a 3D animation engine for Blender with a Manim-style declarative API.

Describe an animation in plain Python, then let Axis drive
``blender --background`` to render it::

    from axis3d import Scene, BObject, FadeIn

    scene = Scene()
    engine = BObject.load("assets/engine.glb")
    scene.add(engine)
    scene.play(FadeIn(engine))
    scene.play(engine.explode(factor=2.5))
    scene.render("renders/engine.mp4")

The distribution is called ``axis-blender`` on PyPI; the import name is
``axis3d`` (``axis`` is a different PyPI project).
"""
from .animation.base import Animation
from .animation.camera import (
    AutoFrame,
    CameraMove,
    Dolly,
    FocusOn,
    Follow,
    LookAt,
    Orbit,
    OrbitAround,
    PanTo,
    SplinePath,
    Zoom,
)
from .animation.groups import AnimationGroup, LaggedStart, Succession
from .animation.primitives import FadeIn, FadeOut, MoveBy, MoveTo, RotateTo, ScaleTo
from .animation.transforms import Disassemble, Explode, Highlight, Wireframe, XRay
from .core import exceptions
from .core.bobject import SUPPORTED_FORMATS, BObject, Camera, Light
from .core.easing import EASINGS
from .core.exceptions import (
    AssetError,
    AxisError,
    BlenderNotFoundError,
    GeometryError,
    MaterialError,
    RenderError,
    TimelineError,
    ValidationError,
)
from .core.scene import Scene
from .rendering.settings import QUALITY_PRESETS, RenderSettings

__version__ = "0.3.0"

__all__ = [
    "__version__",
    "Scene", "BObject", "Camera", "Light", "Animation",
    "FadeIn", "FadeOut", "MoveTo", "MoveBy", "RotateTo", "ScaleTo",
    "Explode", "Disassemble", "XRay", "Highlight", "Wireframe",
    "CameraMove", "PanTo", "LookAt", "Dolly", "Zoom", "Follow", "FocusOn",
    "AutoFrame", "OrbitAround", "Orbit", "SplinePath",
    "AnimationGroup", "LaggedStart", "Succession",
    "RenderSettings", "QUALITY_PRESETS", "SUPPORTED_FORMATS", "EASINGS",
    "exceptions", "AxisError", "ValidationError", "AssetError", "GeometryError",
    "MaterialError", "TimelineError", "RenderError", "BlenderNotFoundError",
]
