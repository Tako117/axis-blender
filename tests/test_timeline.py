"""Timeline and Clip serialization."""
from __future__ import annotations

import json

import pytest

from axis3d.core.exceptions import TimelineError
from axis3d.core.timeline import Clip, Timeline


def test_clip_to_dict_roundtrips_through_json():
    clip = Clip("move_to", "Cube", 1, 31, {"location": [1.0, 2.0, 3.0]}, "linear")
    d = clip.to_dict()
    assert d == {
        "type": "move_to",
        "target": "Cube",
        "start_frame": 1,
        "end_frame": 31,
        "params": {"location": [1.0, 2.0, 3.0]},
        "easing": "linear",
    }
    assert json.loads(json.dumps(d)) == d


def test_clip_defaults():
    clip = Clip("fade", "A", 5, 5)
    assert clip.params == {} and clip.easing == "ease_in_out"


def test_clip_rejects_end_before_start():
    with pytest.raises(TimelineError, match="ends"):
        Clip("fade", "A", 10, 5)


@pytest.mark.parametrize("fps,seconds,frames", [(60, 1.0, 60), (24, 0.5, 12), (10, 0.01, 1), (30, 0.0, 1)])
def test_seconds_to_frames(fps, seconds, frames):
    assert Timeline(fps).seconds_to_frames(seconds) == frames


def test_playhead_and_duration():
    tl = Timeline(fps=10)
    assert tl.playhead_frame == 1
    assert tl.duration_frames == 1
    tl.add(Clip("fade", "A", 1, 11))
    tl.advance(10)
    assert tl.playhead_frame == 11
    assert tl.duration_frames == 11


def test_trailing_wait_extends_duration():
    tl = Timeline(fps=10)
    tl.add(Clip("fade", "A", 1, 11))
    tl.advance(10)
    tl.advance(20)  # wait 2 s at the end
    assert tl.duration_frames == 30


def test_to_dict_sorts_clips_by_start():
    tl = Timeline(fps=24)
    tl.extend([Clip("b", "X", 10, 20), Clip("a", "X", 1, 5)])
    d = tl.to_dict()
    assert d["fps"] == 24
    assert d["duration_frames"] == 20
    assert [c["type"] for c in d["clips"]] == ["a", "b"]
