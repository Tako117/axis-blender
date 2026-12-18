"""Easing curves.

Axis animates by writing two keyframes (start, end) and letting Blender's
F-curve interpolation do the in-betweening, with no per-frame sampling. Each
named easing maps to an ``(interpolation, easing)`` pair from Blender's
keyframe enums. The runner keeps a mirrored copy of this table (it cannot
import Axis inside Blender); a unit test keeps the two in sync.
"""
from __future__ import annotations

from .exceptions import ValidationError
from .validation import suggest

#: name -> (Keyframe.interpolation, Keyframe.easing)
EASINGS: dict[str, tuple[str, str]] = {
    "linear": ("LINEAR", "AUTO"),
    "ease_in": ("SINE", "EASE_IN"),
    "ease_out": ("SINE", "EASE_OUT"),
    "ease_in_out": ("SINE", "EASE_IN_OUT"),
    "smooth": ("BEZIER", "AUTO"),
    "quad_out": ("QUAD", "EASE_OUT"),
    "cubic_in_out": ("CUBIC", "EASE_IN_OUT"),
    "expo_out": ("EXPO", "EASE_OUT"),
    "back_out": ("BACK", "EASE_OUT"),
    "bounce_out": ("BOUNCE", "EASE_OUT"),
    "elastic_out": ("ELASTIC", "EASE_OUT"),
}

DEFAULT_EASING = "ease_in_out"


def validate(name: str) -> str:
    """Check that *name* is a known easing.

    Args:
        name: Easing name, e.g. ``"ease_in_out"``.

    Returns:
        The name, unchanged.

    Raises:
        ValidationError: Listing every valid name (and the closest match).
    """
    if not isinstance(name, str) or name not in EASINGS:
        hint = suggest(name, EASINGS) if isinstance(name, str) else ""
        raise ValidationError(
            f"unknown easing {name!r}.{hint} Valid easings: {', '.join(EASINGS)}"
        )
    return name


def resolve(name: str | None) -> tuple[str, str]:
    """Return the ``(interpolation, easing)`` enum pair for *name*.

    ``None`` means :data:`DEFAULT_EASING`.

    Raises:
        ValidationError: If *name* is not a known easing.
    """
    return EASINGS[validate(name or DEFAULT_EASING)]


__all__ = ["EASINGS", "DEFAULT_EASING", "resolve", "validate"]
