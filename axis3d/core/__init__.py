"""Authoring-side core: scene graph, objects, timeline, validation, logging.

The heavy submodules are imported lazily (PEP 562) so that the animation
package can import ``axis3d.core.easing`` & co. without importing
``axis3d.core.bobject``, which itself imports the animations.
"""
from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

from . import exceptions
from .exceptions import AxisError

if TYPE_CHECKING:
    from .bobject import BObject, Camera, Light
    from .logging import get_logger
    from .scene import Scene
    from .timeline import Clip, Timeline

_LAZY = {
    "Scene": ".scene",
    "BObject": ".bobject",
    "Camera": ".bobject",
    "Light": ".bobject",
    "Timeline": ".timeline",
    "Clip": ".timeline",
    "get_logger": ".logging",
}


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        value = getattr(importlib.import_module(_LAZY[name], __name__), name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted([*globals(), *_LAZY])


__all__ = ["AxisError", "BObject", "Camera", "Clip", "Light", "Scene", "Timeline", "exceptions", "get_logger"]
