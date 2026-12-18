"""Render configuration and quality presets.

Everything here is plain data: :class:`RenderSettings` is serialized into the
scene spec and read by the runner inside Blender.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any

from ..core.exceptions import ValidationError

# Friendly engine names -> canonical tokens understood by the runner.
ENGINE_ALIASES: dict[str, str] = {
    "CYCLES": "CYCLES",
    "EEVEE": "EEVEE",
    "EEVEE_NEXT": "EEVEE",
    "BLENDER_EEVEE": "EEVEE",
    "BLENDER_EEVEE_NEXT": "EEVEE",
}

#: Output format -> (Blender image file_format, video container or None).
#: Video formats are always rendered as PNG frames and muxed by the bridge.
OUTPUT_FORMATS: dict[str, tuple[str, str | None]] = {
    "MP4": ("PNG", "mp4"),
    "WEBM": ("PNG", "webm"),
    "MKV": ("PNG", "mkv"),
    "PNG": ("PNG", None),
    "JPEG": ("JPEG", None),
    "PNG_SEQUENCE": ("PNG", None),
    "EXR": ("OPEN_EXR", None),
}

#: Render quality presets applied by ``Scene.render(quality=...)``.
#: Resolution scaling comes only from here.
QUALITY_PRESETS: dict[str, dict[str, Any]] = {
    "draft": {"engine": "EEVEE", "samples": 16, "resolution_percentage": 25, "denoise": False},
    "preview": {"samples": 12, "resolution_percentage": 50, "denoise": True},
    "final": {"samples": 96, "resolution_percentage": 100, "denoise": True},
}

DEFAULT_QUALITY = "preview"


@dataclass
class RenderSettings:
    """Validated, serializable render settings.

    Attributes:
        resolution: Output size in pixels at 100 %.
        fps: Frames per second.
        engine: ``"CYCLES"`` or ``"EEVEE"`` (aliases accepted).
        samples: Render samples per pixel.
        denoise: Enable the Cycles denoiser.
        device: ``"AUTO"`` (GPU if one is found, else CPU), ``"GPU"`` or ``"CPU"``.
        transparent_film: Render with a transparent background.
        output: Output path; relative paths resolve against the caller's cwd.
        format: One of :data:`OUTPUT_FORMATS`.
        quality: FFmpeg quality for muxed video (``"LOW"``, ``"MEDIUM"``, ``"HIGH"``).
        resolution_percentage: Scale applied to ``resolution``; set by the preset.
        soft_shadows: Widen light sources for softer shadows.
        frame_start: First frame of an optional render range (inclusive).
        frame_end: Last frame of an optional render range (inclusive).
        preset: Name of the quality preset that produced these settings.
    """

    resolution: tuple[int, int] = (1920, 1080)
    fps: int = 60
    engine: str = "CYCLES"
    samples: int = 128
    denoise: bool = True
    device: str = "AUTO"
    transparent_film: bool = False
    output: str = "render/axis_out.mp4"
    format: str = "MP4"
    quality: str = "HIGH"
    resolution_percentage: int = 100
    soft_shadows: bool = False
    frame_start: int | None = None
    frame_end: int | None = None
    preset: str | None = None

    def __post_init__(self) -> None:
        eng = str(self.engine).upper()
        if eng not in ENGINE_ALIASES:
            raise ValidationError(f"engine must be one of {sorted(set(ENGINE_ALIASES))}, got {self.engine!r}")
        self.engine = ENGINE_ALIASES[eng]
        fmt = str(self.format).upper()
        if fmt not in OUTPUT_FORMATS:
            raise ValidationError(f"format must be one of {sorted(OUTPUT_FORMATS)}, got {self.format!r}")
        self.format = fmt
        dev = str(self.device).upper()
        if dev not in ("AUTO", "GPU", "CPU"):
            raise ValidationError(f"device must be 'AUTO', 'GPU' or 'CPU', got {self.device!r}")
        self.device = dev
        try:
            w, h = (int(v) for v in self.resolution)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"resolution must be (width, height), got {self.resolution!r}") from exc
        if w <= 0 or h <= 0:
            raise ValidationError(f"resolution must be positive, got {self.resolution!r}")
        self.resolution = (w, h)
        if int(self.fps) <= 0:
            raise ValidationError(f"fps must be > 0, got {self.fps!r}")

    @property
    def is_sequence(self) -> bool:
        """True when the output is an image sequence rather than a video."""
        return OUTPUT_FORMATS[self.format][1] is None

    @property
    def container(self) -> str | None:
        """Video container extension (``"mp4"``…) or None for image output."""
        return OUTPUT_FORMATS[self.format][1]

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the scene spec."""
        d = asdict(self)
        d["resolution"] = list(self.resolution)
        d["is_sequence"] = self.is_sequence
        d["container"] = self.container
        return d


def resolve_quality(
    settings: RenderSettings,
    quality: str = DEFAULT_QUALITY,
    samples: int | None = None,
    denoise: bool | None = None,
    engine: str | None = None,
) -> RenderSettings:
    """Apply a quality preset to *settings* and return a new object.

    Explicit ``samples``/``denoise``/``engine`` arguments win over the preset.

    Args:
        settings: Base settings (from the Scene).
        quality: ``"draft"``, ``"preview"`` or ``"final"``.
        samples: Explicit sample count override.
        denoise: Explicit denoise override.
        engine: Explicit engine override.

    Returns:
        A new :class:`RenderSettings` with the preset applied.

    Raises:
        ValidationError: If *quality* is not a known preset.
    """
    if quality not in QUALITY_PRESETS:
        raise ValidationError(f"quality must be one of {list(QUALITY_PRESETS)}, got {quality!r}")
    preset = dict(QUALITY_PRESETS[quality])
    if samples is not None:
        if int(samples) <= 0:
            raise ValidationError(f"samples must be > 0, got {samples!r}")
        preset["samples"] = int(samples)
    if denoise is not None:
        preset["denoise"] = bool(denoise)
    if engine is not None:
        preset["engine"] = engine
    preset["preset"] = quality
    return replace(settings, **preset)


__all__ = [
    "RenderSettings",
    "ENGINE_ALIASES",
    "OUTPUT_FORMATS",
    "QUALITY_PRESETS",
    "DEFAULT_QUALITY",
    "resolve_quality",
]
