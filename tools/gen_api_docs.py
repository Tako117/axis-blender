"""Generate docs/api.md from the public API (signatures + docstrings).

    python tools/gen_api_docs.py          # rewrite docs/api.md
    python tools/gen_api_docs.py --check  # exit 1 if docs/api.md is stale (used in CI)
"""
from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import axis3d  # noqa: E402

OUT = ROOT / "docs" / "api.md"
# internal plumbing every animation has; documented once in docs/extending.md
SKIP_MEMBERS = {"params", "compile"}

SECTIONS: list[tuple[str, list[str]]] = [
    ("Scene", ["Scene"]),
    ("Objects", ["BObject", "Camera", "Light"]),
    ("Primitive animations", ["FadeIn", "FadeOut", "MoveTo", "MoveBy", "RotateTo", "ScaleTo"]),
    ("Geometric and material animations", ["Explode", "Disassemble", "XRay", "Highlight", "Wireframe"]),
    ("Camera animations", ["CameraMove", "PanTo", "LookAt", "Dolly", "Zoom", "Follow", "FocusOn", "AutoFrame",
                           "OrbitAround", "SplinePath"]),
    ("Groups", ["AnimationGroup", "LaggedStart", "Succession"]),
    ("Base class", ["Animation"]),
    ("Render settings", ["RenderSettings"]),
    ("Exceptions", ["AxisError", "ValidationError", "AssetError", "GeometryError", "MaterialError",
                    "TimelineError", "RenderError", "BlenderNotFoundError"]),
]


def sig(obj: object, name: str) -> str:
    try:
        s = str(inspect.signature(obj))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return name
    s = re.sub(r'(:\s|->\s)"([^"]*)"', r"\1\2", s.replace("'", '"'))  # unquote postponed annotations
    return f"{name}{s}"


def doc(obj: object) -> str:
    return inspect.cleandoc(inspect.getdoc(obj) or "").strip()


def render_class(name: str) -> list[str]:
    cls = getattr(axis3d, name)
    lines = [f"### `{name}`", "", "```python", sig(cls, name), "```", "", doc(cls), ""]
    methods = []
    for attr, member in inspect.getmembers(cls):
        if attr.startswith("_") or attr not in cls.__dict__ or attr in SKIP_MEMBERS:
            continue
        if isinstance(member, property) or isinstance(inspect.getattr_static(cls, attr), property):
            prop = inspect.getattr_static(cls, attr)
            methods.append((attr, f"{attr}  (property)", doc(prop)))
        elif inspect.isfunction(member) or inspect.ismethod(member):
            raw = inspect.getattr_static(cls, attr)
            target = raw.__func__ if isinstance(raw, (classmethod, staticmethod)) else member
            s = sig(target, attr)
            if not isinstance(raw, staticmethod):
                s = s.replace("(self, ", "(").replace("(self)", "()").replace("(cls, ", "(").replace("(cls)", "()")
            methods.append((attr, s, doc(member)))
    if methods:
        for _, s, d in methods:
            lines += [f"#### `{s}`", ""]
            if d:
                lines += [d, ""]
    return lines


def generate() -> str:
    lines = [
        "# API reference",
        "",
        f"Generated from the docstrings of `axis3d` {axis3d.__version__} by `tools/gen_api_docs.py`;"
        " do not edit by hand.",
        "",
        "Everything below is importable from the top-level package: `from axis3d import Scene, FadeIn, ...`.",
        "",
        "Contents: " + " · ".join(f"[{title}](#{title.lower().replace(' ', '-')})" for title, _ in SECTIONS),
        "",
        "## Constants",
        "",
        f"- `axis3d.__version__` = `{axis3d.__version__!r}`",
        f"- `SUPPORTED_FORMATS` = `{axis3d.SUPPORTED_FORMATS!r}`",
        f"- `EASINGS`: {', '.join(f'`{e}`' for e in axis3d.EASINGS)}",
        "- `QUALITY_PRESETS`:",
    ]
    for q, preset in axis3d.QUALITY_PRESETS.items():
        lines.append(f"  - `{q}`: " + ", ".join(f"{k}={v!r}" for k, v in preset.items()))
    lines.append("")
    for title, names in SECTIONS:
        lines += [f"## {title}", ""]
        for name in names:
            lines += render_class(name)
    text = "\n".join(lines).rstrip() + "\n"
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text


def main(argv: list[str]) -> int:
    text = generate()
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("docs/api.md is stale: run python tools/gen_api_docs.py")
            return 1
        print("docs/api.md is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
