# Releasing

Distribution name **`axis-blender`**, import name **`axis3d`**. The version
lives in one place, `axis3d/__init__.py` (`__version__`), and `pyproject.toml`
reads it from there.

## Checklist

1. **Branch is green.** The CI workflow passes on all 12 jobs (Python
   3.10–3.13 × Ubuntu/Windows/macOS), plus lint, package and the Blender
   smoke test.
2. **Local checks** (in a venv with `pip install -e ".[dev]"`):
   ```bash
   ruff check .
   mypy
   python tools/check_docstrings.py
   python tools/gen_api_docs.py --check     # or regenerate: python tools/gen_api_docs.py
   pytest --cov=axis3d --cov-fail-under=85
   ```
3. **Real renders** on at least one Blender (ideally the oldest supported
   LTS and the newest):
   ```bash
   AXIS_BLENDER=/path/to/blender pytest -m blender
   python tests/blender/run_examples.py      # all 9 examples, checks every output file
   ```
   Update `docs/status.md` with what you verified and on which Blender/OS.
4. **Version and changelog.** Bump `__version__` in `axis3d/__init__.py`.
   Move "Unreleased" in `CHANGELOG.md` under the new version with today's
   date.
5. **Build and check:**
   ```bash
   rm -rf dist build *.egg-info
   python -m build
   twine check --strict dist/*
   ```
   The wheel must contain `axis3d/rendering/runner.py` and `axis3d/py.typed`.
   The sdist must contain no models, renders or media (see `MANIFEST.in`).
6. **Clean-install test** from outside the source tree:
   ```bash
   python -m venv /tmp/axis-venv
   /tmp/axis-venv/bin/pip install dist/axis_blender-X.Y.Z-py3-none-any.whl   # Windows: \Scripts\
   cd /tmp && /tmp/axis-venv/bin/axis doctor && /tmp/axis-venv/bin/axis version
   ```
7. **TestPyPI first**, then PyPI (next sections). Install from TestPyPI in a
   fresh venv and run `axis doctor`.
8. **Tag and release:** `git tag vX.Y.Z && git push origin vX.Y.Z`, then
   create a GitHub release for the tag. `release.yml` builds, checks that
   the tag matches `__version__`, and publishes to PyPI.

## Manual upload (twine)

Create API tokens at <https://test.pypi.org/manage/account/token/> and
<https://pypi.org/manage/account/token/>. The username is `__token__`, and
the password is the token, including its `pypi-` prefix.

```bash
# TestPyPI
python -m twine upload --repository testpypi dist/*
# verify (dependencies come from the real PyPI):
python -m venv /tmp/axis-test && /tmp/axis-test/bin/pip install \
    --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ axis-blender==X.Y.Z
/tmp/axis-test/bin/axis doctor

# PyPI (cannot be undone: a version number can never be re-uploaded)
python -m twine upload dist/*
```

## Trusted Publishing (recommended, no tokens)

`.github/workflows/release.yml` publishes with PyPI Trusted Publishing
(OIDC). One-time setup, separately on each index:

1. On <https://pypi.org/manage/account/publishing/> (and on
   <https://test.pypi.org/manage/account/publishing/>), add a **pending
   publisher**:
   - PyPI project name: `axis-blender`
   - Owner / repository: your GitHub `Tako117` / `axis-blender`
   - Workflow name: `release.yml`
   - Environment name: `pypi` (on TestPyPI: `testpypi`)
2. In the GitHub repository settings, create the environments `pypi` and
   `testpypi`. Adding required reviewers to `pypi` is recommended.
3. Publish:
   - **TestPyPI:** Actions → Release → *Run workflow* → target `testpypi`.
   - **PyPI:** create a GitHub release for tag `vX.Y.Z`, or run the
     workflow with target `pypi`.

## After the release

- Check <https://pypi.org/project/axis-blender/>: the README renders and
  the GIF shows. The GIF needs the absolute GitHub URL in `README.md`, so
  the repository must be public.
- `pip install axis-blender` in a fresh venv, then run `axis doctor`.
- Open a new "Unreleased" section in `CHANGELOG.md`.
