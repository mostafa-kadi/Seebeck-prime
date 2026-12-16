# Supported Python Versions

Status as of 2026-12-14.

## Declared support

- `setup.py` metadata declares `python_requires=">=3.12"`.
- The prepared CI workflow (`.github/workflows/tests.yml`) targets **Python 3.12 and 3.13** as gating jobs on `ubuntu-latest` and `windows-latest`, with **Python 3.14** as a non-gating compatibility job, plus static (ruff/mypy) and wheel-smoke jobs. **The workflow has never executed**: the project has not yet been uploaded to GitHub (see the status note in `README.md`).

## Verified environments

| Version | Where | Result |
| --- | --- | --- |
| **3.13.9** (Anaconda, Windows) | Local machine — the only environment with all dependencies installed | Full test suite passes (pytest, incl. architecture, golden-baseline, and smoke tests) |
| **3.14.2** (Windows, 2026-12-14) | Local verification during the 0.1.3 unit-integrity campaign (PyQt6 6.10.2, NumPy 2.4.2, SciPy 1.17) | Full test suite passes, including the offscreen GUI end-to-end workflow. **Compatibility verification only** — 3.14 remains outside the officially supported/CI-tested range below. |
| 3.12 | CI workflow matrix only | **Not executed** — the workflow file exists but has not been pushed/triggered yet |

## Caveats

1. The declared floor in `setup.py` is **3.12**; 3.9–3.11 are not supported
   (the earlier inherited `>=3.9` metadata was dropped deliberately).
2. GUI startup (`import main` + window creation) is exercised by the startup
   smoke test and the offscreen GUI end-to-end benchmark workflow wherever
   PyQt6 can load; on machines where the QtWidgets DLL cannot load, the
   smoke test skips with that reason recorded.
3. Dependency floor versions are not pinned (`requirements.txt` has no
   version specifiers); reproducibility depends on the authors' chosen
   environment.

## Recommendation for the SoftwareX paper

State the supported range as **Python 3.12+ (tested on 3.13)** once CI has
actually executed, and either verify or drop the 3.9 claim from `setup.py`
before submission. Both actions are author decisions and are tracked in
`manuscript/SoftwareX/SOFTWAREX_COMPLIANCE_CHECKLIST.md`.
