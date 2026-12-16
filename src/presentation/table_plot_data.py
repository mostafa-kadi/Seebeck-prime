"""Prepare main-table columns for presentation plots without Qt dependencies.

The helper consumes explicit inputs: a pandas DataFrame and an error-bar flag.
Main-window-like objects are still accepted for backward compatibility, but the
canonical call passes data and configuration explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd
import numpy as np

from seebeck_prime.application.table_schema import (
    COL_TEMP,
    COL_EC,
    COL_SEEBECK,
    COL_PF,
    COL_K_TOTAL,
    COL_K_E,
    COL_K_L,
    COL_ZT,
)

_COL_MAP = {
    COL_TEMP: ("Temperature", None),
    COL_EC: ("Electrical Conductivity", "±σ"),
    COL_SEEBECK: ("Seebeck Coeff.", "±S"),
    COL_PF: ("Power Factor", "±PF"),
    COL_K_TOTAL: ("Thermal Cond.", "±κ"),
    COL_K_E: ("Electronic TC", "±κₑ"),
    COL_K_L: ("Lattice TC", "±κₗ"),
    COL_ZT: ("ZT", "±ZT"),
}


@dataclass(frozen=True)
class PlotDataContext:
    """Explicit inputs for main-table plotting.

    ``frame`` holds base-unit data; ``error_mode`` selects uncertainty columns;
    ``header_label`` maps a column index to its displayed header text.

    The ``*_unit`` fields name the toolbar display units. Plotted
    values are converted from SI storage into exactly these units so
    that numbers and axis labels always describe the same quantity
    (REPAIR-1 WP4.2). Defaults are the SI units.
    """

    frame: pd.DataFrame
    error_mode: bool
    header_label: Callable[[int], str]
    temp_unit: str = "K"
    ec_unit: str = "S/m"
    seebeck_unit: str = "V/K"
    pf_unit: str = "W/mK²"

    def display_units(self) -> dict:
        return {
            "temp": self.temp_unit,
            "ec": self.ec_unit,
            "seebeck": self.seebeck_unit,
            "pf": self.pf_unit,
        }


def _normalize_unit(unit) -> str:
    text = str(unit).strip()
    # Unify the micro sign spellings used across toolbar/domain layers.
    return text.replace("µ", "μ")


def convert_plot_values(x, y, y_err, y_col_index, display_units):
    """Convert SI plot arrays into the selected display units.

    Returns (x, y, y_err) as lists, dropping any pair made non-finite
    by the conversion (e.g. resistivity display of sigma = 0).
    Temperature uncertainties are differences and scale 1:1 between
    K and °C, so x errors need no adjustment.
    """
    units = display_units or {}
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    yerr_arr = np.asarray(y_err, dtype=float) if y_err is not None else None

    temp_unit = _normalize_unit(units.get("temp", "K"))
    if temp_unit in ("°C", "C", "celsius"):
        x_arr = x_arr - 273.15

    if y_col_index == COL_EC:
        ec_unit = _normalize_unit(units.get("ec", "S/m"))
        if ec_unit == "S/cm":
            y_arr = y_arr / 100.0
            if yerr_arr is not None:
                yerr_arr = yerr_arr / 100.0
        elif ec_unit in ("Ohm-cm", "Ω·cm", "Ω-cm", "Ohm·cm"):
            with np.errstate(divide="ignore", invalid="ignore"):
                converted_err = (
                    100.0 * yerr_arr / y_arr**2 if yerr_arr is not None else None
                )
                y_arr = 100.0 / y_arr
            yerr_arr = converted_err
    elif y_col_index == COL_SEEBECK:
        seebeck_unit = _normalize_unit(units.get("seebeck", "V/K"))
        factor = {"μV/K": 1e6, "uV/K": 1e6, "mV/K": 1e3}.get(seebeck_unit, 1.0)
        y_arr = y_arr * factor
        if yerr_arr is not None:
            yerr_arr = yerr_arr * factor
    elif y_col_index == COL_PF:
        pf_unit = _normalize_unit(units.get("pf", "W/mK²"))
        factor = {"mW/mK²": 1e3, "μW/mK²": 1e6, "uW/mK²": 1e6}.get(pf_unit, 1.0)
        y_arr = y_arr * factor
        if yerr_arr is not None:
            yerr_arr = yerr_arr * factor

    finite = np.isfinite(x_arr) & np.isfinite(y_arr)
    if yerr_arr is not None:
        # Non-finite errors (e.g. derivative at sigma=0) only drop the
        # error bar, not the point: replace with 0 here and let the
        # renderer decide; keep points whose y is finite.
        yerr_arr = np.where(np.isfinite(yerr_arr), yerr_arr, 0.0)
    return (
        x_arr[finite].tolist(),
        y_arr[finite].tolist(),
        yerr_arr[finite].tolist() if yerr_arr is not None else None,
    )


def get_table_data(
    frame: pd.DataFrame,
    y_col_index: int,
    error_mode: bool = False,
    display_units=None,
):
    """Return aligned, x-sorted plot arrays with the legacy missing-data rules.

    SI storage values are converted into ``display_units`` (toolbar
    units) when supplied, so plotted numbers match their axis labels.
    With no ``display_units`` the SI values are returned unchanged.

    Backward compatibility: if ``frame`` exposes ``.data`` and ``.error_mode``
    (a main-window-like object), it is unwrapped to the established behavior.
    """
    if hasattr(frame, "data") and hasattr(frame, "error_mode"):
        error_mode = frame.error_mode
        frame = frame.data

    x_col = _COL_MAP[COL_TEMP][0]
    y_col, y_uncertainty_col = _COL_MAP[y_col_index]

    if x_col not in frame.columns or y_col not in frame.columns:
        return None, None, None, None

    x_raw = pd.to_numeric(frame[x_col], errors="coerce")
    y_raw = pd.to_numeric(frame[y_col], errors="coerce")
    x_error_raw = pd.Series([0.0] * len(frame))
    y_error_raw = (
        pd.to_numeric(frame[y_uncertainty_col], errors="coerce")
        if error_mode and y_uncertainty_col and y_uncertainty_col in frame.columns
        else pd.Series([0.0] * len(frame))
    )

    combined = pd.DataFrame(
        {"x": x_raw, "y": y_raw, "x_err": x_error_raw, "y_err": y_error_raw}
    ).dropna(subset=["x", "y"])
    finite = np.isfinite(combined["x"].to_numpy(dtype=float)) & np.isfinite(
        combined["y"].to_numpy(dtype=float)
    )
    combined = combined.loc[finite]
    if combined.empty:
        return None, None, None, None

    combined = combined.sort_values(by="x")
    x_values = combined["x"].tolist()
    y_values = combined["y"].tolist()
    x_err_values = combined["x_err"].tolist()
    y_err_values = combined["y_err"].tolist()
    if display_units:
        # x_err is all zeros in the current pipeline (temperature
        # uncertainty is never plotted); conversion is applied to the
        # (x, y, y_err) triple and x_err is re-aligned by re-filtering
        # on the converted x/y through the same finite mask logic.
        converted_x, converted_y, converted_y_err = convert_plot_values(
            x_values, y_values, y_err_values, y_col_index, display_units
        )
        if not converted_x:
            return None, None, None, None
        # convert_plot_values may drop points (non-finite after
        # conversion); rebuild x_err for the surviving points by
        # matching on converted x (temperature conversion is monotone;
        # identity for K, shift for °C). x_err is uniformly 0 today,
        # so a same-length zero list is exact.
        return (
            converted_x,
            converted_y,
            [0.0] * len(converted_x),
            converted_y_err,
        )
    return x_values, y_values, x_err_values, y_err_values
