"""The Scene.

Top-level authoring surface. Holds the scene graph (objects, lights, camera,
world/environment), owns the timeline + animation manager, and hands the
assembled spec to the render bridge.

    scene = Scene()
    engine = BObject.load("engine.glb")
    scene.add(engine)
    scene.play(FadeIn(engine))
    scene.render()
"""
from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..animation.base import Animation
from ..animation.manager import AnimationManager
from ..rendering.bridge import RenderBridge
from ..rendering.settings import DEFAULT_QUALITY, QUALITY_PRESETS, RenderSettings, resolve_quality
from .bobject import BObject, Camera, Light
from .exceptions import AssetError, ValidationError
from .logging import get_logger
from .timeline import Timeline
from .validation import non_negative, one_of, positive, vec3

log = get_logger("scene")

_FORMAT_BY_SUFFIX = {".mp4": "MP4", ".webm": "WEBM", ".mkv": "MKV"}

#: Version of the scene-spec schema written by :meth:`Scene.to_dict`.
SPEC_VERSION = 1


class Scene:
    """Authoring root for an Axis animation.

    Holds the objects, lights, camera and world, owns the timeline, and
    renders through Blender.

    Args:
        fps: Frames per second.
        resolution: Output size ``(width, height)`` at 100 %.
        engine: ``"CYCLES"`` or ``"EEVEE"``.
        samples: Default sample count (quality presets override it).
        background: World colour (RGB 0..1).
        transparent_film: Render with a transparent background.

    Example:
        >>> scene = Scene(fps=30)
        >>> rig = BObject("Rig", components=["A", "B"])
        >>> _ = scene.add(rig).play(rig.fade_in(), run_time=1.0)
        >>> scene.timeline.duration_frames
        31
    """

    def __init__(
        self,
        fps: int = 60,
        resolution: tuple[int, int] = (1920, 1080),
        engine: str = "CYCLES",
        samples: int = 128,
        background: Sequence[float] = (0.02, 0.02, 0.03),
        transparent_film: bool = False,
    ) -> None:
        if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
            raise ValidationError(f"fps must be a positive integer, got {fps!r}")
        self.timeline = Timeline(fps=fps)
        self.manager = AnimationManager(self.timeline)
        self.settings = RenderSettings(
            resolution=resolution,
            fps=fps,
            engine=engine,
            samples=int(positive(samples, "samples")),
            transparent_film=transparent_film,
        )
        self.background = vec3(background, "background")
        self._environment: dict[str, Any] = {}
        self._studio: dict[str, Any] | None = None
        self.objects: list[BObject] = []
        self.lights: list[Light] = []
        self.camera: Camera = Camera()
        self._bridge: RenderBridge | None = None
        self._auto_illuminate = True

    @property
    def bridge(self) -> RenderBridge:
        """The :class:`RenderBridge` used by :meth:`render` (created on first use)."""
        if self._bridge is None:
            self._bridge = RenderBridge()
        return self._bridge

    @bridge.setter
    def bridge(self, value: RenderBridge) -> None:
        self._bridge = value

    # -- scene graph -------------------------------------------------------
    def add(self, *objs: BObject) -> Scene:
        """Add objects to the scene.

        Raises:
            ValidationError: An argument is not a BObject, or its name is
                already used in this scene.
        """
        for o in objs:
            if not isinstance(o, BObject) or isinstance(o, (Camera, Light)):
                hint = " Use add_light() for lights." if isinstance(o, Light) else ""
                raise ValidationError(f"Scene.add expects BObject instances, got {type(o).__name__} {o!r}.{hint}")
            if any(x.name == o.name for x in self.objects):
                raise ValidationError(f"an object named {o.name!r} is already in the scene; pass name=... to load()")
            self.objects.append(o)
        return self

    def add_light(self, light: Light) -> Scene:
        """Add a light (turns automatic illumination off).

        Raises:
            ValidationError: If *light* is not a :class:`Light`.
        """
        if not isinstance(light, Light):
            raise ValidationError(f"add_light expects a Light, got {type(light).__name__}")
        self.lights.append(light)
        self._auto_illuminate = False
        return self

    def set_camera(self, camera: Camera) -> Scene:
        """Replace the scene camera.

        Raises:
            ValidationError: If *camera* is not a :class:`Camera`.
        """
        if not isinstance(camera, Camera):
            raise ValidationError(f"set_camera expects a Camera, got {type(camera).__name__}")
        self.camera = camera
        return self

    # -- lighting ----------------------------------------------------------
    def setup_lighting(self, target: Sequence[float] = (0.0, 0.0, 0.0)) -> Scene:
        """Conventional three-point studio rig (key, fill, rim) aimed at *target*."""
        t = vec3(target, "target")
        self.lights = [
            Light("Key", "AREA", location=(6, -6, 7), energy=1400, size=6, look_at=t),
            Light("Fill", "AREA", location=(-7, -3, 4), energy=500, size=8, look_at=t),
            Light("Rim", "AREA", location=(0, 7, 6), energy=900, size=4, look_at=t),
        ]
        self._auto_illuminate = False
        return self

    def cinematic_lighting(self, target: Sequence[float] = (0.0, 0.0, 0.0)) -> Scene:
        """Warm key, cool fill, bright rim and a soft sun: a moodier preset."""
        t = vec3(target, "target")
        self.lights = [
            Light("Key", "AREA", location=(7, -5, 6), energy=1600, size=5, color=(1.0, 0.92, 0.82), look_at=t),
            Light("Fill", "AREA", location=(-8, -2, 3), energy=350, size=9, color=(0.78, 0.85, 1.0), look_at=t),
            Light("Rim", "AREA", location=(-1, 8, 7), energy=1300, size=3, color=(1.0, 1.0, 1.0), look_at=t),
            Light("Sun", "SUN", location=(4, 4, 12), energy=2.0, color=(1.0, 0.97, 0.9), look_at=t),
        ]
        self._auto_illuminate = False
        return self

    def add_sun(self, direction: Sequence[float] = (4, 4, 12), energy: float = 3.0,
                target: Sequence[float] = (0, 0, 0)) -> Scene:
        """Add a sun placed at *direction*, shining toward *target*.

        Args:
            direction: Where the sun sits relative to the target.
            energy: Strength in W/m².
            target: Point the sun aims at.
        """
        self.lights.append(Light("Sun", "SUN", location=direction, energy=energy, look_at=vec3(target, "target")))
        self._auto_illuminate = False
        return self

    def set_environment(
        self,
        hdri: str | os.PathLike[str] | None = None,
        strength: float = 1.0,
        color: Sequence[float] | None = None,
    ) -> Scene:
        """Configure the world: an HDRI image and/or a background colour.

        Args:
            hdri: Equirectangular image (.hdr, .exr, .png, .jpg). Relative
                paths resolve against the current directory.
            strength: World light strength (> 0).
            color: Background colour (RGB 0..1) used without an HDRI.

        Raises:
            AssetError: The HDRI file does not exist.
        """
        if hdri is not None:
            if not Path(hdri).expanduser().exists():
                raise AssetError(f"HDRI not found: {str(Path(hdri).expanduser().resolve())!r}")
            hdri = str(hdri)
        self._environment = {"hdri": hdri, "strength": positive(strength, "strength")}
        if color is not None:
            self.background = vec3(color, "color")
        return self

    def set_studio(
        self,
        floor: bool = True,
        floor_color: Sequence[float] = (0.05, 0.05, 0.06),
        roughness: float = 0.35,
    ) -> Scene:
        """Studio look: a slightly glossy ground plane and soft shadows.

        The floor follows the lowest part (it sinks with exploded parts) and
        is ignored by camera framing.
        """
        self._studio = {
            "floor": bool(floor),
            "floor_color": vec3(floor_color, "floor_color"),
            "roughness": min(non_negative(roughness, "roughness"), 1.0),
        }
        self.settings.soft_shadows = True
        return self

    # -- timeline ----------------------------------------------------------
    def play(self, *animations: Animation, run_time: float = 1.0, lag_ratio: float = 0.0) -> Scene:
        """Play animations together, starting at the playhead.

        Args:
            *animations: Animations (or groups) to play.
            run_time: Seconds each animation lasts.
            lag_ratio: Stagger between them (0 = together).

        Raises:
            ValidationError: An argument is not an Animation, or bad timing.

        Example:
            >>> scene.play(FadeIn(engine), run_time=1.5)  # doctest: +SKIP
        """
        self.manager.play(animations, run_time=run_time, lag_ratio=lag_ratio)
        return self

    def wait(self, seconds: float = 1.0) -> Scene:
        """Hold for *seconds* (also extends the video if it is at the end)."""
        self.manager.wait(seconds)
        return self

    # -- serialization -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """The scene spec the runner consumes (plain JSON-serializable data)."""
        return {
            "version": SPEC_VERSION,
            "world": {
                "background": self.background,
                "hdri": self._environment.get("hdri"),
                "strength": self._environment.get("strength", 1.0),
                "auto_illuminate": self._auto_illuminate and not self.lights,
            },
            "render": self.settings.to_dict(),
            "studio": self._studio,
            "camera": self.camera.to_dict(),
            "lights": [light.to_dict() for light in self.lights],
            "objects": [o.to_dict() for o in self.objects],
            "timeline": self.timeline.to_dict(),
        }

    # -- output ------------------------------------------------------------
    def render(
        self,
        output: str | None = None,
        engine: str | None = None,
        samples: int | None = None,
        denoise: bool | None = None,
        transparent: bool | None = None,
        fmt: str | None = None,
        still_frame: int | None = None,
        dry_run: bool = False,
        quality: str = DEFAULT_QUALITY,
        frame_range: tuple[int, int] | None = None,
        device: str | None = None,
    ) -> str:
        """Render the timeline with Blender.

        Args:
            output: Output path (video file, image, or frames folder). Relative
                paths resolve against the current working directory.
            engine: ``"CYCLES"`` or ``"EEVEE"``; overrides the preset.
            samples: Sample count; overrides the preset.
            denoise: Denoising on/off; overrides the preset.
            transparent: Transparent background.
            fmt: Output format, one of ``MP4 WEBM MKV PNG PNG_SEQUENCE JPEG EXR``.
                Inferred from the ``output`` extension when omitted.
            still_frame: Render only this frame, as an image.
            dry_run: Write the spec and print the Blender command; don't launch.
            quality: ``"draft"`` (EEVEE, 25 %), ``"preview"`` (12 samples,
                50 %) or ``"final"`` (96 samples, 100 %, denoised).
            frame_range: ``(start, end)`` inclusive frames to render.
            device: Cycles device, ``"AUTO"``, ``"GPU"`` or ``"CPU"``.

        Returns:
            The rendered output path (the spec path for a dry run).

        Raises:
            ValidationError: Invalid arguments.
            BlenderNotFoundError: Blender could not be found (and not a dry run).
            RenderError: Blender failed; the message quotes its last output lines.

        Example:
            >>> scene.render("renders/out.mp4", quality="preview", dry_run=True)  # doctest: +SKIP
        """
        one_of(quality, QUALITY_PRESETS, "quality")
        if os.environ.get("AXIS_DRY_RUN", "").lower() in ("1", "true", "yes"):
            dry_run = True  # set by `axis render --dry-run` for self-rendering scripts
        if still_frame is not None and int(still_frame) < 1:
            raise ValidationError(f"still_frame must be >= 1, got {still_frame}")
        if frame_range is not None:
            try:
                a, b = (int(v) for v in frame_range)
            except (TypeError, ValueError) as exc:
                raise ValidationError(f"frame_range must be (start, end), got {frame_range!r}") from exc
            if a < 1 or b < a:
                raise ValidationError(f"frame_range must satisfy 1 <= start <= end, got {frame_range}")
            self.settings.frame_start, self.settings.frame_end = a, b
        if output:
            self.settings.output = str(output)
            if fmt is None:
                inferred = _FORMAT_BY_SUFFIX.get(Path(str(output)).suffix.lower())
                if inferred and still_frame is None:
                    self.settings.format = inferred
        if transparent is not None:
            self.settings.transparent_film = bool(transparent)
        if fmt is not None:
            self.settings = replace(self.settings, format=fmt)
        if device is not None:
            self.settings = replace(self.settings, device=device)
        settings = resolve_quality(self.settings, quality, samples=samples, denoise=denoise, engine=engine)
        log.info("rendering %d clips over %d frames (quality=%s, engine=%s)",
                 len(self.timeline.clips), self.timeline.duration_frames, quality, settings.engine)
        spec = self.to_dict()
        spec["render"] = settings.to_dict()
        return self.bridge.render(spec, still_frame=still_frame, dry_run=dry_run)


__all__ = ["Scene", "SPEC_VERSION"]
