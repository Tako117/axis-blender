"""The Animation Manager.

Places animations on the timeline. Given a set of animations and a
``run_time``, it computes the absolute frame window, applies an optional
``lag_ratio`` stagger (as in Manim), compiles each animation to clips, and
advances the playhead.
"""
from __future__ import annotations

from collections.abc import Iterable

from ..core.exceptions import ValidationError
from ..core.timeline import Clip, Timeline
from ..core.validation import non_negative, positive
from .base import Animation


class AnimationManager:
    """Schedules animations onto a :class:`~axis3d.core.timeline.Timeline`.

    Args:
        timeline: The timeline to fill.
    """

    def __init__(self, timeline: Timeline) -> None:
        self.timeline = timeline

    def play(
        self,
        animations: Iterable[Animation],
        run_time: float = 1.0,
        lag_ratio: float = 0.0,
    ) -> None:
        """Schedule *animations* starting at the playhead.

        Each animation lasts ``run_time`` seconds; with ``lag_ratio`` > 0 each
        one starts ``lag_ratio * run_time`` after the previous one. The
        playhead moves to the end of the last animation.

        Args:
            animations: Animations to play together.
            run_time: Duration of each animation in seconds (> 0).
            lag_ratio: Stagger between successive animations (>= 0).

        Raises:
            ValidationError: A non-Animation argument or a bad timing value.
        """
        anims: list[object] = list(animations)  # checked at runtime: users pass anything
        run_time = positive(run_time, "run_time")
        lag_ratio = non_negative(lag_ratio, "lag_ratio")
        for i, anim in enumerate(anims):
            if not isinstance(anim, Animation):
                hint = ""
                if hasattr(anim, "to_dict") and hasattr(anim, "name"):
                    hint = " Pass an animation such as FadeIn(obj) or obj.explode(), not the object itself."
                raise ValidationError(
                    f"scene.play() argument {i + 1} must be an Animation, got {type(anim).__name__} {anim!r}.{hint}"
                )
        checked = [a for a in anims if isinstance(a, Animation)]
        if not checked:
            self.wait(run_time)
            return

        start = self.timeline.playhead_frame
        dur = self.timeline.seconds_to_frames(run_time)
        lag_frames = round(lag_ratio * dur)

        last_end = start + dur
        for i, anim in enumerate(checked):
            s = start + lag_frames * i
            e = s + dur
            clips: list[Clip] = anim.compile(s, e)
            self.timeline.extend(clips)
            last_end = max(last_end, e)

        self.timeline.advance(last_end - start)

    def wait(self, seconds: float) -> None:
        """Advance the playhead by *seconds* without adding clips.

        Raises:
            ValidationError: If *seconds* is not a positive number.
        """
        self.timeline.advance(self.timeline.seconds_to_frames(positive(seconds, "seconds")))


__all__ = ["AnimationManager"]
