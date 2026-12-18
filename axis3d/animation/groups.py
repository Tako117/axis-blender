"""Composable animation groups.

These mirror Manim's ``AnimationGroup`` / ``LaggedStart`` / ``Succession``.
A group is itself an :class:`~axis3d.animation.base.Animation`, so it can be
passed straight to ``scene.play(...)`` or nested inside another group. When
compiled it spreads its members across its frame window according to
``lag_ratio``.
"""
from __future__ import annotations

from ..core.exceptions import ValidationError
from ..core.timeline import Clip
from ..core.validation import in_range
from .base import Animation


class AnimationGroup(Animation):
    """Play several animations within one ``play()`` window.

    ``lag_ratio`` controls the stagger, exactly as in Manim:

    * ``0.0``: all members start at the same frame (parallel).
    * ``1.0``: each member starts when the previous one ends (sequential).
    * in between: an overlapping cascade.

    Args:
        *animations: Member animations (groups may be nested).
        lag_ratio: Stagger between members, 0..1.

    Raises:
        ValidationError: No members, a member that is not an Animation, or a
            ``lag_ratio`` outside 0..1.

    Example:
        >>> scene.play(AnimationGroup(FadeIn(a), FadeIn(b), lag_ratio=0.5))  # doctest: +SKIP
    """

    def __init__(self, *animations: Animation, lag_ratio: float = 0.0) -> None:
        if not animations:
            raise ValidationError(f"{type(self).__name__} requires at least one animation")
        for i, anim in enumerate(animations):
            if not isinstance(anim, Animation):
                raise ValidationError(
                    f"{type(self).__name__} member {i} must be an Animation, got {type(anim).__name__} "
                    f"{anim!r} (did you pass an object instead of e.g. FadeIn(obj)?)"
                )
        self.animations: list[Animation] = list(animations)
        self.lag_ratio = in_range(lag_ratio, 0.0, 1.0, "lag_ratio")
        # Reuse the first member's target purely so base attributes are valid.
        super().__init__(self.animations[0].target, self.animations[0].easing)

    def compile(self, start_frame: int, end_frame: int) -> list[Clip]:
        """Distribute the members over ``[start_frame, end_frame]``.

        Member length is chosen so that the last member still ends at
        ``end_frame``.
        """
        n = len(self.animations)
        span = max(end_frame - start_frame, 1)
        member = span / (1.0 + (n - 1) * self.lag_ratio)
        clips: list[Clip] = []
        for i, anim in enumerate(self.animations):
            s = start_frame + int(round(i * self.lag_ratio * member))
            e = min(end_frame, s + int(round(member)))
            if e <= s:
                e = s + 1
            clips.extend(anim.compile(s, e))
        return clips

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(map(repr, self.animations))}, lag_ratio={self.lag_ratio})"


class LaggedStart(AnimationGroup):
    """A cascade where members start shortly after one another.

    Args:
        *animations: Member animations.
        lag_ratio: Stagger between members (default 0.15).
    """

    def __init__(self, *animations: Animation, lag_ratio: float = 0.15) -> None:
        super().__init__(*animations, lag_ratio=lag_ratio)


class Succession(AnimationGroup):
    """Members play strictly one after another (``lag_ratio=1``).

    Args:
        *animations: Member animations.
    """

    def __init__(self, *animations: Animation) -> None:
        super().__init__(*animations, lag_ratio=1.0)


__all__ = ["AnimationGroup", "LaggedStart", "Succession"]
