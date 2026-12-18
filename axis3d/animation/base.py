"""Base class for all animation primitives.

An :class:`Animation` is a *keyframe generator*. It is bound to a
:class:`~axis3d.core.bobject.BObject` and knows how to compile itself into one
or more :class:`~axis3d.core.timeline.Clip` objects for an absolute frame
window. Animations never touch ``bpy``; they only emit data.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Union

from ..core import easing as _easing
from ..core.exceptions import ValidationError
from ..core.timeline import Clip

if TYPE_CHECKING:  # avoid import cycle at runtime
    from ..core.bobject import BObject

#: Something an animation can target or focus on: a BObject or its name.
Target = Union["BObject", str]


def target_name(target: Any, what: str = "target") -> str:
    """Name of *target* (a BObject or a non-empty string).

    Raises:
        ValidationError: If *target* is neither.
    """
    if isinstance(target, str):
        if not target:
            raise ValidationError(f"{what} name must not be empty")
        return target
    name = getattr(target, "name", None)
    if isinstance(name, str) and hasattr(target, "to_dict"):
        return name
    raise ValidationError(
        f"{what} must be a BObject (e.g. BObject.load(...), scene.camera, obj['Part']) "
        f"or an object name, got {type(target).__name__} {target!r}"
    )


class Animation:
    """Base class: one animation of one target.

    Args:
        target: The object to animate (a BObject or its name).
        easing: Easing name; see :data:`axis3d.core.easing.EASINGS`.

    Raises:
        ValidationError: Unknown easing or a target of the wrong type.
    """

    #: Clip ``type`` string the runner dispatches on. Subclasses must set this.
    clip_type: str = ""

    def __init__(self, target: Target, easing: str = "ease_in_out") -> None:
        target_name(target)
        self.target = target
        self.easing = _easing.validate(easing)

    # -- helpers -----------------------------------------------------------
    @property
    def target_name(self) -> str:
        """Name of the animated object."""
        return target_name(self.target)

    def params(self) -> dict[str, Any]:
        """Clip parameters for the runner (override in subclasses)."""
        return {}

    # -- compilation -------------------------------------------------------
    def compile(self, start_frame: int, end_frame: int) -> list[Clip]:
        """Lower this animation into timeline clips.

        The default emits a single clip of :attr:`clip_type`. Animations that
        fan out across sub-animations (groups) override this.

        Args:
            start_frame: First frame of the window.
            end_frame: Last frame of the window.

        Returns:
            The clips to add to the timeline.
        """
        if not self.clip_type:
            raise NotImplementedError(f"{type(self).__name__} must set clip_type or override compile()")
        return [
            Clip(
                type=self.clip_type,
                target=self.target_name,
                start_frame=start_frame,
                end_frame=end_frame,
                params=self.params(),
                easing=self.easing,
            )
        ]

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.target_name!r})"


__all__ = ["Animation", "Target", "target_name"]
