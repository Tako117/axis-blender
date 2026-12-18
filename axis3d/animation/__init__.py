"""Animations: primitives, geometric transforms, camera moves and groups."""
from .base import Animation
from .camera import (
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
from .groups import AnimationGroup, LaggedStart, Succession
from .manager import AnimationManager
from .primitives import FadeIn, FadeOut, MoveBy, MoveTo, RotateTo, ScaleTo
from .transforms import Disassemble, Explode, Highlight, Wireframe, XRay

__all__ = [
    "Animation", "AnimationManager",
    "FadeIn", "FadeOut", "MoveTo", "MoveBy", "RotateTo", "ScaleTo",
    "Explode", "Disassemble", "XRay", "Highlight", "Wireframe",
    "CameraMove", "PanTo", "LookAt", "Dolly", "Zoom", "Follow", "FocusOn",
    "AutoFrame", "OrbitAround", "Orbit", "SplinePath",
    "AnimationGroup", "LaggedStart", "Succession",
]
