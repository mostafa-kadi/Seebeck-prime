# User guide (short tour)

For full detail see the top-level `README.md` (Data Entry, Error
Propagation, Analysis Tools, Plotting) and `examples/README.md`. This page
is the shortest path from install to a first result.

## 1. Launch and load the example

```bash
python main.py
```

In the GUI: **File → Open** `examples/example_dataset.csv` (SI units,
labelled headers), then **Calculate All** (or edit any input cell — the
table recalculates automatically). Power factor, electronic/lattice
thermal conductivity and ZT appear next to the inputs. The synthetic
example is documented in `examples/README.md`.

## 2. Units — how import and display work

- Internal storage is always SI (K, S/m, V/K, W/(m·K)).
- **File import:** a unit in a column header — e.g. `Seebeck (uV/K)`,
  `Conductivity (S/cm)`, `Temperature (°C)` — is authoritative and
  converted; the toolbar selection is never applied to a labelled column.
  Unlabelled columns are interpreted in the current toolbar units, and
  **File → Open** confirms those assumptions first. Unsupported explicit
  units are rejected with an explanation.
- **Exports** (main table) are canonical SI with explicit unit headers
  and no blank trailing rows, so re-opening them reproduces the same
  values under any toolbar settings.
- Hand-typed/pasted cells are interpreted in the *displayed* units
  (headers show the current unit per column). Paste preserves full
  precision for untouched cells; invalid numeric text is rejected with a
  warning and the previous value restored (the application does not crash).

## 3. Typical workflow

1. Load or enter T / σ / S / κ per sample (paste from a spreadsheet works).
2. Choose the Lorenz method in the toolbar: Sommerfeld constant (default
   2.44e-8), Kim empirical, or SPB Fermi–Dirac (with scattering λ).
3. **Add Error Bars** for uncertainty propagation (percentage mode, or
   file-based mode from four-probe / laser-flash / raw-Seebeck files —
   see README).
4. Tools menu: Kappa tool (α·Cp·ρ, interpolation onto the main table),
   SPB modeller, Hall mobility, weighted mobility, device efficiency,
   multi-sample comparison. Hall and SPB tools need data the main table
   does not contain: measured Hall coefficients and carrier densities
   are entered/imported in those dialogs (mapped by temperature, with
   provenance shown) — they are never inferred from Seebeck or
   conductivity. Weighted mobility follows Snyder et al. (2020) Eq. 1;
   its ~3% accuracy statement applies for |S| > 20 µV/K.
5. Plot and export (CSV/XLSX/TXT/TSV; figures as PDF/SVG/EPS/TIFF/PNG).
   Main-table plots use the toolbar display units (values and labels
   match, including °C); plot-data XLSX export carries the plotted
   source data at full precision where attached.

## 4. Headless / scripted use

The domain layer is GUI-independent — see the *Headless Python API*
example in `README.md` and run `examples/headless_analysis.py` for a
complete file-based example.

## 5. Before you interpret results

Read [limitations.md](limitations.md) — in particular the Lorenz-model
conditionality, the weighted-mobility status (published equation
implemented; no specimen-level experimental validation), and the
kappa-tool unit assumption. Validation evidence and its exact scope are summarised
in [validation.md](validation.md).
