# Seebeck Prime

**Seebeck Prime** is an open-source, reproducible scientific analysis platform designed for thermoelectric materials research. It automates the calculation of transport properties, performs rigorous analytical and statistical error propagation, provides advanced interactive plotting, and models electronic and thermal transport mechanisms.

> **Project status:** The public source repository is available at [github.com/mostafa-kadi/Seebeck-prime](https://github.com/mostafa-kadi/Seebeck-prime); the package is **not** published on PyPI (install from the repository or a release archive). All test results quoted in this document were verified **locally** (Windows, Python 3.14.2 in-tree and Python 3.12.10 from the extracted source distribution, 2026-12-16). A cross-platform GitHub Actions workflow (`.github/workflows/tests.yml`) runs on Ubuntu and Windows — see the repository's Actions tab for current per-run results.

![Seebeck Prime main window with the example dataset loaded](docs/assets/seebeck_prime_gui.png)

*Main window with the synthetic example dataset loaded and properties recalculated (capture of the running application; see also `docs/installation.md` and `docs/user_guide.md`).*

---

## Authoritative Project Documentation

For architecture decisions, verified migration tasks, physical equations, and publication validation, consult the authoritative documentation in [`docs/`](docs/) and [`validation/`](validation/):

1. **[System Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)**  
   As-built system boundary definitions, codebase layout, architectural constraints (no DFT, no web scrapers, PC-practical), and the remaining target components.
2. **[Scientific Model Register (`docs/SCIENTIFIC_MODEL_REGISTER.md`)](docs/SCIENTIFIC_MODEL_REGISTER.md)**  
   Definitive scientific catalog covering governing formulas, input/output units, physical assumptions, limitations, and literature citations for core transport ($PF, \kappa_e, \kappa_L, ZT$), carrier models (Hall, weighted mobility, SPB, Pisarenko), and uncertainty propagation.
3. **[Experimental Benchmark Validation (`docs/EXPERIMENTAL_BENCHMARK_VALIDATION.md`)](docs/EXPERIMENTAL_BENCHMARK_VALIDATION.md)**
   Validation of the calculation engine **and the complete workflow** against published experimental measurements (Bi₂Te₃-, PbTe- and SiGe-based, digitised from peer-reviewed papers by the StarryData project): power factor and figure of merit for four materials, the Seebeck-derived Lorenz mode, the three instrument importers, multi-sample processing, weighted mobility, the SPB inversion and the desktop workflow end-to-end. The benchmark framework is in [`tests/experimental_benchmarks/`](tests/experimental_benchmarks/).
4. **[Scientific Equation Audit (`docs/SCIENTIFIC_EQUATION_AUDIT.md`)](docs/SCIENTIFIC_EQUATION_AUDIT.md)**
   Equation-by-equation verification of the physical models, dimensional analysis, unit-conversion audit, independent numerical verification, identified errors with severities, and the corrections implemented.
5. **[Comprehensive Scientific Validation Package (`validation/README.md`)](validation/README.md)**
   Evidence: the equation registry (E-01…E-62) with per-equation status (31 numerically verified, 23 numerically verified but physically conditional, 5 experimentally benchmarked within a defined scope, 3 not yet validated), 31 recorded independent-reference comparisons, the full suite (**907 collected, 901 passed, 6 skipped, 0 failed** in-tree on Python 3.14.2 (Windows, 2026-12-16) and from the extracted source distribution in a Python 3.12.10 environment, plus 32/32 installed-wheel smoke checks; every skip reasoned), 126 passed, 6 skipped inside `tests/experimental_benchmarks/`, the published-material benchmark landscape, and an explicit statement of what remains unverified. Numerical verification is not experimental validation; read `validation/SCIENTIFIC_VALIDATION_LIMITATIONS.md` first.

---

## Table of Contents
- [Getting Started](#getting-started)
- [Headless Python API](#headless-python-api)
- [Data Entry & Processing](#data-entry--processing)
- [Error Propagation & Uncertainty Analysis](#error-propagation--uncertainty-analysis)
- [Analysis Tools](#analysis-tools)
    - [Thermal Conductivity (Kappa) Tool](#thermal-conductivity-kappa-tool)
    - [Device Efficiency Calculator](#device-efficiency-calculator)
    - [Weighted Mobility](#weighted-mobility)
- [Plotting & Visualization](#plotting--visualization)
- [Architecture](#architecture)
- [Scientific Status & Capability Boundaries](#scientific-status--capability-boundaries)
- [Licence](#licence)
- [Citation](#citation)
- [Support](#support)

---

## Getting Started

### Prerequisites & Installation
See [`docs/SUPPORTED_PYTHON.md`](docs/SUPPORTED_PYTHON.md) for the verified Python-version status. In short: **Python 3.12 or 3.13** are the officially supported versions (full suite verified locally on Python 3.14.2 on Windows and on Python 3.12.10 from the extracted source distribution, 2026-12-16; the CI workflow runs 3.12/3.13 — plus non-gating 3.14 compatibility — on Ubuntu and Windows). Step-by-step setup is in [`docs/installation.md`](docs/installation.md); first-run workflow in [`docs/user_guide.md`](docs/user_guide.md); evidence summary in [`docs/validation.md`](docs/validation.md); consolidated limitations in [`docs/limitations.md`](docs/limitations.md).

**Option A — install the wheel (recommended, once published to PyPI):**
```bash
pip install seebeck-prime
```
This installs the complete runtime dependency set: NumPy, SciPy, pandas, Matplotlib, SciencePlots, PyQt6, openpyxl, qtawesome. Until publication, use Option B.

**Option B — from a local source copy:**
```bash
cd <path-to-the-extracted-source-tree>
pip install -r requirements.txt
```

> **Windows note:** the PyQt6 combination verified on the development machine is **PyQt6 6.9.1**; the newest PyQt6 (6.12) failed to load `QtWidgets` on that machine's Windows build with a DLL entry-point error (`0xc0000139`). If you see the same error, pin the binding: `pip install PyQt6==6.9.1`.

### Launch Desktop Application
To launch the PyQt6 interactive graphical interface:
```bash
python main.py
```

Typical first workflow: **File → Open** `examples/example_dataset.csv` → properties calculate automatically (edit any input cell to recalculate) → use **Calculate All**, the **Analyze** tools and plotting as needed → **File → Save As** exports canonical SI values with explicit unit headers (CSV/XLSX/TXT/TSV). See [`docs/user_guide.md`](docs/user_guide.md).

### Running the Test Suite
Run the full test suite (unit tests, architecture-boundary tests, golden-output regression baseline, and startup smoke tests):
```bash
python -m pytest -q
```

Notes:
- The golden-output baseline (`tests/golden/baseline_outputs.json`) characterizes the current scientific outputs of the domain/application layers. It is a self-generated regression snapshot — **not** scientific validation. Regenerate it deliberately (after an approved scientific change) with:
  ```bash
  python scripts/generate_golden_baseline.py
  ```
  and review the resulting JSON diff.
- One test (`import main` GUI smoke) is skipped automatically on machines where the PyQt6 widgets library cannot load; it runs wherever Qt loads (normal desktop environments, and in CI once the prepared workflow executes after publication).
- A synthetic example dataset and a headless usage script are provided in [`examples/`](examples/README.md) (`example_dataset.csv`, `example_dataset.txt`, `headless_analysis.py`).

---

## Headless Python API

The scientific domain layer in `seebeck_prime.domain` is strictly GUI-independent and can be imported directly into Python scripts, Jupyter notebooks, or batch workflows without launching Qt:

```python
import numpy as np
from seebeck_prime.domain import calculate_pf, calculate_kappa_e, calculate_kappa_l, calculate_zt
from seebeck_prime.domain.units import celsius_to_kelvin
from seebeck_prime.plugins.electronic import reduced_fermi_level_from_seebeck, generate_pisarenko_curve

# Temperature array in Celsius converted to Kelvin
T_C = np.array([100.0, 200.0, 300.0])
T_K = np.array([celsius_to_kelvin(t) for t in T_C])

# Transport properties (in SI base units: S in V/K, sigma in S/m, kappa in W/mK)
S = np.array([-180e-6, -210e-6, -230e-6])
sigma = np.array([1200e2, 850e2, 600e2])
kappa = np.array([1.6, 1.4, 1.25])

# Calculate derived properties
PF = calculate_pf(S, sigma)
kappa_e = calculate_kappa_e(sigma, T_K)
kappa_l = calculate_kappa_l(kappa, kappa_e)
ZT = calculate_zt(PF, T_K, kappa)

print("ZT values:", ZT)
```

---

## Data Entry & Processing

The main application features a spreadsheet-like interface for managing experimental thermoelectric datasets.

### Primary Input Columns
1. **Temperature ($T$)**: Independent experimental variable (Units: $\text{K}$ or $^\circ\text{C}$).
2. **Electrical Conductivity ($\sigma$)**: (Units: $\text{S/cm}$ or $\text{S/m}$).
3. **Seebeck Coefficient ($S$)**: (Units: $\mu\text{V/K}$ or $\text{V/K}$).
4. **Thermal Conductivity ($\kappa$)**: (Units: $\text{W}/(\text{m}\cdot\text{K})$). *Can be entered directly or imported via the Kappa Tool.*

### Automatic Calculations
Once primary data is entered, the application automatically computes:
* **Power Factor ($PF$)**: $S^2 \sigma$
* **Electronic Thermal Conductivity ($\kappa_e$)**: Wiedemann–Franz law ($\kappa_e = L \sigma T$).
  * *Default:* app-wide conventional rounded Sommerfeld value $L_0 = 2.44 \times 10^{-8}\ \text{W}\cdot\Omega/\text{K}^2$ (`DEFAULT_LORENZ` in `domain/physical_constants.py`, author decision SE-015; the exact $(\pi^2/3)(k_B/e)^2 = 2.4430045 \times 10^{-8}$ is retained there as `SOMMERFELD_LORENZ_EXACT` for reference).
  * *Dynamic:* "Seebeck-Derived" Kim et al. SPB empirical estimate.
* **Lattice Thermal Conductivity ($\kappa_L$)**: $\kappa_{\text{total}} - \kappa_e$
* **Figure of Merit ($ZT$)**: $S^2 \sigma T / \kappa_{\text{total}}$

### Unit Management & Clipboard
- Select raw measurement units via toolbar dropdowns. The application manages internal conversions to base SI units for all calculations and transforms values back to display units.
- **Clipboard Support:** Paste experimental columns directly from Excel, OriginLab, or CSV files.

### File Formats (Import / Export)
- **CSV** (`.csv`) — comma-separated (tab-separated files are also accepted on import).
- **Plain text** (`.txt`, `.tsv`) — the separator is detected automatically on import (comma, tab, semicolon, or whitespace) and `#` comment lines are ignored; exports are written tab-separated, which imports directly into Origin/Excel.
- **Excel** (`.xlsx`) — workbooks, including named multi-sheet exports for plots and Multi-Sample batches.
- Use **File → Open** / **File → Save As** to select the format; the dialog filters list all supported types.
- **Units in files:** a column header unit label — e.g. `Seebeck (uV/K)`, `Conductivity (S/cm)`, `Temperature (°C)` — is authoritative on import and is converted to SI; the toolbar selection is never applied to an explicitly labeled column. Columns without a label are interpreted in the current toolbar units, and **File → Open** asks you to confirm those assumptions before importing. An explicitly labeled but unsupported unit (e.g. `W/(cm·K)`) is rejected with an explanation rather than guessed.
- **Main-table exports** are written in canonical SI base units with explicit unit headers (`Temperature (K)`, `Electrical Conductivity (S/m)`, `Seebeck Coeff. (V/K)`, `Power Factor (W/(m·K²))`, `Thermal Cond. (W/(m·K))`, …) and without trailing blank rows, so reopening an exported file reproduces the same physical quantities regardless of toolbar settings.

---

## Error Propagation & Uncertainty Analysis

Seebeck Prime implements first-order **Multivariate Gaussian Error Propagation** to calculate formal measurement uncertainties.

Activate uncertainty analysis by clicking **"Toggle Error Bars"** in the toolbar:

### 1. Percentage Mode (Manual)
Specify uniform percentage uncertainties (e.g., $5\%$ for Seebeck, $7\%$ for conductivity, $8\%$ for thermal conductivity). The system propagates standard errors to derived quantities ($PF$, $\kappa_e$, $\kappa_L$, $ZT$).

### 2. File-Based Rigorous Mode
Processes raw instrument data directly:
* **Specimen Geometry:** Length, width, thickness, and caliper uncertainties ($\delta l, \delta w, \delta t$).
* **Raw Files:**
  * **Four-Probe / Resistivity File:** Computes geometric error and voltage scatter.
  * **Laser Flash (LFA) File:** Propagates diffusivity ($\alpha$), heat capacity ($C_p$), and density ($\rho$) errors.
  * **Raw Seebeck File:** Determines $\delta S$ from the standard linear regression error of $\Delta V$ vs $\Delta T$.

---

## Analysis Tools

### Thermal Conductivity (Kappa) Tool
Located under the **Analyze** menu:
* Computes $\kappa = \alpha \cdot C_p \cdot \rho$ from raw LFA flash data.
* Temperature interpolation allows matching laser flash temperatures to electrical transport setpoints.
* High-temperature **Dulong-Petit** limit calculation based on chemical formula unit stoichiometry.

### Device Efficiency Calculator
Estimates theoretical maximum conversion efficiency $\eta_{\max}$ and cumulative engineering figure of merit $ZT_{\text{eng}}$ across specified cold ($T_c$) and hot ($T_h$) junction temperatures using Snyder et al. integration methods.

### Weighted Mobility ($\mu_W$)
Evaluates electronic transport quality independent of carrier concentration using Snyder et al. (2020) Equation 1 (Adv. Mater. 32, 2001537), allowing direct comparison of intrinsic electronic performance across different doping series. Inputs: resistivity [mΩ·cm], temperature [K], Seebeck [µV/K]; output [cm²/(V·s)]. The published ~3% accuracy qualification applies for |S| > 20 µV/K. Weighted mobility is not the Hall mobility, and this implementation has no specimen-level experimental validation in this project (see below).

---

## Plotting & Visualization

* **Multi-Property Plotting:** Automatically generates coordinated Matplotlib windows for all key thermoelectric properties vs temperature.
* **Publication Formatting:** Uses SciencePlots journal-inspired styles with a non-LaTeX configuration, consistent typography, inward ticks, and 600-DPI raster export. Export figures as PDF, SVG, EPS, TIFF, or PNG; check the target journal's exact figure specifications before submission.
* **Error Visualization:** Error bars corresponding to standard uncertainties are automatically overlaid when error mode is active.

---

## Architecture

Seebeck Prime is a **layered modular monolith** with a strictly one-directional dependency rule, enforced by automated architecture tests:

```
main.py (composition root)
   └─ gui  →  presentation  →  application  →  domain
                                     ▲
infrastructure (pandas adapter) ─────┘   implements the TabularDataStore port
plugins/  re-exports domain only
```

- **`domain/`** (13 modules, 2,012 LOC) — pure science: transport calculations, uncertainty propagation, unit vocabulary, SPB / Hall / phonon / device-efficiency models, validation. No GUI, no filesystem access.
- **`application/`** (11 modules, 1,262 LOC) — use cases, measurement-table processing, table schema, the `TabularDataStore` port, the table-facing unit-conversion front end.
- **`presentation/`** (23 modules, 4,192 LOC) — table/plot orchestration, notices, and the 9 dialogs (`dialogs/`); owns no scientific calculations (enforced by test).
- **`gui/`** (4 modules, 652 LOC) — main-window composition only; `main.py` is the single place a concrete persistence adapter is wired.
- **`infrastructure/`** (2 modules, 84 LOC) — pandas-backed tabular data store.
- **`plugins/`** (6 modules, 136 LOC) — domain re-exports.

Measured 2026-11-13: **60 modules / 8,359 non-blank LOC**; the import graph is acyclic and every edge points inward (`tests/test_architecture_dependencies.py`, 25 tests; `tests/test_import_root.py`, 7 tests). Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/CODE_SKELETON.md`](docs/CODE_SKELETON.md).

---

## Scientific Status & Capability Boundaries

Honesty boundaries, stated up front (full detail in the validation package):

- **Independent numerical verification is recorded per equation where the registry marks an independent reference** (the machine-checked reference module is `validation/independent_calculations/`); the per-equation status (numerical / physical / experimental) lives in `validation/SCIENTIFIC_EQUATION_REGISTRY.md` and `validation/remediation/EQUATION_STATUS_MAPPING.csv`.
- **Numerically verified is not the same as experimentally validated.** The published-measurement benchmark evidence covers **power factor and figure of merit for four specimens** (Bi₂Te₃-, PbTe- and SiGe-based, digitised from peer-reviewed papers via the StarryData project); other quantities are verified as implementations but are **not** validated against independent experiments.
- **Not implemented** (documented boundaries, not oversights): raw V/I → σ measurement chain, covariance-aware uncertainty propagation, Kane/Dingle/multiband Lorenz models, two-band models.
- The **weighted-mobility implementation** now reproduces Snyder et al. (2020) Equation 1 exactly (REPAIR-1 correction of the second shape term; D-12) and is independently verified against that published equation. It remains **experimentally unvalidated** in this project: no usable published mobility reference exists in the benchmark set.
- The golden-output regression baseline is a self-generated snapshot, **not** scientific validation.
- **Kappa-tool file import assumes its dialog units** (α in mm²/s, Cp in J/g·K): a laser-flash file in other α/Cp units must be converted beforehand (see [`docs/limitations.md`](docs/limitations.md)).
- **Unlabeled temperatures** in legacy instrument files fall back to a magnitude heuristic with an explicit warning; label the column `(K)` or `(°C)` to make interpretation exact.
- **Not yet verified:** native-desktop GUI behaviour is pending manual verification (all GUI evidence is offscreen automation); the local Python 3.13.9 environment's PyQt6 DLL cannot load, so GUI evidence there is absent (disclosed, not counted as passed). GitHub Actions status: see the repository's Actions tab for current per-run results.

---

## Licence

Seebeck Prime is released under the **MIT Licence** — see [`LICENSE`](LICENSE) (also provided as `Licence.txt` for the SoftwareX repository requirement). Third-party dependencies (including PyQt6, installed separately via pip and not bundled into Seebeck Prime's wheel) and redistributed data (Starrydata, CC BY 4.0) are inventoried in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

---

## Citation

If you use Seebeck Prime in your research, please cite it using the metadata in [`CITATION.cff`](CITATION.cff) (version 1.0.0; public source repository: [github.com/mostafa-kadi/Seebeck-prime](https://github.com/mostafa-kadi/Seebeck-prime)) or the accompanying SoftwareX article. A permanent DOI (Zenodo) has not been minted; cite the repository and the `CITATION.cff` metadata.

---

## Support

Questions, bug reports and feature requests: please contact the corresponding author at mostafa.kadi22@kyudai.jp. A public issue tracker will be linked here once the repository is published (see `manuscript/SoftwareX/SOFTWARE_METADATA.md`).
