"""Runtime context detection.

Axis runs in two distinct phases:

* **Authoring** (plain CPython): the user builds a ``Scene``, schedules
  animations, and the whole thing is serialized to a JSON spec. ``bpy`` is
  *not* required.
* **Execution** (inside ``blender --background``): the runner replays the spec
  against ``bpy``.

Nothing in the authoring graph imports ``bpy``. This module is the single gate
that tells the rest of the codebase which phase it is in.
"""
from __future__ import annotations

try:  # pragma: no cover - only true inside Blender
    import bpy as _bpy  # noqa: F401

    HAS_BPY = True
except Exception:
    HAS_BPY = False

__all__ = ["HAS_BPY"]
