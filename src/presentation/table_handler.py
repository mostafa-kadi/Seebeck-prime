import logging

import pandas as pd
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHeaderView, QTableWidgetItem, QMessageBox
from seebeck_prime.application.data_mapping import (
    get_robust_mapped_dataframe as _get_robust_mapped_dataframe,
)
from seebeck_prime.application.data_mapping import (
    get_mapped_dataframe_with_units as _get_mapped_with_units,
)
from seebeck_prime.application.use_cases import interpolate_independent_uncertainty
from seebeck_prime.application.unit_conversion import convert_temperature_to_kelvin

# Shared column constants
from seebeck_prime.application.table_schema import (
    COL_TEMP,
    COL_EC,
    COL_SEEBECK,
    COL_PF,
    COL_K_TOTAL,
    COL_K_E,
    COL_K_L,
    COL_ZT,
    BASE_COLUMN_COUNT,
    COLUMN_HEADERS,
    ERROR_COLUMN_HEADERS,
    INPUT_COLUMNS_BASE,
)

logger = logging.getLogger(__name__)


def get_column_headers(error_mode=False):
    return ERROR_COLUMN_HEADERS if error_mode else COLUMN_HEADERS


def get_input_columns(error_mode=False):
    if not error_mode:
        return INPUT_COLUMNS_BASE
    # In error mode (without ±T): T=0, EC=1, S=3, K=7
    return [0, 1, 3, 7]


def setup_table_properties(app):
    """Sets visual and behavioral properties for the main table."""
    headers = get_column_headers(app.error_mode)
    app.table.setColumnCount(len(headers))
    app.table.setHorizontalHeaderLabels(headers)

    header = app.table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    # Use stretch for last section only if not too many columns
    header.setStretchLastSection(not app.error_mode)

    # Enable sorting (optional, can be messy with manual edits)
    app.table.setSortingEnabled(False)


def _clear_modified_cells(app):
    modified = getattr(app.table, "paste_modified_cells", None)
    if isinstance(modified, set):
        modified.clear()


def reset_and_create_new_sheet(app, rows=100):
    """Clears the table and creates a new empty sheet."""
    app.table.clearContents()
    _clear_modified_cells(app)
    app.table.setRowCount(rows)
    headers = get_column_headers(app.error_mode)
    # Initialize empty data frame
    app.data = pd.DataFrame(columns=headers, index=range(rows))
    # Fill with NaNs (or empty strings logic handled elsewhere)


def update_headers(app):
    """Update table headers to reflect current unit selections."""
    # This logic rebuilds headers based on current unit combos
    new_headers = list(app.HEADERS)

    # Map column logical names to the combo boxes holding their units
    # Note: Using hardcoded indices or a mapping is fine
    # Temperature (col 0)
    # Conductivity (col 1) -> combo is self.unit_combos['Electrical Conductivity']
    # Seebeck (col 2) -> self.unit_combos['Seebeck Coeff.']
    # Total k (col 4) -> self.unit_combos['Thermal Cond.']

    unit_map = {
        0: "Temperature",
        1: "Electrical Conductivity",
        2: "Seebeck Coeff.",
        4: "Thermal Cond.",
    }

    for col_idx, key in unit_map.items():
        if key in app.unit_combos:
            combo = app.unit_combos[key]
            if combo is not None:
                unit = combo.currentText()
                base_name = app.HEADERS[col_idx]
                # If standard header doesn't have unit syntax, just append
                new_headers[col_idx] = f"{base_name} ({unit})"

    app.table.setHorizontalHeaderLabels(new_headers)


