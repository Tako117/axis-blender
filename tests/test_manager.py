"""AnimationManager scheduling: parallel, sequential, lag_ratio, nesting, overlap."""
from __future__ import annotations

import pytest

from axis3d import (
    AnimationGroup,
    BObject,
    FadeIn,
    LaggedStart,
    MoveBy,
    MoveTo,
    Scene,
    Succession,
    ValidationError,
)
from axis3d.animation.manager import AnimationManager
from axis3d.core.timeline import Timeline


@pytest.fixture
def rig() -> BObject:
    return BObject("Rig", components=["A", "B", "C", "D"])


def windows(clips):
    return [(c.target, c.start_frame, c.end_frame) for c in clips]


def test_parallel_play_shares_window(rig):
    s = Scene(fps=10)
    s.play(FadeIn(rig["A"]), FadeIn(rig["B"]), run_time=1.0)
    assert windows(s.timeline.clips) == [("A", 1, 11), ("B", 1, 11)]
    assert s.timeline.playhead_frame == 11


def test_sequential_plays_follow_each_other(rig):
    s = Scene(fps=10)
    s.play(FadeIn(rig["A"]), run_time=1.0)
    s.play(FadeIn(rig["B"]), run_time=0.5)
    assert windows(s.timeline.clips) == [("A", 1, 11), ("B", 11, 16)]


def test_play_lag_ratio_staggers_and_advances_to_last_end(rig):
    s = Scene(fps=10)
    s.play(FadeIn(rig["A"]), FadeIn(rig["B"]), FadeIn(rig["C"]), run_time=1.0, lag_ratio=0.5)
    assert windows(s.timeline.clips) == [("A", 1, 11), ("B", 6, 16), ("C", 11, 21)]
    assert s.timeline.playhead_frame == 21


def test_wait_moves_playhead(rig):
    s = Scene(fps=10)
    s.wait(2.0)
    s.play(FadeIn(rig), run_time=1.0)
    assert windows(s.timeline.clips) == [("Rig", 21, 31)]


def test_empty_play_is_a_wait():
    tl = Timeline(fps=10)
    AnimationManager(tl).play([], run_time=1.0)
    assert tl.playhead_frame == 11 and tl.clips == []


def test_group_parallel(rig):
    clips = AnimationGroup(FadeIn(rig["A"]), FadeIn(rig["B"])).compile(1, 21)
    assert windows(clips) == [("A", 1, 21), ("B", 1, 21)]


def test_succession_is_sequential_and_ends_on_time(rig):
    clips = Succession(FadeIn(rig["A"]), FadeIn(rig["B"])).compile(1, 21)
    assert windows(clips) == [("A", 1, 11), ("B", 11, 21)]


def test_lagged_start_default_ratio(rig):
    g = LaggedStart(*(FadeIn(rig[n]) for n in "ABCD"))
    assert g.lag_ratio == pytest.approx(0.15)
    clips = g.compile(1, 101)
    starts = [c.start_frame for c in clips]
    assert starts == sorted(starts) and starts[0] == 1
    assert max(c.end_frame for c in clips) == 101  # last member ends at the window end


def test_group_lag_ratio_overlap(rig):
    clips = AnimationGroup(FadeIn(rig["A"]), FadeIn(rig["B"]), lag_ratio=0.5).compile(1, 31)
    (a, b) = clips
    assert a.start_frame == 1 and b.start_frame > a.start_frame
    assert b.start_frame < a.end_frame  # overlapping cascade
    assert b.end_frame == 31


def test_nested_groups(rig):
    inner = AnimationGroup(MoveBy(rig["B"], (0, 1, 0)), MoveBy(rig["C"], (0, -1, 0)))
    clips = Succession(MoveTo(rig["A"], (1, 0, 0)), inner).compile(1, 21)
    assert windows(clips) == [("A", 1, 11), ("B", 11, 21), ("C", 11, 21)]


def test_group_in_scene_play(rig):
    s = Scene(fps=10)
    s.play(Succession(FadeIn(rig["A"]), FadeIn(rig["B"])), run_time=2.0)
    assert windows(s.timeline.clips) == [("A", 1, 11), ("B", 11, 21)]
    assert s.timeline.duration_frames == 21


def test_tiny_window_still_gives_each_member_a_frame(rig):
    clips = Succession(*(FadeIn(rig[n]) for n in "ABCD")).compile(1, 2)
    assert all(c.end_frame > c.start_frame for c in clips)


@pytest.mark.parametrize("bad", [0.0, -1.0, "x"])
def test_bad_run_time(rig, bad):
    with pytest.raises(ValidationError):
        Scene().play(FadeIn(rig), run_time=bad)


def test_bad_lag_ratio(rig):
    with pytest.raises(ValidationError):
        Scene().play(FadeIn(rig), lag_ratio=-0.1)
    with pytest.raises(ValidationError):
        AnimationGroup(FadeIn(rig), lag_ratio=1.5)


def test_play_rejects_objects_with_hint(rig):
    with pytest.raises(ValidationError, match="not the object itself"):
        Scene().play(rig)


def test_group_rejects_non_animations(rig):
    with pytest.raises(ValidationError, match="must be an Animation"):
        AnimationGroup(FadeIn(rig), "nope")
    with pytest.raises(ValidationError, match="at least one"):
        AnimationGroup()


def test_wait_rejects_non_positive():
    with pytest.raises(ValidationError):
        Scene().wait(0)
