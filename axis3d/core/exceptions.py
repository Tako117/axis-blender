"""Axis exception hierarchy.

Every error Axis raises on purpose derives from :class:`AxisError`, so
``except axis3d.AxisError`` catches all of them.
"""
from __future__ import annotations


class AxisError(Exception):
    """Base class for all Axis errors."""


class ValidationError(AxisError, ValueError):
    """An argument or scene configuration is invalid.

    Also a :class:`ValueError`, so generic ``except ValueError`` handlers work.
    """


class AssetError(AxisError):
    """An asset could not be located, imported, or reconstructed."""


class GeometryError(AxisError):
    """A geometry operation could not be performed."""


class MaterialError(AxisError):
    """A material operation failed."""


class TimelineError(AxisError):
    """Invalid timeline or animation scheduling."""


class RenderError(AxisError):
    """Rendering failed (Blender exited non-zero or could not start)."""


class BlenderNotFoundError(RenderError):
    """No Blender executable could be located."""


__all__ = [
    "AxisError",
    "ValidationError",
    "AssetError",
    "GeometryError",
    "MaterialError",
    "TimelineError",
    "RenderError",
    "BlenderNotFoundError",
]
