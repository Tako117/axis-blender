"""Centralized logging for the authoring side.

The level is set by the ``AXIS_LOG`` environment variable (default ``INFO``).
The runner inside Blender uses its own print-based logger, so the Blender
interpreter never imports this package.
"""
from __future__ import annotations

import logging
import os

#: Root logger name (the import package; "axis" is another PyPI project).
LOGGER_NAME = "axis3d"

_CONFIGURED = False


class SafeStreamHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """StreamHandler that never fails on characters the console can't encode.

    Windows consoles often use a legacy code page (cp1251, cp1252…); a path
    such as ``C:\\renders\\café.mp4`` would otherwise raise
    UnicodeEncodeError inside logging. Such characters are escaped instead.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Write *record*, escaping characters the stream's encoding lacks."""
        try:
            msg = self.format(record)
            stream = self.stream
            try:
                stream.write(msg + self.terminator)
            except UnicodeEncodeError:
                enc = getattr(stream, "encoding", None) or "ascii"
                stream.write(msg.encode(enc, "backslashreplace").decode(enc) + self.terminator)
            self.flush()
        except RecursionError:
            raise
        except Exception:
            self.handleError(record)


def _configure() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    level = os.environ.get("AXIS_LOG", "INFO").upper()
    handler = SafeStreamHandler()
    handler.setFormatter(logging.Formatter("[axis] %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger(LOGGER_NAME)
    root.setLevel(getattr(logging, level, logging.INFO))
    if not root.handlers:
        root.addHandler(handler)
    root.propagate = False
    _CONFIGURED = True


def get_logger(name: str = LOGGER_NAME) -> logging.Logger:
    """Return a configured logger in the ``axis3d`` namespace.

    Args:
        name: Child name, e.g. ``"bridge"`` gives ``axis3d.bridge``.
            ``"axis"`` and ``"axis3d"`` both return the root logger.

    Returns:
        The logger.
    """
    _configure()
    if name in ("axis", LOGGER_NAME):
        return logging.getLogger(LOGGER_NAME)
    return logging.getLogger(f"{LOGGER_NAME}.{name}")


__all__ = ["get_logger", "LOGGER_NAME", "SafeStreamHandler"]
