# Installation

## Prerequisites

- **Python 3.12 or 3.13** (officially supported range, `python_requires>=3.12`).
  The full test suite is also verified locally on Python 3.14.2 (Windows);
  see [SUPPORTED_PYTHON.md](SUPPORTED_PYTHON.md) for the exact evidence per
  version and platform — Ubuntu and GitHub-hosted CI have not yet executed.
- `pip` (current enough to resolve the dependencies below).

## Option A — wheel (once published to PyPI)

```bash
pip install seebeck-prime
```

Until the first public release exists, use Option B.

## Option B — from a local source copy (current method)

```bash
cd <path-to-the-extracted-source-tree>
pip install -r requirements.txt
```

Runtime dependencies installed this way: NumPy, SciPy, pandas, Matplotlib,
SciencePlots, PyQt6, openpyxl, QtAwesome (see `THIRD_PARTY_NOTICES.md` at the
repository root for licences; PyQt6 is a separately installed GPL-licensed
dependency — it is not bundled into Seebeck-Prime's wheel).

> **Windows note:** the PyQt6 combination verified on the development
> machine includes PyQt6 6.10.x/6.11.x; one machine-specific QtWidgets DLL
> failure (`0xc0000139`) was observed with PyQt6 6.12 on a particular
> Windows build. If you see that error, pin the binding locally:
> `pip install PyQt6==6.9.1`.

## Launch

```bash
python main.py
```

## Verify the installation

```bash
python -m pytest -q
```

Expected on the current code (Windows, Python 3.14.2): **844 passed,
6 skipped** (the skips are reasoned benchmark-data cases; see
[validation.md](validation.md)). A GUI smoke test requires a loadable
PyQt6/QtWidgets installation; on machines where Qt cannot load, that one
test skips automatically and the reason is reported.

## Headless use

No GUI is required for the calculation API — see the *Headless Python API*
section of the top-level `README.md` and `examples/headless_analysis.py`.
