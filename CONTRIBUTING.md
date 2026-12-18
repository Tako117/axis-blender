# Contributing to Axis

Thanks for helping! Bug reports, examples, docs fixes and code are all welcome.

## Set up

```bash
git clone https://github.com/Tako117/axis-blender
cd axis-blender
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
axis doctor          # checks Python, Blender, ffmpeg and the work directory
```

Blender 4.2 LTS or newer is needed only for rendering and the `blender`
tests. Point Axis at it with `AXIS_BLENDER` if it is not found automatically
(see `docs/troubleshooting.md`).

## Before you open a pull request

```bash
ruff check .                       # lint
mypy                               # strict type check of axis3d/ (runner.py excluded)
python tools/check_docstrings.py   # every public item documented and annotated
pytest                             # authoring tests; no Blender needed
```

With Blender available, also run:

```bash
AXIS_BLENDER=/path/to/blender pytest -m blender     # in-Blender checks
python tests/blender/run_examples.py                # renders every example (a few minutes)
```

On Windows PowerShell set the variable with `$env:AXIS_BLENDER = "C:\...\blender.exe"`.

## Ground rules

- **Two processes.** Code in `axis3d/` (except `rendering/runner.py`) runs in
  plain Python and must never import `bpy`. `runner.py` runs inside Blender,
  may import only the standard library and `bpy`/`mathutils`, and must not
  import `axis3d`. Tables shared by both sides (easings, part names, clip
  types) are kept in sync by `tests/test_runner_registry.py`.
- **Probe, don't assume, Blender APIs.** Blender 4.2 → 5.x renamed many
  things. Use the helpers at the top of `runner.py` (`_try_set`, `_op`,
  `_fcurves`, `_ensure_node_tree`) instead of version checks.
- **The public API is stable.** Extend it; don't rename or remove names in
  `axis3d.__all__` without a deprecation period and a CHANGELOG entry.
- **New animation?** See `docs/extending.md`: an `Animation` subclass with a
  `clip_type` and `params()`, a matching `apply_*` function registered in
  `runner.APPLIERS`, a unit test for `params()`, and an example or a
  `tests/blender/bl_checks.py` check.
- Add a line under "Unreleased" in `CHANGELOG.md` for user-visible changes.
- Do not commit models you did not make or that have unclear licences.

## Reporting bugs

Please include the output of `axis doctor`, the script (or a minimal
version), and the Blender log file whose path Axis prints at the start of
every render.

By contributing you agree that your contributions are licensed under the
MIT licence of this project, and to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
