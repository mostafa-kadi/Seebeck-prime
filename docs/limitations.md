# Known limitations

Consolidated from `README.md` (Scientific Status), `docs/KNOWN_ISSUES.md`
and the Phase 9/10 audits. Nothing here is hidden: these boundaries are
part of the software's documented behaviour.

## Scientific / model limitations

- **Weighted mobility (D-12, corrected in REPAIR-1):** the implementation
  now reproduces Snyder et al. (2020) Equation 1 exactly (verified
  against the published expression; see
  `validation/remediation/WEIGHTED_MOBILITY_AUDIT.md` addendum) and is
  finite at S = 0. It remains **experimentally unvalidated** in this
  project (no usable published mobility reference exists here), and the
  paper's ~3% accuracy statement applies only for |S| > 20 µV/K.
- **SPB model conditionality:** single parabolic band only, with the
  chosen scattering parameter; no Kane/non-parabolic, multiband, or
  bipolar modelling. Effective mass / carrier density are model-derived,
  not measurements.
- **Lorenz choices matter:** constant (app-wide rounded Sommerfeld
  2.44e-8), Kim-empirical (acoustic-context), and SPB estimates can differ
  materially (e.g. ~35 % for the SiGe:P benchmark at λ=0); κL inherits that
  sensitivity. Report the method used with any result.
- **Uncertainty propagation** is first-order with independent inputs;
  covariance-aware propagation is not implemented.
- **No raw V/I → σ chain:** instrument files must supply conductivity
  (four-probe) or ΔV/ΔT pairs (raw Seebeck); the full voltage/current →
  resistance → resistivity chain is out of scope.
- Legacy instrument importers now honour declared header units. Residual
  caveats: unlabeled temperatures fall back to a magnitude heuristic
  **with an explicit warning**; the Kappa-tool file import (below) still
  assumes dialog units for α/Cp.

## Kappa tool α/Cp limitation (deferred fix)

The Kappa dialog's *file* import places α/Cp values into columns headed
mm²/s and J/g·K without reading file header units. A laser-flash file in
cm²/s or J/(kg·K) would therefore compute κ incorrectly (×0.01 / ×1000
respectively). Manual entry under the visible headings is unaffected.
Fix (header-unit detection in the dialog import) is planned but not yet
implemented — until then, only import files already in mm²/s, J/g·K and
W/mK, or convert them beforehand.

## Platform / verification limitations

- **GitHub Actions has never executed** (project not yet published);
  Ubuntu has never been executed locally or remotely. The prepared
  workflow is future-ready configuration, not evidence.
- **Native Windows GUI** (real display, OS clipboard, fonts/DPI) has not
  been manually verified; GUI evidence is offscreen automation.
- **Python 3.13 local Qt:** the local 3.13.9 environment's PyQt6 cannot
  load QtWidgets (DLL error), so GUI verification there is absent —
  disclosed, not counted as passed.
- Table cells display ~5 significant figures (.5g); displayed text is
  cosmetic — stored/exported values are full precision, but *copying*
  cells to an external spreadsheet copies the displayed (rounded) text.
