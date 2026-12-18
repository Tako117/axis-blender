"""Camera moves.

Camera framing depends on target geometry (centres, bounding boxes) that only
exists inside Blender, so these compile to clips and the runner solves the
final transform. ``OrbitAround`` and ``SplinePath`` key several samples along
their path. All camera animations are played with ``scene.play(...)`` like any
other animation; the runner applies camera clips after all object clips, so
they always see the final object motion.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Union

from ..core.exceptions import ValidationError
from ..core.validation import number, positive, vec3
from .base import Animation, Target, target_name

#: A point ``(x, y, z)`` or an object to look at.
LookTarget = Union[Sequence[float], Target]


def _focus_name(focus: Target | None) -> str | None:
    return None if focus is None else target_name(focus, "focus")


def _look(value: LookTarget | None, name: str) -> list[float] | str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return vec3(value, name)
    return target_name(value, name)


def _samples(value: int, name: str = "samples") -> int:
    if isinstance(value, bool) or int(value) != value or int(value) < 2:
        raise ValidationError(f"{name} must be an integer >= 2, got {value!r}")
    return int(value)


class CameraMove(Animation):
    """General camera move: reposition, re-aim and/or change focal length.

    Provide any subset of ``location``, ``look_at`` (a point or an object),
    ``focus`` + ``distance`` (place the camera that far from a target along
    the current view direction) and ``zoom`` (target focal length in mm).

    Args:
        camera: The camera (usually ``scene.camera``).
        location: New camera location.
        look_at: Point or object to aim at.
        focus: Object to aim at / measure ``distance`` from.
        distance: Distance from ``focus``.
        zoom: Target focal length in millimetres.
        easing: Easing name.

    Example:
        >>> scene.play(CameraMove(scene.camera, focus=piston, distance=3, zoom=70))  # doctest: +SKIP
    """

    clip_type = "camera_move"

    def __init__(
        self,
        camera: Target,
        location: Sequence[float] | None = None,
        look_at: LookTarget | None = None,
        focus: Target | None = None,
        distance: float | None = None,
        zoom: float | None = None,
        easing: str = "ease_in_out",
    ) -> None:
        super().__init__(camera, easing)
        self.location = vec3(location, "location") if location is not None else None
        self.look_at = look_at
        _look(look_at, "look_at")
        self.focus = focus
        _focus_name(focus)
        self.distance = positive(distance, "distance") if distance is not None else None
        self.zoom = positive(zoom, "zoom") if zoom is not None else None

    def params(self) -> dict[str, Any]:
        """``location``, ``look_at``, ``focus``, ``distance``, ``zoom``."""
        return {
            "location": self.location,
            "look_at": _look(self.look_at, "look_at"),
            "focus": _focus_name(self.focus),
            "distance": self.distance,
            "zoom": self.zoom,
        }


class PanTo(Animation):
    """Glide the camera to frame ``focus``, keeping it aimed at the target.

    Args:
        camera: The camera.
        focus: Object to aim at (default: the origin).
        location: Explicit end location.
        distance: End distance from ``focus`` along the current view direction.
        easing: Easing name.
    """

    clip_type = "camera_pan"

    def __init__(
        self,
        camera: Target,
        focus: Target | None = None,
        location: Sequence[float] | None = None,
        distance: float | None = None,
        easing: str = "ease_in_out",
    ) -> None:
        super().__init__(camera, easing)
        self.focus = focus
        _focus_name(focus)
        self.location = vec3(location, "location") if location is not None else None
        self.distance = positive(distance, "distance") if distance is not None else None

    def params(self) -> dict[str, Any]:
        """``focus``, ``location``, ``distance``."""
        return {
            "focus": _focus_name(self.focus),
            "location": self.location,
            "distance": self.distance,
        }


class LookAt(Animation):
    """Re-aim the camera at a point or object without moving it.

    Args:
        camera: The camera.
        target: Point ``(x, y, z)`` or object to aim at.
        easing: Easing name.
    """

    clip_type = "camera_look_at"

    def __init__(self, camera: Target, target: LookTarget, easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        if target is None:
            raise ValidationError("LookAt needs a target point or object")
        self.look_target = target
        _look(target, "target")

    def params(self) -> dict[str, Any]:
        """``{"target": [x, y, z] | name}``."""
        return {"target": _look(self.look_target, "target")}


class Dolly(Animation):
    """Track the camera toward (+) or away from (−) ``focus`` along its view axis.

    Args:
        camera: The camera.
        focus: Object to dolly toward.
        distance: Units to move; positive moves closer.
        easing: Easing name.
    """

    clip_type = "camera_dolly"

    def __init__(self, camera: Target, focus: Target, distance: float, easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        self.focus = focus
        _focus_name(focus)
        self.distance = number(distance, "distance")

    def params(self) -> dict[str, Any]:
        """``focus``, ``distance``."""
        return {"focus": _focus_name(self.focus), "distance": self.distance}


class Zoom(Animation):
    """Animate the camera focal length (lens), in millimetres.

    Args:
        camera: The camera.
        focal_length: Target focal length in mm (> 0).
        easing: Easing name.
    """

    clip_type = "camera_zoom"

    def __init__(self, camera: Target, focal_length: float, easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        self.focal_length = positive(focal_length, "focal_length")

    def params(self) -> dict[str, Any]:
        """``{"focal_length": mm}``."""
        return {"focal_length": self.focal_length}


class Follow(Animation):
    """Keep the camera aimed at a (moving) object for the length of the clip.

    Uses a Track-To constraint that is active only during the clip; afterwards
    the camera keeps the last aim. With ``distance`` the camera also moves to
    that distance from the target.

    Args:
        camera: The camera.
        focus: Object to follow.
        distance: Optional end distance from the target.
        easing: Easing name.
    """

    clip_type = "camera_follow"

    def __init__(self, camera: Target, focus: Target, distance: float | None = None,
                 easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        self.focus = focus
        _focus_name(focus)
        self.distance = positive(distance, "distance") if distance is not None else None

    def params(self) -> dict[str, Any]:
        """``focus``, ``distance``."""
        return {"focus": _focus_name(self.focus), "distance": self.distance}


class FocusOn(Animation):
    """Move the camera so ``focus`` fills the frame (frustum fit).

    Args:
        camera: The camera.
        focus: Object to frame.
        margin: Breathing room; the object fills ``1/margin`` of the frame.
        easing: Easing name.
    """

    clip_type = "camera_focus"

    def __init__(self, camera: Target, focus: Target, margin: float = 1.25, easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        self.focus = focus
        _focus_name(focus)
        self.margin = positive(margin, "margin")

    def params(self) -> dict[str, Any]:
        """``focus``, ``margin``."""
        return {"focus": _focus_name(self.focus), "margin": self.margin}


class AutoFrame(Animation):
    """Frame a set of targets, or every subject in the scene.

    The fit is a frustum projection with the camera's real lens, sensor and
    render aspect: every bounding-box corner lands inside ``1/margin`` of the
    frame. Helper geometry such as the studio floor is never measured.

    Args:
        camera: The camera.
        targets: Object or list of objects; default all scene objects.
        margin: Breathing room (the single framing knob; > 0).
        easing: Easing name.

    Example:
        >>> scene.play(engine.explode(), AutoFrame(scene.camera, margin=1.1))  # doctest: +SKIP
    """

    clip_type = "camera_autoframe"

    def __init__(self, camera: Target, targets: Target | Sequence[Target] | None = None,
                 margin: float = 1.1, easing: str = "ease_in_out") -> None:
        super().__init__(camera, easing)
        self.targets = targets
        self._target_names()
        self.margin = positive(margin, "margin")

    def _target_names(self) -> list[str] | None:
        if self.targets is None:
            return None
        items = self.targets if isinstance(self.targets, (list, tuple)) else [self.targets]
        return [target_name(i, "targets") for i in items]

    def params(self) -> dict[str, Any]:
        """``targets`` (names or None) and ``margin``."""
        return {"targets": self._target_names(), "margin": self.margin}


class OrbitAround(Animation):
    """Sweep the camera around ``focus`` on a horizontal circle.

    Args:
        camera: The camera.
        focus: Object to orbit (an assembly orbits the centre of its meshes).
        degrees: Sweep angle; negative goes clockwise.
        radius: Horizontal radius (default: the current distance).
        height: Height above the focus (default: the current height).
        samples: Keyframes along the arc (>= 2).
        easing: Easing name (default ``"linear"``).
    """

    clip_type = "camera_orbit"

    def __init__(
        self,
        camera: Target,
        focus: Target,
        degrees: float = 360.0,
        radius: float | None = None,
        height: float | None = None,
        samples: int = 48,
        easing: str = "linear",
    ) -> None:
        super().__init__(camera, easing)
        self.focus = focus
        _focus_name(focus)
        self.degrees = number(degrees, "degrees")
        self.radius = positive(radius, "radius") if radius is not None else None
        self.height = number(height, "height") if height is not None else None
        self.samples = _samples(samples)

    def params(self) -> dict[str, Any]:
        """``focus``, ``degrees``, ``radius``, ``height``, ``samples``."""
        return {
            "focus": _focus_name(self.focus),
            "degrees": self.degrees,
            "radius": self.radius,
            "height": self.height,
            "samples": self.samples,
        }


class SplinePath(Animation):
    """Fly the camera through control points along a Catmull-Rom spline.

    Args:
        camera: The camera.
        points: Two or more ``(x, y, z)`` control points.
        focus: Object to keep aimed at (default: look along the path).
        samples: Keyframes along the path (>= 2).
        easing: Easing name.
    """

    clip_type = "camera_spline"

    def __init__(
        self,
        camera: Target,
        points: Sequence[Sequence[float]],
        focus: Target | None = None,
        samples: int = 64,
        easing: str = "ease_in_out",
    ) -> None:
        super().__init__(camera, easing)
        pts = list(points) if points is not None else []
        if len(pts) < 2:
            raise ValidationError(f"SplinePath needs at least 2 points, got {len(pts)}")
        self.points = [vec3(p, f"points[{i}]") for i, p in enumerate(pts)]
        self.focus = focus
        _focus_name(focus)
        self.samples = _samples(samples)

    def params(self) -> dict[str, Any]:
        """``points``, ``focus``, ``samples``."""
        return {
            "points": self.points,
            "focus": _focus_name(self.focus),
            "samples": self.samples,
        }


#: Backwards-compatible alias of :class:`OrbitAround`.
Orbit = OrbitAround

__all__ = [
    "CameraMove",
    "PanTo",
    "LookAt",
    "Dolly",
    "Zoom",
    "Follow",
    "FocusOn",
    "AutoFrame",
    "OrbitAround",
    "Orbit",
    "SplinePath",
]
