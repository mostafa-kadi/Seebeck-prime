# Validation summary

This page summarises what has actually been verified, and where the full
evidence lives. It does not upgrade any claim beyond that evidence.

## Test-suite evidence (software verification)

Current code, local Windows machines (offscreen Qt for GUI tests):

| Interpreter | Result | Notes |
|---|---|---|
| Python 3.14.2 | **844 passed, 6 skipped**, exit 0 | Latest full run on current code (Phase 9D-3). Skips are the six reasoned benchmark-data cases. |
| Python 3.12.12 | 805 passed, 6 skipped, exit 0 | Pre-Phase-9D code (Phase 9C); current code not yet re-run there. |
| Python 3.13.9 | 785 passed, 23 skipped, exit 0 | Non-GUI suite green; GUI tests skipped because that environment's PyQt6 QtWidgets DLL fails to load (environment defect, disclosed — not counted as GUI verification). |

Run it yourself with:

```bash
python -m pytest -q -rs
```

Static gates at pinned versions (`ruff==0.17.7`, `mypy==2.4.1`): Ruff
security rules **0 findings**; Mypy **0 errors in 62 source files**
(both re-verified at Phase 9D-3).

**Not yet verified:** GitHub Actions has never executed (the prepared
workflow — Ubuntu/Windows × 3.12/3.13 gating, 3.14 compatibility, static
and wheel-smoke jobs — is in `.github/workflows/tests.yml` awaiting first
publication); Ubuntu has never been executed locally or remotely; native
(non-offscreen) Windows GUI behaviour has not been manually checked.

## Scientific validation (scoped)

- **Independent numerical references:** every implemented equation has an
  independently re-derived reference implementation
  (`validation/independent_calculations/`, machine-checked for
  independence) agreeing within stated tolerances; see
  `validation/SCIENTIFIC_EQUATION_REGISTRY.md` (E-01…E-62) and
  `validation/SCIENTIFIC_VALIDATION_LIMITATIONS.md` (read that first).
- **Published-data benchmarks:** power factor and ZT compared against
  digitised published curves for four specimens (Bi₂Te₃-, PbTe-, SiGe-based)
  in `tests/experimental_benchmarks/` — maximum deviations on the suite
  grids are PF 1.26–3.82 % and ZT 1.26–7.59 % (setups and edge effects are
  documented in `docs/EXPERIMENTAL_BENCHMARK_VALIDATION.md`). Other
  quantities are verified as implementations but are **not** experimentally
  validated.
- **Golden baseline** (`tests/golden/baseline_outputs.json`) is a
  self-generated regression snapshot, not scientific validation.
