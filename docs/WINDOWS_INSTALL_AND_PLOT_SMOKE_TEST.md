# Windows installation and plot smoke test — Seebeck-Prime 0.1.2

This is a local working revision. It has not been publicly released.

## 1. Install

Open PowerShell in the extracted project directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If Python 3.12 is not installed, use the Python version supported by the project metadata and rerun the tests before using the application for research.

## 2. Launch

```powershell
python main.py
```

The application writes a rotating diagnostic log to:

```text
<project-folder>\logs\seebeck_prime.log
```

If the project folder is not writable, the fallback location is:

```text
%USERPROFILE%\Seebeck-Prime\logs\seebeck_prime.log
```

A plotting failure should now be logged with a traceback and presented in a user-facing dialog; it should not be silently allowed to escape the guarded plotting callbacks.

## 3. Recheck the previously failing plot

Use the same input file and same plot action that previously caused the program to disappear. Record:

- Input filename (do not send private data if it contains confidential information).
- Plot type and selected options.
- Whether the application remains open.
- Any text shown in the error dialog.
- The corresponding timestamp and traceback from `logs\seebeck_prime.log`.

## 4. Minimum GUI acceptance sequence

1. Open a normal dataset and plot Seebeck vs. temperature.
2. Plot electrical conductivity, power factor, total κ, κL, κe and ZT.
3. Toggle error bars and recreate plots.
4. Create a custom multi-panel plot.
5. Open and plot SPB analysis, including the Lorenz analysis figure.
6. Plot Hall and Arrhenius analysis.
7. Open the Kappa tool, plot Cp/α/κ and enable the Dulong–Petit overlay.
8. Export at least one PNG and one PDF.
9. Close each figure and repeat the plotting sequence at least 10 times.
10. Confirm the application remains responsive and that the number of open windows returns to baseline after closing them.

Do not mark Windows GUI acceptance complete until these steps pass on the actual Windows/Qt installation.
