"""Small validation helpers shared across the authoring API.

They all raise :class:`~axis3d.core.exceptions.ValidationError` with a message
that names the offending argument and, where possible, suggests a fix.
"""
from __future__ import annotations

import difflib
import math
from collections.abc import Iterable, Sequence
from typing import Any

from .exceptions import ValidationError


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValidationError(f"{name} must be a number, got bool {value!r}")
    if not isinstance(value, (int, float)):
        try:
            out = float(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{name} must be a number, got {type(value).__name__} {value!r}") from exc
    else:
        out = float(value)
    if math.isnan(out) or math.isinf(out):
        raise ValidationError(f"{name} must be a finite number, got {value!r}")
    return out


def number(value: Any, name: str = "value") -> float:
    """Coerce *value* to a finite float.

    Args:
        value: Anything float() accepts (bools are rejected).
        name: Argument name used in the error message.

    Returns:
        The value as a float.

    Raises:
        ValidationError: If *value* is not a finite number.
    """
    return _number(value, name)


def vec3(value: Sequence[float], name: str = "vector") -> list[float]:
    """Coerce *value* to a list of three finite floats.

    Args:
        value: A sequence of three numbers, e.g. ``(0, 0, 1)``.
        name: Argument name used in the error message.

    Returns:
        ``[x, y, z]`` as floats.

    Raises:
        ValidationError: If *value* is not a length-3 sequence of numbers.
    """
    if isinstance(value, (str, bytes)) or not hasattr(value, "__iter__"):
        raise ValidationError(f"{name} must be a sequence of 3 numbers like (0, 0, 1), got {value!r}")
    items = list(value)
    if len(items) != 3:
        raise ValidationError(f"{name} must have 3 components (x, y, z), got {len(items)}: {value!r}")
    return [_number(v, f"{name}[{i}]") for i, v in enumerate(items)]


def positive(value: Any, name: str = "value") -> float:
    """Ensure *value* is a number > 0.

    Raises:
        ValidationError: If *value* is not a positive number.
    """
    v = _number(value, name)
    if v <= 0:
        raise ValidationError(f"{name} must be > 0, got {v}")
    return v


def non_negative(value: Any, name: str = "value") -> float:
    """Ensure *value* is a number >= 0.

    Raises:
        ValidationError: If *value* is negative or not a number.
    """
    v = _number(value, name)
    if v < 0:
        raise ValidationError(f"{name} must be >= 0, got {v}")
    return v


def in_range(value: Any, lo: float, hi: float, name: str = "value") -> float:
    """Ensure ``lo <= value <= hi``.

    Raises:
        ValidationError: If *value* is outside the range or not a number.
    """
    v = _number(value, name)
    if not lo <= v <= hi:
        raise ValidationError(f"{name} must be between {lo} and {hi}, got {v}")
    return v


def suggest(name: str, choices: Iterable[str], n: int = 3) -> str:
    """Return a ``" Did you mean 'x'?"`` hint (or ``""``) for a misspelt *name*.

    Matching is case-insensitive and uses :mod:`difflib`.
    """
    pool = list(choices)
    lowered = {c.lower(): c for c in pool}
    hits = difflib.get_close_matches(name.lower(), list(lowered), n=n, cutoff=0.5)
    if not hits:
        hits = [k for k in lowered if name.lower() in k or k in name.lower()][:n]
    if not hits:
        return ""
    names = " or ".join(f"'{lowered[h]}'" for h in hits)
    return f" Did you mean {names}?"


def one_of(value: Any, choices: Iterable[str], name: str = "value") -> str:
    """Ensure *value* is one of *choices*.

    Raises:
        ValidationError: Listing the valid choices and the closest match.
    """
    options = list(choices)
    if not isinstance(value, str) or value not in options:
        hint = suggest(value, options) if isinstance(value, str) else ""
        raise ValidationError(f"{name} must be one of {options}, got {value!r}.{hint}".rstrip("."))
    return value


__all__ = ["number", "vec3", "positive", "non_negative", "in_range", "one_of", "suggest"]