def load_data_into_table(app, df: pd.DataFrame, is_base_units=False, detected_units=None):
    """Populates the QTableWidget with data from a pandas DataFrame.

    ``detected_units`` maps canonical column names to units detected in an
    imported file's headers; a detected unit is authoritative for that
    column and overrides the toolbar selection. When it is omitted, units
    stashed by an immediately preceding ``_get_mapped_dataframe`` call (the
    legacy import path) are consumed **only for the exact frame object
    they were mapped from** - a stash left over from an earlier mapping
    must never be applied to a different frame. Values are always looked
    up by column *name*, so reordered or partial frames load correctly
    instead of crashing or silently landing in the wrong column.
    """
    # 1. Update internal data storage (and ensure base units)
    if not is_base_units:
        if detected_units is None:
            stash = getattr(app, "_import_detected_units", None)
            if isinstance(stash, dict) and stash.get("frame_id") == id(df):
                detected_units = stash.get("units")
        app.data = app._convert_df_to_base_units(df, detected_units)
    else:
        app.data = df
    app._import_detected_units = None

    # 2. Update UI (convert base -> display)
    headers = get_column_headers(app.error_mode)
    rows_needed = len(app.data)
    app.table.setRowCount(rows_needed + 50)  # Buffer
    app.table.clearContents()
    app.table.blockSignals(True)

    column_positions = {name: i for i, name in enumerate(app.data.columns)}
    for r in range(rows_needed):
        for c, col_name in enumerate(headers):
            position = column_positions.get(col_name)
            if position is not None:
                val = app.data.iat[r, position]
                if pd.notna(val):
                    # We convert units for both main columns and error columns
                    # Error columns stay in the same unit as their parent main column

                    # Determine logical column index for unit conversion
                    if app.error_mode:
                        # Map indices to logical types:
                        # 0: T, 1: Sigma, 2: Sigma_err, 3: Seebeck, 4: Seebeck_err, 5: PF, 6: PF_err, ...
                        # Mapping: 0->0, 1->1, 2->1, 3->2, 4->2, 5->3, 6->3, 7->4, 8->4, ...
                        # Formula: if c==0: 0 else: (c+1)//2
                        logical_c = 0 if c == 0 else (c + 1) // 2
                    else:
                        logical_c = c

                    display_val = app._get_display_value(val, None, logical_c)
                    item = QTableWidgetItem(str(display_val))
                    # Authoritative full-precision base-unit value, kept
                    # independently of the .5g display text so later
                    # synchronization can preserve it exactly.
                    try:
                        item.setData(Qt.ItemDataRole.UserRole, float(val))
                    except (TypeError, ValueError):
                        pass
                    app.table.setItem(r, c, item)

    _clear_modified_cells(app)
    app.table.blockSignals(False)


def _sync_df_from_table(app):
    """Reads the entire table into the self.data DataFrame in base units.

    Precision contract: cells modified by a paste/cut/delete (tracked in
    ``app.table.paste_modified_cells``) are parsed from their actual text
    at full precision. Every other numerical cell contributes its stored
    ``Qt.ItemDataRole.UserRole`` base-unit value exactly — never its
    five-significant-digit display string. A cell with neither a dirty
    mark nor a valid role falls back to the pre-sync ``app.data`` value
    when its text still equals that value's formatted display, and only
    then to parsing the text.
    """
    rows = app.table.rowCount()

    modified = getattr(app.table, "paste_modified_cells", None)
    modified_cells = set(modified) if isinstance(modified, set) else set()

    old_data = app.data if isinstance(app.data, pd.DataFrame) else pd.DataFrame()
    old_positions = {name: i for i, name in enumerate(old_data.columns)}

    data_dict = {col: [] for col in app.HEADERS}

    for r in range(rows):
        for c, col_name in enumerate(app.HEADERS):
            item = app.table.item(r, c)
            val = None
            if item and item.text().strip():
                # Apply unit conversion to both main and error columns
                if app.error_mode:
                    logical_c = 0 if c == 0 else (c + 1) // 2
                else:
                    logical_c = c

                if (r, c) in modified_cells:
                    try:
                        display_val = float(item.text().strip())
                        val, _ = app._convert_to_base_unit(display_val, None, logical_c)
                    except ValueError:
                        val = None
                else:
                    role = item.data(Qt.ItemDataRole.UserRole)
                    if (
                        isinstance(role, (int, float))
                        and not isinstance(role, bool)
                        and pd.notna(role)
                    ):
                        val = float(role)
                    else:
                        old_val = None
                        pos = old_positions.get(col_name)
                        if pos is not None and r < len(old_data):
                            old_val = old_data.iat[r, pos]
                        if (
                            old_val is not None
                            and pd.notna(old_val)
                            and item.text().strip()
                            == str(app._get_display_value(old_val, None, logical_c)).strip()
                        ):
                            val = float(old_val)
                        else:
                            try:
                                display_val = float(item.text().strip())
                                val, _ = app._convert_to_base_unit(
                                    display_val, None, logical_c
                                )
                            except ValueError:
                                val = None
            data_dict[col_name].append(val)

    app.data = pd.DataFrame(data_dict)
    if isinstance(modified, set):
        modified.clear()


def get_robust_mapped_dataframe(source_df: pd.DataFrame, search_groups):
    """
    Backward-compatible adapter for the Application column-mapping use case.
    """
    return _get_robust_mapped_dataframe(source_df, search_groups)


# Target names in main application:
# Temperature (0), Elec. Cond. (1), Seebeck (2), Thermal Cond. (4)
MAIN_TABLE_SEARCH_GROUPS = [
    ("Temperature", ["temperature", "temp", "t"]),
    ("Seebeck Coeff.", ["seebeck", "alpha", "α", "coeff", "coefficient", "s"]),
    (
        "Electrical Conductivity",
        ["sigma", "conductivity", "electrical", "ec", "resistivity", "rho"],
    ),
    ("Thermal Cond.", ["kappa", "thermal", "k", "kappa_total"]),
]


