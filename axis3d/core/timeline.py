"""Timeline and the serializable :class:`Clip` it stores.

A ``Clip`` is the atomic unit the runner understands. Animations *compile*
into clips; the timeline holds them in time order and tracks the playhead. The
whole timeline serializes to plain dicts so it can cross the process boundary
into ``blender --background`` as JSON.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from .exceptions import TimelineError


@dataclass
class Clip:
    """One scheduled operation on the timeline.

    Attributes:
        type: Selects the applier inside the runner (e.g. ``"move_to"``).
        target: Name of the object the clip acts on.
        start_frame: First frame (absolute, 1-based like Blender).
        end_frame: Last frame (``>= start_frame``).
        params: Whatever the applier needs (JSON-serializable).
        easing: Easing name from :data:`axis3d.core.easing.EASINGS`.
    """

    type: str
    target: str
    start_frame: int
    end_frame: int
    params: dict[str, Any] = field(default_factory=dict)
    easing: str = "ease_in_out"

    def __post_init__(self) -> None:
        if self.end_frame < self.start_frame:
            raise TimelineError(
                f"clip '{self.type}' on '{self.target}' ends (frame {self.end_frame}) "
                f"before it starts (frame {self.start_frame})"
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for the scene spec."""
        return asdict(self)


class Timeline:
    """Ordered collection of clips plus a frame playhead.

    Args:
        fps: Frames per second used to convert seconds to frames.
    """

    def __init__(self, fps: int = 60) -> None:
        self.fps = fps
        self.clips: list[Clip] = []
        self._playhead: float = 1.0  # Blender frames start at 1

    # -- time conversion ---------------------------------------------------
    def seconds_to_frames(self, seconds: float) -> int:
        """Convert *seconds* to a frame count (at least 1)."""
        return max(1, round(seconds * self.fps))

    @property
    def playhead_frame(self) -> int:
        """Frame where the next ``play()`` starts."""
        return int(math.ceil(self._playhead))

    def advance(self, frames: int) -> None:
        """Move the playhead forward by *frames*."""
        self._playhead += frames

    # -- mutation ----------------------------------------------------------
    def add(self, clip: Clip) -> None:
        """Append one clip."""
        self.clips.append(clip)

    def extend(self, clips: list[Clip]) -> None:
        """Append several clips."""
        self.clips.extend(clips)

    # -- queries -----------------------------------------------------------
    @property
    def duration_frames(self) -> int:
        """Last frame used by any clip (1 for an empty timeline)."""
        if not self.clips:
            return max(1, self.playhead_frame - 1)
        return max(max(c.end_frame for c in self.clips), self.playhead_frame - 1)

    def to_dict(self) -> dict[str, Any]:
        """Serialize: ``fps``, ``duration_frames`` and clips sorted by start frame."""
        return {
            "fps": self.fps,
            "duration_frames": self.duration_frames,
            "clips": [c.to_dict() for c in sorted(self.clips, key=lambda c: c.start_frame)],
        }


__all__ = ["Clip", "Timeline"]
