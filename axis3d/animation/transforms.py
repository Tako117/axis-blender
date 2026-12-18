"""Branch-Education-style geometric animations.

These depend on real geometry (component hierarchy, bounding boxes,
centroids) that only exists inside Blender. They compile to clips carrying
intent; the runner expands them against live ``bpy`` geometry.

Components may be declared explicitly on the :class:`~axis3d.core.bobject.BObject`;
if none are declared the runner discovers the object's mesh descendants, so
``engine.explode()`` works on a freshly loaded asset with no setup.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Union

from ..core.validation import in_range, non_negative, number, one_of, positive, vec3
from .base import Animation, Target, target_name

#: One target or several (for ``focus=``).
Focus = Union[Target, Sequence[Target], None]


def _components(target: Any) -> list[str]:
    """Declared component names (possibly empty: the runner discovers parts)."""
    names = getattr(target, "component_names", None)
    return list(names()) if callable(names) else []


def _names(focus: Focus) -> list[str]:
    if focus is None:
        return []
    items = focus if isinstance(focus, (list, tuple)) else [focus]
    return [target_name(i, "focus") for i in items]


class Explode(Animation):
    """Push every component radially away from the assembly centroid.

    The runner computes per-part centres and moves each part along the vector
    from the assembly centroid, in world space. ``1.0`` = assembled,
    ``2.0`` = twice as far from the centroid.

    Args:
        target: The assembly.
        factor: Separation factor (> 0).
        origin: Explosion origin; only ``"centroid"`` is supported.
        strength: Alias for ``factor`` (wins if given).
        easing: Easing name.

    Example:
        >>> scene.play(engine.explode(factor=2.5))  # doctest: +SKIP
    """

    clip_type = "explode"

    def __init__(
        self,
        target: Target,
        factor: float = 2.0,
        origin: str = "centroid",
        strength: float | None = None,
        easing: str = "ease_out",
    ) -> None:
        super().__init__(target, easing)
        self.factor = positive(strength if strength is not None else factor,
                               "strength" if strength is not None else "factor")
        self.origin = one_of(origin, ("centroid",), "origin")

    def params(self) -> dict[str, Any]:
        """``components``, ``factor``, ``origin``."""
        return {
            "components": _components(self.target),
            "factor": self.factor,
            "origin": self.origin,
        }


class Disassemble(Animation):
    """Separate components along an axis, sequentially or simultaneously.

    Parts are offset along ``axis`` with even ``spacing`` (world units), in
    world space. ``sequential=True`` peels them off one after another;
    ``sequential=False`` moves them at once.

    Args:
        target: The assembly.
        axis: ``"X"``, ``"Y"`` or ``"Z"``.
        spacing: Distance between neighbouring parts (may be negative).
        order: Explicit part order (names); default follows the layout.
        sequential: Stagger the parts.
        stagger: Fraction of the window over which starts are spread (0..1).
        easing: Easing name.
    """

    clip_type = "disassemble"

    def __init__(
        self,
        target: Target,
        axis: str = "Z",
        spacing: float = 1.5,
        order: Sequence[Target] | None = None,
        sequential: bool = True,
        stagger: float = 0.35,
        easing: str = "ease_in_out",
    ) -> None:
        super().__init__(target, easing)
        self.axis = one_of(str(axis).upper(), ("X", "Y", "Z"), "axis")
        self.spacing = number(spacing, "spacing")
        self.order = _names(list(order)) if order else None
        self.sequential = bool(sequential)
        self.stagger = in_range(stagger, 0.0, 1.0, "stagger")

    def params(self) -> dict[str, Any]:
        """``components``, ``order``, ``axis``, ``spacing``, ``sequential``, ``stagger``."""
        comps = _components(self.target)
        return {
            "components": comps,
            "order": self.order or comps,
            "axis": self.axis,
            "spacing": self.spacing,
            "sequential": self.sequential,
            "stagger": self.stagger if self.sequential else 0.0,
        }


class XRay(Animation):
    """Make the non-focused components translucent to reveal the internals.

    Each part gets a private copy of its material before anything is keyed,
    so the original materials are never modified (``restore=True``). Focused
    parts stay opaque and, with ``highlight=True``, glow; ``wireframe=True``
    grows a wireframe overlay on the dimmed parts.

    Args:
        target: The assembly.
        focus: Part(s) to keep opaque.
        opacity: Opacity of the other parts (0..1).
        highlight: Emissive highlight on the focused parts.
        wireframe: Wireframe overlay on the dimmed parts.
        restore: Keep the original materials untouched (always the case;
            kept for API compatibility).
        easing: Easing name.
        highlight_strength: Emission strength of the highlight (>= 0).
        highlight_color: Highlight colour (RGB 0..1).

    Example:
        >>> scene.play(engine.xray(focus=engine.part("piston"), highlight=True))  # doctest: +SKIP
    """

    clip_type = "xray"

    def __init__(
        self,
        target: Target,
        focus: Focus = None,
        opacity: float = 0.15,
        highlight: bool = False,
        wireframe: bool = False,
        restore: bool = True,
        easing: str = "ease_in_out",
        highlight_strength: float = 1.5,
        highlight_color: Sequence[float] = (1.0, 0.75, 0.35),
    ) -> None:
        super().__init__(target, easing)
        self.highlight_strength = non_negative(highlight_strength, "highlight_strength")
        self.highlight_color = vec3(highlight_color, "highlight_color")
        self.focus = focus
        _names(focus)  # validate early
        self.opacity = in_range(opacity, 0.0, 1.0, "opacity")
        self.highlight = bool(highlight)
        self.wireframe = bool(wireframe)
        self.restore = bool(restore)

    def params(self) -> dict[str, Any]:
        """Components, focus names and the look parameters."""
        return {
            "components": _components(self.target),
            "focus": _names(self.focus),
            "opacity": self.opacity,
            "highlight": self.highlight,
            "wireframe": self.wireframe,
            "restore": self.restore,
            "highlight_strength": self.highlight_strength,
            "highlight_color": self.highlight_color,
        }


class Highlight(Animation):
    """Emissive-highlight selected components (the rest are untouched).

    Args:
        target: The assembly (or a single part).
        focus: Part(s) to highlight; default all components.
        color: Emission colour (RGB 0..1).
        strength: Emission strength (>= 0).
        easing: Easing name.
    """

    clip_type = "highlight"

    def __init__(
        self,
        target: Target,
        focus: Focus = None,
        color: Sequence[float] = (1.0, 0.75, 0.35),
        strength: float = 1.5,
        easing: str = "ease_out",
    ) -> None:
        super().__init__(target, easing)
        self.focus = focus
        _names(focus)
        self.color = vec3(color, "color")
        self.strength = non_negative(strength, "strength")

    def params(self) -> dict[str, Any]:
        """Components, focus names, ``color`` and ``strength``."""
        return {
            "components": _components(self.target),
            "focus": _names(self.focus) or _components(self.target),
            "color": self.color,
            "strength": self.strength,
        }


class Wireframe(Animation):
    """Grow a wireframe overlay on components (a Wireframe modifier).

    Args:
        target: The assembly (or a single part).
        focus: Part(s) to wire; default all components.
        thickness: Wire thickness in world units (> 0).
        color: Wire colour (RGB 0..1).
        easing: Easing name.
    """

    clip_type = "wireframe"

    def __init__(
        self,
        target: Target,
        focus: Focus = None,
        thickness: float = 0.02,
        color: Sequence[float] = (0.1, 0.9, 1.0),
        easing: str = "ease_out",
    ) -> None:
        super().__init__(target, easing)
        self.focus = focus
        _names(focus)
        self.thickness = positive(thickness, "thickness")
        self.color = vec3(color, "color")

    def params(self) -> dict[str, Any]:
        """Components, focus names, ``thickness`` and ``color``."""
        return {
            "components": _components(self.target),
            "focus": _names(self.focus) or _components(self.target),
            "thickness": self.thickness,
            "color": self.color,
        }


__all__ = ["Explode", "Disassemble", "XRay", "Highlight", "Wireframe"]
