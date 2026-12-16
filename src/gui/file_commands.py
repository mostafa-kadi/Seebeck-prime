"""Presentation commands for table-file workflows."""

from __future__ import annotations

import os

import numpy as np
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from seebeck_prime import APP_TITLE
from seebeck_prime.application.table_schema import EXPORT_HEADERS

_PRIMARY_COLUMNS = [
    "Temperature",
    "Electrical Conductivity",
    "Seebeck Coeff.",
    "Thermal Cond.",
]

_TOOLBAR_UNIT_ATTRS = {
    "Temperature": ("temp_combo", "temp"),
    "Electrical Conductivity": ("ec_combo", "ec"),
    "Seebeck Coeff.": ("seebeck_combo", "seebeck"),
    "Thermal Cond.": (None, "k"),
}


def _toolbar_unit(app, canonical: str) -> str:
    """Current toolbar display unit for a canonical main-table column."""
    attr, units_key = _TOOLBAR_UNIT_ATTRS.get(canonical, (None, None))
    combo = getattr(app, attr, None) if attr else None
    if combo is not None:
        return combo.currentText()
    return str(getattr(app, "units", {}).get(units_key, "?"))


def _import_unit_summary(app, detected: dict, found) -> tuple[str, dict]:
    """Per-column import-unit lines plus the assumed (unlabeled) units."""
    lines = []
    assumed = {}
    for canonical in _PRIMARY_COLUMNS:
        if canonical not in found:
            continue
        if canonical in detected:
            lines.append(f"{canonical}: {detected[canonical]} (from file header)")
        else:
            assumed[canonical] = _toolbar_unit(app, canonical)
            lines.append(
                f"{canonical}: no unit in file - assuming toolbar unit "
                f"{assumed[canonical]}"
            )
    return "\n".join(lines), assumed


def new_file(app) -> None:
    app.reset_and_create_new_sheet()
    app.current_file_path = None
    app.setWindowTitle(f"{APP_TITLE} - New Project")


def open_file(app) -> None:
    file_path, _ = QFileDialog.getOpenFileName(
        app,
        "Open Data File",
        "",
        "Data Files (*.csv *.xlsx *.txt *.tsv);;CSV (*.csv);;Excel (*.xlsx);;Text Files (*.txt *.tsv)",
    )
    if not file_path:
        return

    try:
        df = app.table_file_service.load(file_path)
        if df.empty:
            QMessageBox.warning(app, "File Empty", "The selected file contains no data.")
            return

        if hasattr(app, "_get_mapped_dataframe_with_units"):
            mapped_df, detected_units, found = app._get_mapped_dataframe_with_units(df)
        else:  # minimal fakes without the units-aware mapper
            mapped_df = app._get_mapped_dataframe(df)
            detected_units, found = {}, set(mapped_df.columns)

        missing = [c for c in _PRIMARY_COLUMNS if c not in found]
        if missing:
            QMessageBox.warning(
                app,
                "Missing required columns",
                "Could not find required column(s): "
                + ", ".join(missing)
                + ".\n\nThe file needs columns for Temperature, Electrical "
                "Conductivity, Seebeck Coeff. and Thermal Cond. "
                "(unit labels such as '(uV/K)' or '(S/cm)' are optional).",
            )
            return

        summary, assumed = _import_unit_summary(app, detected_units, found)
        if assumed:
            answer = QMessageBox.question(
                app,
                "Import units",
                summary
                + "\n\nColumns without a unit label will be interpreted in "
                "the toolbar units shown above. Import anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        app.load_data_into_table(mapped_df, detected_units=detected_units)
        app.current_file_path = file_path
        app.setWindowTitle(
            f"{APP_TITLE} - {os.path.basename(file_path)}"
        )
        app.statusBar().showMessage(f"Imported units: {summary.replace(chr(10), '; ')}", 8000)
        app.recalculate_all_properties()
    except Exception as exc:
        QMessageBox.critical(app, "Error", f"Could not open file:\n{exc}")


def save_file(app) -> None:
    if app.current_file_path:
        _write_to_file(app, app.current_file_path)
    else:
        save_as_file(app)


def save_as_file(app) -> None:
    file_path, _ = QFileDialog.getSaveFileName(
        app, "Save Data As", "", "CSV Files (*.csv);;Excel Files (*.xlsx);;Text Files (*.txt *.tsv)"
    )
    if not file_path:
        return

    if _write_to_file(app, file_path):
        app.current_file_path = file_path
        app.setWindowTitle(
            f"{APP_TITLE} - {os.path.basename(file_path)}"
        )


def _write_to_file(app, path: str) -> bool:
    try:
        # app.data holds SI base units and is kept current on every cell
        # edit, paste and load; export it directly at full precision.
        # (Syncing back from the formatted table cells first would round
        # every value to its .5g display precision on each save.)
        # Export with explicit unit labels (see
        # table_schema.EXPORT_HEADERS) and without trailing buffer rows,
        # so a reload reproduces the same data.
        frame = app.data.copy()
        has_value = np.flatnonzero(frame.notna().any(axis=1).to_numpy())
        if len(has_value):
            frame = frame.iloc[: int(has_value[-1]) + 1]
        else:
            frame = frame.iloc[0:0]
        frame = frame.rename(
            columns=lambda c: EXPORT_HEADERS.get(c, c)
        )
        app.table_file_service.save(frame, path)
        app.statusBar().showMessage(f"Saved to {path}", 3000)
        return True
    except Exception as exc:
        QMessageBox.critical(app, "Save Error", f"Could not save file:\n{exc}")
        return False
