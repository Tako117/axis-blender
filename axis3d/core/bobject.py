"""The object abstraction.

``BObject`` is a declarative handle to a Blender object (or an assembly of
named components). Its methods do **not** mutate anything: as in Manim, they
*return animations* to hand to ``scene.play(...)``.

    engine = BObject.load("engine.glb")
    scene.play(engine.explode())
    scene.play(engine.part("piston").fade_out())
"""
from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..animation.base import Animation
from ..animation.primitives import FadeIn, FadeOut, MoveBy, MoveTo, RotateTo, ScaleTo
from ..animation.transforms import Disassemble, Explode, Focus, Highlight, Wireframe, XRay
from .exceptions import AssetError, ValidationError
from .validation import positive, suggest, vec3

if TYPE_CHECKING:
    from ..rendering.bridge import RenderBridge

#: File extensions :meth:`BObject.load` accepts.
SUPPORTED_FORMATS = (".glb", ".gltf", ".obj", ".stl", ".fbx", ".blend")

#: Part names of the procedural stand-in engine the runner builds for a
#: BObject with no asset and no declared components (mirrors the runner).
ENGINE_STANDIN_PARTS = (
    "Block", "CylinderHead", "Camshaft", "Crankshaft", "Flywheel",
    "Piston_1", "Piston_2", "Piston_3", "Piston_4",
)

#: Separator in the names produced by :meth:`BObject.part`.
PART_SEP = "::part::"

# (absolute path, mtime) -> inspection rows; avoids re-running Blender.
_INSPECTION_CACHE: dict[tuple[str, float], list[dict[str, Any]]] = {}


