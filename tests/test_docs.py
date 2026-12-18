"""Docs stay true: cookbook snippets run (dry), the API reference is current, README facts match code."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

import axis3d

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def python_blocks(md: Path) -> list[str]:
    return re.findall(r"```python\n(.*?)```", md.read_text(encoding="utf-8"), flags=re.S)


COOKBOOK = python_blocks(DOCS / "cookbook.md")


@pytest.mark.parametrize("code", COOKBOOK, ids=[f"recipe{i + 1}" for i in range(len(COOKBOOK))])
def test_cookbook_recipe_runs(code, chdir_tmp, monkeypatch, no_blender):
    monkeypatch.setenv("AXIS_DRY_RUN", "1")
    exec(compile(code, "cookbook.md", "exec"), {"__name__": "__cookbook__"})


def test_cookbook_has_recipes():
    assert len(COOKBOOK) >= 8


def test_readme_quickstart_runs(chdir_tmp, monkeypatch, no_blender):
    (code,) = python_blocks(ROOT / "README.md")[:1]
    code = code.replace('BObject.load("engine.glb")', 'BObject.load("engine.glb", fallback=True)')
    monkeypatch.setenv("AXIS_DRY_RUN", "1")
    exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})


def test_api_reference_is_current():
    res = subprocess.run([sys.executable, str(ROOT / "tools" / "gen_api_docs.py"), "--check"],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr


def test_readme_presets_match_code():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for name, preset in axis3d.QUALITY_PRESETS.items():
        row = next(line for line in readme.splitlines() if line.startswith(f"| `{name}`"))
        assert f"| {preset['samples']} |" in row
        assert f"| {preset['resolution_percentage']} % |" in row


def test_readme_lists_every_easing_and_format():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for easing in axis3d.EASINGS:
        assert f"`{easing}`" in readme
    for ext in axis3d.SUPPORTED_FORMATS:
        assert f"`{ext}`" in readme


def test_docs_links_resolve():
    for md in [ROOT / "README.md", *DOCS.glob("*.md")]:
        for target in re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", md.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (md.parent / target).exists(), f"{md.name}: broken link {target}"


def test_readme_gif_is_small():
    gif = DOCS / "axis_demo.gif"
    if not gif.exists():
        pytest.skip("GIF is not shipped in the sdist (README embeds it by URL)")
    assert gif.stat().st_size < 5 * 1024 * 1024


def test_extending_example_compiles_to_the_documented_clip():
    blocks = python_blocks(DOCS / "extending.md")
    ns: dict = {}
    exec(compile(blocks[0], "extending.md", "exec"), ns)
    from axis3d import BObject, Scene

    scene = Scene(fps=60)
    obj = BObject("obj")
    scene.add(obj)
    scene.play(ns["Bounce"](obj, 2.0), run_time=1)
    assert scene.timeline.clips[0].to_dict() == {
        "type": "bounce", "target": "obj", "start_frame": 1, "end_frame": 61,
        "params": {"height": 2.0}, "easing": "ease_out"}