def _get_mapped_dataframe_with_units(app, source_df: pd.DataFrame):
    """
    Map source columns to the application's standard columns and also
    return the units detected in the source headers.

    Returns:
        ``(new_df, detected_units, found_targets)`` - see
        ``application.data_mapping.get_mapped_dataframe_with_units``.
    """
    mapped_df, detected_units, found = _get_mapped_with_units(
        source_df, MAIN_TABLE_SEARCH_GROUPS
    )

    # Merge into standards structure (ensure all app.HEADERS exist)
    new_df = pd.DataFrame(columns=app.HEADERS)
    for col in mapped_df.columns:
        if col in new_df.columns:
            new_df[col] = mapped_df[col]

    return new_df, detected_units, found


def _get_mapped_dataframe(app, source_df: pd.DataFrame):
    """
    Robustly maps source columns (from CSV/Excel) to the application's
    standard columns (Temperature, Seebeck, Conductivity, Thermal Cond).

    Detected header units are stashed on the app so the legacy
    ``load_data_into_table(mapped)`` sequence honors them; callers that
    need the units explicitly should use
    :func:`_get_mapped_dataframe_with_units`.
    """
    new_df, detected_units, _found = _get_mapped_dataframe_with_units(app, source_df)
    app._import_detected_units = {"units": detected_units, "frame_id": id(new_df)}
    return new_df


def on_paste_recalculate(app):
    """Slot to handle recalculation after a paste operation."""
    # Sync visual table -> internal DF
    _sync_df_from_table(app)

    # Run calcs (using the internal logic moved to app methods or new logic module)
    app.recalculate_all_properties()


def _convert_df_to_base_units(app, df: pd.DataFrame, detected_units=None):
    """Converts an entire DataFrame from display units to base units.

    A column with a unit in ``detected_units`` (from the imported file's
    header) is converted from that unit; all other columns fall back to
    the current toolbar selection, preserving the established workflow
    for unlabeled files.
    """
    detected_units = detected_units or {}
    new_df = df.copy()
    for col_idx, col_name in enumerate(app.HEADERS):
        if col_name in new_df.columns:
            unit_override = detected_units.get(col_name)
            new_df[col_name] = new_df[col_name].apply(
                lambda x, idx=col_idx, unit=unit_override: (
                    app._convert_to_base_unit(x, None, idx, unit_override=unit)[0]
                    if pd.notna(x)
                    else x
                )
            )
    return new_df


def interpolate_k_values(app, temps, k_values, unit="K", k_errs=None):
    """
    Interpolates thermal conductivity values and errors onto the main table's temperature points.
    """
    # 1. Get target temperatures from main table
    main_temps = []
    rows = app.table.rowCount()
    for r in range(rows):
        item = app.table.item(r, COL_TEMP)
        if item and item.text().strip():
            try:
                # We need the base unit (K) value.
                # Assuming the table display is updated but underlying data frame app.data is source of truth?
                # Actually, reading table item is "display" unit.
                # Safer: Read from app.data["Temperature"]
                val = app.data.at[r, "Temperature"]
                if not pd.isna(val):
                    main_temps.append((r, float(val)))
            except Exception as exc:
                logger.debug("interpolate_k_values: skipping row %s (%s)", r, exc)

    if not main_temps:
        QMessageBox.warning(
            app,
            "No Targets",
            "No temperature data found in the main sheet to interpolate onto.",
        )
        return

    # 2. Convert incoming data keys to Kelvin if needed (single conversion
    #    service; the previous inline "t + 273.15" only matched the literal
    #    "degC" - see docs/SCIENTIFIC_EQUATION_AUDIT.md, issue SE-011).
    normalized_temps = [
        convert_temperature_to_kelvin(t, unit) if unit != "K" else t for t in temps
    ]

    normalized_ks = k_values

    # Sort for interpolation
    sorted_indices = np.argsort(normalized_temps)
    x_sort = np.array(normalized_temps)[sorted_indices]
    y_sort = np.array(normalized_ks)[sorted_indices]

    y_err_sort = None
    if k_errs is not None:
        if len(k_errs) != len(temps):
            raise ValueError("k_errs must have the same length as temps and k_values.")
        y_err_sort = np.asarray(k_errs, dtype=float)[sorted_indices]
        if np.any(~np.isfinite(y_err_sort)) or np.any(y_err_sort < 0):
            raise ValueError("Thermal-conductivity uncertainties must be finite and non-negative.")

    # 3. Interpolate
    app.table.blockSignals(True)
    for r_idx, t_kelvin in main_temps:
        k_new = np.interp(t_kelvin, x_sort, y_sort)
        app.data.at[r_idx, "Thermal Cond."] = k_new

        if y_err_sort is not None and "±κ" in app.data.columns:
            app.data.at[r_idx, "±κ"] = interpolate_independent_uncertainty(
                x_sort, y_err_sort, t_kelvin
            )

    # 4. Refresh Table
    load_data_into_table(app, app.data, is_base_units=True)
    app.table.blockSignals(False)
    app.recalculate_all_properties()