class BObject:
    """A model, or a single component of one, addressable by name.

    Args:
        name: Object name in the scene.
        source: Asset file (prefer :meth:`load`). ``None`` builds a procedural
            stand-in: one primitive per declared component, or a small engine
            when there are no components.
        components: Part names to address explicitly.
        location: World location ``(x, y, z)``.
        rotation: Euler rotation in degrees.
        scale: Scale ``(sx, sy, sz)``.
        parent: Owning assembly (set for component handles).

    Example:
        >>> rig = BObject("Rig", components=["A", "B"])
        >>> rig["A"].name
        'A'
    """

    def __init__(
        self,
        name: str,
        source: str | None = None,
        components: Iterable[str] | None = None,
        location: Sequence[float] = (0.0, 0.0, 0.0),
        rotation: Sequence[float] = (0.0, 0.0, 0.0),
        scale: Sequence[float] = (1.0, 1.0, 1.0),
        parent: BObject | None = None,
    ) -> None:
        if not isinstance(name, str) or not name:
            raise ValidationError(f"BObject name must be a non-empty string, got {name!r}")
        if source is not None and not isinstance(source, (str, os.PathLike)):
            raise ValidationError(f"source must be a file path, got {type(source).__name__}")
        self.name = name
        self.source = str(source) if source is not None else None
        self.location = vec3(location, "location")
        self.rotation = vec3(rotation, "rotation")  # euler degrees
        self.scale = vec3(scale, "scale")
        self.parent = parent
        #: Asset normalization (see :meth:`load`); None = default behaviour.
        self.normalize: bool | None = None
        self._components: dict[str, BObject] = {}
        # handles looked up on demand; kept apart so they don't narrow which
        # parts explode()/disassemble()/xray() act on
        self._handles: dict[str, BObject] = {}
        if components is not None:
            if isinstance(components, str):
                raise ValidationError("components must be a list of names, e.g. ['Piston', 'Crank'], not a string")
            for comp in components:
                if not isinstance(comp, str) or not comp:
                    raise ValidationError(f"component names must be non-empty strings, got {comp!r}")
                self._components[comp] = BObject(name=comp, parent=self)

    # -- construction ------------------------------------------------------
    @classmethod
    def load(
        cls,
        path: str | os.PathLike[str],
        name: str | None = None,
        components: Iterable[str] | None = None,
        location: Sequence[float] = (0.0, 0.0, 0.0),
        rotation: Sequence[float] = (0.0, 0.0, 0.0),
        scale: Sequence[float] = (1.0, 1.0, 1.0),
        normalize: bool | None = None,
        fallback: bool = False,
    ) -> BObject:
        """Create a :class:`BObject` bound to an asset file.

        Supported formats: GLB, GLTF, OBJ, STL, FBX, and Blender's own .blend.
        The asset's hierarchy, pivots, parenting and materials are rebuilt by
        the runner at render time. If ``components`` is omitted, geometric
        animations discover the asset's mesh parts automatically.

        Args:
            path: Asset file. Relative paths resolve against the current directory.
            name: Object name in the scene (default: the file stem).
            components: Part names to address explicitly (optional).
            location: World location of the asset.
            rotation: Euler rotation in degrees.
            scale: Scale. A non-default scale turns normalization off unless
                ``normalize=True``, in which case it multiplies the normalized size.
            normalize: Rescale the asset so its bounding sphere has radius ~2.2
                and is centred on ``location``. ``None`` (default) means on,
                unless an explicit ``scale`` is given; ``False`` keeps the
                asset's own size.
            fallback: If the file is missing, build a procedural stand-in
                instead of raising.

        Returns:
            The new object handle.

        Raises:
            ValidationError: Unsupported file extension or bad arguments.
            AssetError: The file does not exist (and ``fallback`` is False).

        Example:
            >>> engine = BObject.load("assets/engine.glb", fallback=True)
            >>> engine.name
            'engine'
        """
        if not isinstance(path, (str, os.PathLike)) or not str(path):
            raise ValidationError(f"BObject.load expects a file path, got {path!r}")
        p = Path(path).expanduser()
        ext = p.suffix.lower()
        if ext not in SUPPORTED_FORMATS:
            raise ValidationError(
                f"unsupported asset format {ext or '(no extension)'!r} for {str(p)!r}. "
                f"Supported formats: {', '.join(SUPPORTED_FORMATS)}"
            )
        if not p.exists() and not fallback:
            raise AssetError(
                f"asset not found: {str(p.resolve())!r}. Check the path (relative paths start at "
                f"{str(Path.cwd())!r}). Supported formats: {', '.join(SUPPORTED_FORMATS)}. "
                "Pass fallback=True to render a procedural stand-in instead."
            )
        if normalize is not None and not isinstance(normalize, bool):
            raise ValidationError(f"normalize must be True, False or None, got {normalize!r}")
        obj = cls(
            name=name or p.stem or "Object",
            source=str(p),
            components=components,
            location=location,
            rotation=rotation,
            scale=scale,
        )
        obj.normalize = normalize
        return obj

    # -- part discovery ----------------------------------------------------
    @property
    def root(self) -> BObject:
        """The top-level assembly this handle belongs to."""
        node = self
        while node.parent is not None:
            node = node.parent
        return node

    def _inspection(self, refresh: bool = False, bridge: RenderBridge | None = None) -> list[dict[str, Any]]:
        """Object rows of the asset (cached per file + mtime). Runs Blender once."""
        root = self.root
        assert root.source is not None
        path = Path(root.source).resolve()
        key = (str(path), path.stat().st_mtime)
        if refresh or key not in _INSPECTION_CACHE:
            from ..rendering.bridge import RenderBridge

            data = (bridge or RenderBridge()).inspect(path)
            _INSPECTION_CACHE[key] = list(data.get("objects", []))
        return _INSPECTION_CACHE[key]

    def _cached_inspection(self) -> list[dict[str, Any]] | None:
        root = self.root
        if not root.source or not Path(root.source).exists():
            return None
        path = Path(root.source).resolve()
        return _INSPECTION_CACHE.get((str(path), path.stat().st_mtime))

    def _procedural_parts(self) -> list[str] | None:
        """Part names when they are known without Blender (procedural stand-ins)."""
        root = self.root
        if root.source and Path(root.source).exists():
            return None
        return root.component_names() or list(ENGINE_STANDIN_PARTS)

    def known_names(self) -> list[str] | None:
        """Every addressable object name, if known without running Blender.

        Known for procedural stand-ins, and for assets after :meth:`parts`
        has inspected them; otherwise ``None``.
        """
        root = self.root
        procedural = self._procedural_parts()
        if procedural is not None:
            return [root.name, *procedural]
        rows = self._cached_inspection()
        if rows is None:
            return None
        return [root.name, *(r["name"] for r in rows), *root.component_names()]

    def parts(self, refresh: bool = False, bridge: RenderBridge | None = None) -> list[str]:
        """Names of the mesh parts that explode / disassemble / x-ray act on.

        For a loaded asset this runs a lightweight inspection pass in Blender
        (import only, no render) the first time and caches the result per
        file. For procedural stand-ins no Blender is needed.

        Args:
            refresh: Re-inspect even if a cached result exists.
            bridge: Bridge to use (default: a new :class:`RenderBridge`).

        Returns:
            Part names in hierarchy order. For a component handle: the
            meshes under that component.

        Raises:
            BlenderNotFoundError: The asset needs inspecting and Blender is missing.
            RenderError: Blender could not load the asset.

        Example:
            >>> BObject("Rig", components=["A", "B"]).parts()
            ['A', 'B']
        """
        procedural = self._procedural_parts()
        if procedural is not None:
            if self.parent is None:
                return list(procedural)
            return [self.name] if self.name in procedural else []
        rows = self._inspection(refresh=refresh, bridge=bridge)
        if self.parent is None:
            return [r["name"] for r in rows if r.get("type") == "MESH"]
        # meshes under the component (or the component itself)
        start = next((i for i, r in enumerate(rows) if r["name"] == self.name), None)
        if start is None:
            return []
        depth = rows[start]["depth"]
        out = [rows[start]["name"]] if rows[start].get("type") == "MESH" else []
        for r in rows[start + 1:]:
            if r["depth"] <= depth:
                break
            if r.get("type") == "MESH":
                out.append(r["name"])
        return out

    # -- component access --------------------------------------------------
    def __getitem__(self, name: str) -> BObject:
        """Handle to the component or part called *name* (exact name).

        Raises:
            ValidationError: *name* is not a string, or the parts are known
                (procedural stand-in or after :meth:`parts`) and none is
                called *name*; the message suggests the closest names.
        """
        if not isinstance(name, str) or not name:
            raise ValidationError(f"component name must be a non-empty string, got {name!r}")
        if name in self._components:
            return self._components[name]
        if name not in self._handles:
            known = self.known_names()
            if known is not None and name not in known:
                raise ValidationError(
                    f"'{self.name}' has no component named {name!r}.{suggest(name, known)} "
                    f"Known parts: {', '.join(known[1:]) or '(none)'}"
                )
            self._handles[name] = BObject(name=name, parent=self)
        return self._handles[name]

    def component(self, name: str) -> BObject:
        """Same as ``obj[name]``."""
        return self[name]

    def part(self, name_substring: str) -> BObject:
        """Handle to the part whose name contains *name_substring* (any case).

        The match is made by the runner against the loaded asset's objects:
        exact names win, then meshes, then natural sort order (so
        ``part("piston")`` is ``Piston_1``). Use :meth:`parts` to list names.

        Args:
            name_substring: Case-insensitive substring of the part name.

        Returns:
            A handle usable anywhere a part is expected.

        Raises:
            ValidationError: Empty substring, or the parts are known and none
                contains it (the message suggests the closest names).
        """
        if not isinstance(name_substring, str) or not name_substring:
            raise ValidationError("part() needs a non-empty name substring, e.g. engine.part('piston')")
        known = self.known_names()
        if known is not None and not any(name_substring.lower() in k.lower() for k in known):
            raise ValidationError(
                f"no part of '{self.name}' contains {name_substring!r}.{suggest(name_substring, known)} "
                f"Known parts: {', '.join(known[1:]) or '(none)'}"
            )
        key = f"{self.name}{PART_SEP}{name_substring}"
        if key not in self._handles:
            self._handles[key] = BObject(name=key, parent=self)
        return self._handles[key]

    def component_names(self) -> list[str]:
        """Names of the explicitly declared components."""
        return list(self._components.keys())

    @property
    def is_component(self) -> bool:
        """True for a part handle inside an assembly."""
        return self.parent is not None

    # -- transform / visibility animations ---------------------------------
    def fade_in(self, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.FadeIn`."""
        return FadeIn(self, **kw)

    def fade_out(self, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.FadeOut`."""
        return FadeOut(self, **kw)

    def move_to(self, location: Sequence[float], **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.MoveTo`."""
        return MoveTo(self, location, **kw)

    def move_by(self, offset: Sequence[float], **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.MoveBy`."""
        return MoveBy(self, offset, **kw)

    def rotate_to(self, euler_degrees: Sequence[float], **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.RotateTo`."""
        return RotateTo(self, euler_degrees, **kw)

    def scale_to(self, factor: float | Sequence[float], **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.primitives.ScaleTo`."""
        return ScaleTo(self, factor, **kw)

    # -- geometric animations ----------------------------------------------
    def explode(self, factor: float = 2.0, origin: str = "centroid", **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.transforms.Explode`."""
        return Explode(self, factor=factor, origin=origin, **kw)

    def disassemble(self, axis: str = "Z", spacing: float = 1.5, sequential: bool = True, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.transforms.Disassemble`."""
        return Disassemble(self, axis=axis, spacing=spacing, sequential=sequential, **kw)

    def xray(self, focus: Focus = None, opacity: float = 0.15, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.transforms.XRay`."""
        return XRay(self, focus=focus, opacity=opacity, **kw)

    def highlight(self, focus: Focus = None, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.transforms.Highlight`."""
        return Highlight(self, focus=focus, **kw)

    def wireframe(self, focus: Focus = None, **kw: Any) -> Animation:
        """Shortcut for :class:`~axis3d.animation.transforms.Wireframe`."""
        return Wireframe(self, focus=focus, **kw)

    # -- serialization -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Serialize for the scene spec."""
        return {
            "kind": self.__class__.__name__.lower(),
            "name": self.name,
            "source": self.source,
            "location": self.location,
            "rotation": self.rotation,
            "scale": self.scale,
            "components": self.component_names(),
            "normalize": self.normalize,
        }

    def __repr__(self) -> str:
        src = f", source={self.source!r}" if self.source else ""
        return f"{type(self).__name__}({self.name!r}{src})"


class Camera(BObject):
    """The scene camera.

    Initial auto-framing is on by default: the runner fits every subject into
    the first frame. Giving a ``location`` (here or by assigning
    ``camera.location`` later) turns it off, unless ``auto_frame`` is given
    explicitly.

    Args:
        name: Camera name.
        location: Camera location; ``None`` = default and auto-framed.
        focal_length: Lens in millimetres.
        look_at: Point the camera aims at initially.
        auto_frame: Force initial auto-framing on or off.
    """

    DEFAULT_LOCATION = (8.0, -8.0, 5.0)
    _auto_frame: bool | None

    @property
    def location(self) -> list[float]:
        """Camera location; assigning it turns initial auto-framing off."""
        return self._location

    @location.setter
    def location(self, value: Sequence[float]) -> None:
        self._location = vec3(value, "location")
        if getattr(self, "_initialised", False):
            self._auto_frame = False

    @property
    def auto_frame(self) -> bool:
        """Whether the runner fits the subjects into the first frame."""
        return True if self._auto_frame is None else bool(self._auto_frame)

    @auto_frame.setter
    def auto_frame(self, value: bool | None) -> None:
        self._auto_frame = value

    def __init__(
        self,
        name: str = "AxisCamera",
        location: Sequence[float] | None = None,
        focal_length: float = 50.0,
        look_at: Sequence[float] | None = (0.0, 0.0, 0.0),
        auto_frame: bool | None = None,
    ) -> None:
        self._auto_frame = auto_frame
        super().__init__(name=name, location=location if location is not None else self.DEFAULT_LOCATION)
        # an explicit location means the user placed the camera: don't re-frame it
        if location is not None and auto_frame is None:
            self._auto_frame = False
        self.focal_length = positive(focal_length, "focal_length")
        self.look_at = vec3(look_at, "look_at") if look_at is not None else None
        self._initialised = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize, adding ``focal_length``, ``look_at`` and ``auto_frame``."""
        d = super().to_dict()
        d.update({"focal_length": self.focal_length, "look_at": self.look_at, "auto_frame": self.auto_frame})
        return d


#: Light types Blender supports.
LIGHT_TYPES = ("AREA", "SUN", "POINT", "SPOT")


class Light(BObject):
    """A light (AREA / SUN / POINT / SPOT).

    Args:
        name: Light name.
        light_type: One of :data:`LIGHT_TYPES`.
        location: Light location.
        energy: Power in watts (W/m² for SUN).
        size: Emitter size (AREA) or soft radius (POINT/SPOT).
        color: RGB colour, 0..1.
        look_at: Point the light aims at.
    """

    def __init__(
        self,
        name: str,
        light_type: str = "AREA",
        location: Sequence[float] = (0.0, 0.0, 5.0),
        energy: float = 1000.0,
        size: float = 5.0,
        color: Sequence[float] = (1.0, 1.0, 1.0),
        look_at: Sequence[float] | None = (0.0, 0.0, 0.0),
    ) -> None:
        super().__init__(name=name, location=location)
        ltype = str(light_type).upper()
        if ltype not in LIGHT_TYPES:
            raise ValidationError(f"light_type must be one of {list(LIGHT_TYPES)}, got {light_type!r}."
                                  f"{suggest(str(light_type), LIGHT_TYPES)}")
        self.light_type = ltype
        self.energy = positive(energy, "energy")
        self.size = positive(size, "size")
        self.color = vec3(color, "color")
        self.look_at = vec3(look_at, "look_at") if look_at is not None else None

    def to_dict(self) -> dict[str, Any]:
        """Serialize, adding the light parameters."""
        d = super().to_dict()
        d.update(
            {
                "light_type": self.light_type,
                "energy": self.energy,
                "size": self.size,
                "color": self.color,
                "look_at": self.look_at,
            }
        )
        return d


__all__ = ["BObject", "Camera", "Light", "SUPPORTED_FORMATS", "ENGINE_STANDIN_PARTS", "LIGHT_TYPES"]
