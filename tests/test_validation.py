"""Validation helpers and exception hierarchy."""
from __future__ import annotations

import math

import pytest

from axis3d import exceptions as exc
from axis3d.core.easing import validate as validate_easing
from axis3d.core.validation import in_range, non_negative, number, one_of, positive, suggest, vec3


def test_number():
    assert number(3) == 3.0 and number("2.5") == 2.5
    for bad in (True, None, "x", math.nan, math.inf, [1]):
        with pytest.raises(exc.ValidationError):
            number(bad, "v")


def test_vec3():
    assert vec3((1, 2, 3)) == [1.0, 2.0, 3.0]
    assert vec3(iter([0, 0, 1])) == [0.0, 0.0, 1.0]
    with pytest.raises(exc.ValidationError, match="sequence of 3"):
        vec3("abc", "loc")
    with pytest.raises(exc.ValidationError, match="3 components"):
        vec3((1, 2, 3, 4), "loc")
    with pytest.raises(exc.ValidationError, match=r"loc\[1\]"):
        vec3((1, "y", 3), "loc")
    with pytest.raises(exc.ValidationError):
        vec3(5, "loc")


def test_ranges():
    assert positive(1) == 1.0 and non_negative(0) == 0.0 and in_range(0.5, 0, 1) == 0.5
    with pytest.raises(exc.ValidationError, match="> 0"):
        positive(0, "size")
    with pytest.raises(exc.ValidationError, match=">= 0"):
        non_negative(-0.1)
    with pytest.raises(exc.ValidationError, match="between"):
        in_range(2, 0, 1)


def test_one_of_and_suggest():
    assert one_of("X", ["X", "Y"]) == "X"
    with pytest.raises(exc.ValidationError, match="Did you mean 'preview'"):
        one_of("preveiw", ["draft", "preview", "final"], "quality")
    with pytest.raises(exc.ValidationError):
        one_of(3, ["a"])
    assert suggest("zzz", ["alpha", "beta"]) == ""
    assert "'Block'" in suggest("block", ["Block", "Rod"])
    assert "'CylinderHead'" in suggest("head", ["Block", "CylinderHead"])  # substring fallback


def test_easing_validate():
    assert validate_easing("linear") == "linear"
    with pytest.raises(exc.ValidationError):
        validate_easing("wobbly")
    with pytest.raises(exc.ValidationError):
        validate_easing(None)  # type: ignore[arg-type]


def test_exception_hierarchy():
    for cls in (exc.ValidationError, exc.AssetError, exc.GeometryError, exc.MaterialError, exc.TimelineError,
                exc.RenderError, exc.BlenderNotFoundError):
        assert issubclass(cls, exc.AxisError)
    assert issubclass(exc.ValidationError, ValueError)  # old `except ValueError` keeps working


def test_safe_stream_handler_escapes_unencodable():
    import io
    import logging

    from axis3d.core.logging import SafeStreamHandler

    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1251", errors="strict", newline="\n")
    h = SafeStreamHandler(stream)
    h.emit(logging.LogRecord("axis3d", logging.INFO, __file__, 1, "path café кадр", None, None))
    stream.flush()
    assert raw.getvalue().decode("cp1251") == "path caf\\xe9 кадр\n"


def test_context_reports_no_bpy_outside_blender():
    from axis3d.core.context import HAS_BPY

    assert HAS_BPY is False
