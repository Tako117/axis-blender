"""Basic transform and visibility primitives.

These are the 3D analogues of Manim's ``FadeIn``, ``MoveTo``, ``Rotate`` and
``ScaleTo``. Each compiles to a single clip; the runner reads the object's
state at ``start_frame`` as the "from" value.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..core.validation import positive, vec3
from .base import Animation, Target


class FadeIn(Animation):
    """Fade *target* from invisible to fully opaque.

    Fading an assembly (an Empty root) fades every mesh under it.

    Args:
        target: Object to fade in.
        easing: Easing name (default ``"ease_out"``).

    Example:
        >>> scene.play(FadeIn(engine))  # doctest: +SKIP
    """

    clip_type = "fade"

    def __init__(self, target: Target, easing: str = "ease_out") -> None:
        super().__init__(target, easing)

    def params(self) -> dict[str, Any]:
        """``{"from": 0.0, "to": 1.0}``."""
        return {"from": 0.0, "to": 1.0}


class FadeOut(Animation):
    """Fade *target* from its current opacity to invisible.

    Args:
        target: Object to fade out.
        easing: Easing name (default ``"ease_in"``).
    """

    clip_type = "fade"

    def __init__(self, target: Target, easing: str = "ease_in") -> None:
        super().__init__(target, easing)

    def params(self) -> dict[str, Any]:
        """``{"from": None, "to": 0.0}``; None means "current opacity"."""
        return {"from": None, "to": 0.0}


class MoveTo(Animation):
    """Move *target* to an absolute location (in its parent's space).

    Args:
        target: Object to move.
        location: Destination ``(x, y, z)``.
        easing: Easing name.
    """

    clip_type = "move_to"

    def __init__(self, target: Target, location: Sequence[float], easing: str = "ease_in_out") -> None:
        super().__init__(target, easing)
        self.location = vec3(location, "location")

    def params(self) -> dict[str, Any]:
        """``{"location": [x, y, z]}``."""
        return {"location": self.location}


class MoveBy(Animation):
    """Move *target* by an offset.

    For a component (an object inside an assembly) the offset is a world-space
    displacement, even under scaled or rotated parents.

    Args:
        target: Object to move.
        offset: ``(dx, dy, dz)``.
        easing: Easing name.
    """

    clip_type = "move_by"

    def __init__(self, target: Target, offset: Sequence[float], easing: str = "ease_in_out") -> None:
        super().__init__(target, easing)
        self.offset = vec3(offset, "offset")

    def params(self) -> dict[str, Any]:
        """``{"offset": [dx, dy, dz]}``."""
        return {"offset": self.offset}


class RotateTo(Animation):
    """Rotate to an absolute Euler orientation, given in degrees.

    Args:
        target: Object to rotate.
        euler_degrees: ``(rx, ry, rz)`` in degrees (XYZ order).
        easing: Easing name.
    """

    clip_type = "rotate_to"

    def __init__(self, target: Target, euler_degrees: Sequence[float], easing: str = "ease_in_out") -> None:
        super().__init__(target, easing)
        self.euler = vec3(euler_degrees, "euler_degrees")

    def params(self) -> dict[str, Any]:
        """``{"euler_degrees": [rx, ry, rz]}``."""
        return {"euler_degrees": self.euler}


class ScaleTo(Animation):
    """Scale to an absolute factor (uniform or per axis).

    Args:
        target: Object to scale.
        factor: A positive number, or ``(sx, sy, sz)``.
        easing: Easing name.
    """

    clip_type = "scale_to"

    def __init__(self, target: Target, factor: float | Sequence[float], easing: str = "ease_in_out") -> None:
        super().__init__(target, easing)
        if isinstance(factor, (int, float)) and not isinstance(factor, bool):
            self.scale = [positive(factor, "factor")] * 3
        else:
            self.scale = vec3(factor, "factor")  # type: ignore[arg-type]

    def params(self) -> dict[str, Any]:
        """``{"scale": [sx, sy, sz]}``."""
        return {"scale": self.scale}


__all__ = ["FadeIn", "FadeOut", "MoveTo", "MoveBy", "RotateTo", "ScaleTo"]
