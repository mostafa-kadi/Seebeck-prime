"""
Hall Mobility & Carrier Concentration Plugin Dialog.

Provides interactive analysis of Hall effect measurements:
- Direct calculation of Hall mobility (μ_H) and carrier concentration (n_H)
- Determination of majority carrier type (n-type vs p-type)
- Raw Hall voltage (V_H, I, B, t) converter
- Temperature-dependent mobility scattering mechanism fitting (μ_H ~ T^p)
- Embedded publication-quality visualization
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QHeaderView,
    QComboBox,
    QLabel,
    QGroupBox,
    QFormLayout,
    QTableWidgetItem,
    QMessageBox,
    QTabWidget,
    QWidget,
    QLineEdit,
    QDoubleSpinBox,
    QSplitter,
    QFileDialog,
)
from PyQt6.QtCore import Qt
import qtawesome as qta

from seebeck_prime.presentation.table_widget import ClipboardAwareTableWidget
from seebeck_prime.presentation.plot_window import PlotWindow

from seebeck_prime.application import models as hall_domain
from seebeck_prime.application.data_mapping import (
    find_column_index,
    match_source_values_to_temperatures,
)
from seebeck_prime.application.unit_conversion import (
    carrier_density_m3_to_cm3,
    conductivity_to_scm,
    convert_temperature_to_kelvin,
    hall_coefficient_to_cm3,
    to_base_value,
)


def _precision_item(value):
    """Table item whose full-precision value survives display formatting.

    The display text uses .10g; the exact float is kept in UserRole so
    calculations never consume the rounded text. ``_cell_float`` only
    trusts UserRole while the text still matches the formatted value,
    so user edits are always honoured.
    """
    text = format(float(value), ".10g")
    item = QTableWidgetItem(text)
    item.setData(Qt.ItemDataRole.UserRole, float(value))
    return item


def _cell_float(item):
    if item is None:
        return None
    stored = item.data(Qt.ItemDataRole.UserRole)
    if stored is not None and item.text() == format(float(stored), ".10g"):
        return float(stored)
    try:
        return float(item.text().strip())
    except (ValueError, AttributeError):
        return None




class HallMobilityDialog(QDialog):
    """
    Dialog for Hall effect transport analysis: Hall mobility, carrier density,
    and carrier scattering exponent fitting.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Hall Mobility & Carrier Transport Plugin — Seebeck Prime")
        self.resize(950, 650)
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)

        # Tab widget for Direct Mode vs Raw Voltage Mode
        self.tabs = QTabWidget()

        # Tab 1: Table-based Hall Transport Analysis
        tab_analysis = QWidget()
        tab_analysis_layout = QVBoxLayout(tab_analysis)

        # Settings Group
        settings_group = QGroupBox("Input Settings & Physical Assumptions")
        settings_layout = QFormLayout(settings_group)

        units_layout = QHBoxLayout()

        self.temp_unit_combo = QComboBox()
        self.temp_unit_combo.addItems(["K", "°C"])

        self.ec_unit_combo = QComboBox()
        self.ec_unit_combo.addItems(["S/cm", "S/m", "mΩ·cm", "Ω·cm"])
        self.ec_unit_combo.setCurrentText("S/cm")

        self.rh_unit_combo = QComboBox()
        self.rh_unit_combo.addItems(["cm³/C", "m³/C"])
        self.rh_unit_combo.setCurrentText("cm³/C")

        self.hall_factor_spin = QDoubleSpinBox()
        self.hall_factor_spin.setRange(0.5, 3.0)
        self.hall_factor_spin.setSingleStep(0.01)
        self.hall_factor_spin.setValue(1.0)
        self.hall_factor_spin.setToolTip(
            "Hall scattering factor r_H (1.0 = degenerate/standard, 1.18 = acoustic phonon SPB)"
        )

        units_layout.addWidget(QLabel("Temp Unit:"))
        units_layout.addWidget(self.temp_unit_combo)
        units_layout.addSpacing(10)
        units_layout.addWidget(QLabel("Transport Unit (σ / ρ):"))
        units_layout.addWidget(self.ec_unit_combo)
        units_layout.addSpacing(10)
        units_layout.addWidget(QLabel("R_H Unit:"))
        units_layout.addWidget(self.rh_unit_combo)
        units_layout.addSpacing(10)
        units_layout.addWidget(QLabel("Hall Factor (r_H):"))
        units_layout.addWidget(self.hall_factor_spin)
        units_layout.addStretch()

        settings_layout.addRow(units_layout)
        tab_analysis_layout.addWidget(settings_group)

        # Instruction label
        tab_analysis_layout.addWidget(
            QLabel(
                "Paste or enter Temperature, Conductivity/Resistivity, and the MEASURED Hall "
                "Coefficient (R_H). The main thermoelectric table contains no Hall measurements, "
                "so R_H starts blank: enter/paste measured values, import a Hall file, or "
                "transfer a value from the Raw Voltage Converter tab. Until R_H is supplied, "
                "Hall mobility and carrier density are unavailable for those rows (nothing is "
                "inferred from Seebeck/conductivity)."
            )
        )

        # Table
        self.table = ClipboardAwareTableWidget(20, 6)
        self.table.setHorizontalHeaderLabels(
            [
                "Temperature",
                "Conductivity / Resistivity",
                "Hall Coeff. R_H",
                "Hall Mobility μ_H\n(cm²/V·s)",
                "Carrier Density n_H\n(cm⁻³)",
                "Carrier Type",
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        tab_analysis_layout.addWidget(self.table)

        # Summary / Info label
        self.status_label = QLabel(
            "Ready. Formulas: μ_H = |R_H|·σ | n_H = r_H / (e·|R_H|) | Carrier type from sign of R_H. "
            "R_H must be measured data — blank rows are reported, not filled by inference."
        )
        self.status_label.setStyleSheet("color: #555; font-size: 11px;")
        self.status_label.setWordWrap(True)
        tab_analysis_layout.addWidget(self.status_label)

        self.rh_provenance_label = QLabel("R_H source: none supplied yet.")
        self.rh_provenance_label.setStyleSheet("color: #555; font-size: 11px;")
        self.rh_provenance_label.setWordWrap(True)
        tab_analysis_layout.addWidget(self.rh_provenance_label)

        self.import_hall_btn = QPushButton(" Import Hall File (Temperature, R_H)…")
        self.import_hall_btn.setIcon(qta.icon("fa5s.file-import"))
        self.import_hall_btn.clicked.connect(self.import_hall_file)
        tab_analysis_layout.addWidget(self.import_hall_btn)

        self.tabs.addTab(tab_analysis, qta.icon("fa5s.table"), "Hall Data Table")

        # Tab 2: Raw Voltage Converter Tool
        tab_raw = QWidget()
        tab_raw_layout = QVBoxLayout(tab_raw)

        raw_group = QGroupBox("Single-Point Hall Coefficient from Raw Measurements")
        raw_form = QFormLayout(raw_group)

        self.raw_vh_input = QDoubleSpinBox()
        self.raw_vh_input.setRange(-1e6, 1e6)
        self.raw_vh_input.setDecimals(6)
        self.raw_vh_input.setValue(0.000120)
        self.raw_vh_unit = QComboBox()
        self.raw_vh_unit.addItems(["V", "mV", "μV"])
        self.raw_vh_unit.setCurrentText("mV")

        vh_layout = QHBoxLayout()
        vh_layout.addWidget(self.raw_vh_input)
        vh_layout.addWidget(self.raw_vh_unit)
        raw_form.addRow("Hall Voltage (V_H):", vh_layout)

        self.raw_thickness_input = QDoubleSpinBox()
        self.raw_thickness_input.setRange(1e-6, 100.0)
        self.raw_thickness_input.setDecimals(4)
        self.raw_thickness_input.setValue(1.0)
        self.raw_thickness_unit = QComboBox()
        self.raw_thickness_unit.addItems(["mm", "μm", "cm"])
        self.raw_thickness_unit.setCurrentText("mm")

        t_layout = QHBoxLayout()
        t_layout.addWidget(self.raw_thickness_input)
        t_layout.addWidget(self.raw_thickness_unit)
        raw_form.addRow("Sample Thickness (t):", t_layout)

        self.raw_current_input = QDoubleSpinBox()
        self.raw_current_input.setRange(1e-6, 100.0)
        self.raw_current_input.setDecimals(4)
        self.raw_current_input.setValue(10.0)
        self.raw_current_unit = QComboBox()
        self.raw_current_unit.addItems(["mA", "A", "μA"])
        self.raw_current_unit.setCurrentText("mA")

        i_layout = QHBoxLayout()
        i_layout.addWidget(self.raw_current_input)
        i_layout.addWidget(self.raw_current_unit)
        raw_form.addRow("Excitation Current (I):", i_layout)

        self.raw_field_input = QDoubleSpinBox()
        self.raw_field_input.setRange(0.001, 50.0)
        self.raw_field_input.setDecimals(3)
        self.raw_field_input.setValue(1.0)
        self.raw_field_unit = QComboBox()
        self.raw_field_unit.addItems(["Tesla (T)", "Gauss (G)"])

        b_layout = QHBoxLayout()
        b_layout.addWidget(self.raw_field_input)
        b_layout.addWidget(self.raw_field_unit)
        raw_form.addRow("Magnetic Field (B):", b_layout)

        self.raw_calc_btn = QPushButton(" Calculate R_H & Carrier Properties")
        self.raw_calc_btn.setIcon(qta.icon("fa5s.bolt"))
        self.raw_calc_btn.clicked.connect(self.calculate_single_raw)
        raw_form.addRow(self.raw_calc_btn)

        self.raw_result_label = QLabel("Result: Enter parameters and click Calculate.")
        self.raw_result_label.setStyleSheet("font-weight: bold; padding: 10px; background: #f0f4f8; border-radius: 4px;")
        raw_form.addRow(self.raw_result_label)

        # Optional temperature + explicit transfer into the Hall table.
        self.raw_temp_input = QDoubleSpinBox()
        self.raw_temp_input.setRange(-273.15, 10000.0)
        self.raw_temp_input.setDecimals(2)
        self.raw_temp_input.setValue(300.0)
        self.raw_temp_unit = QComboBox()
        self.raw_temp_unit.addItems(["K", "°C"])
        temp_layout = QHBoxLayout()
        temp_layout.addWidget(self.raw_temp_input)
        temp_layout.addWidget(self.raw_temp_unit)
        raw_form.addRow("Measurement Temperature (for table transfer):", temp_layout)

        self.raw_transfer_btn = QPushButton(" Add Calculated R_H to Hall Table")
        self.raw_transfer_btn.setIcon(qta.icon("fa5s.arrow-right"))
        self.raw_transfer_btn.setToolTip(
            "Insert the last calculated R_H into the Hall Data Table at the "
            "temperature above (matching row if present, else a new row). "
            "Nothing is transferred until you click this."
        )
        self.raw_transfer_btn.clicked.connect(self.transfer_raw_to_table)
        raw_form.addRow(self.raw_transfer_btn)
        self._last_raw_rh_cm3_c = None
        self._last_raw_provenance = ""

        tab_raw_layout.addWidget(raw_group)
        tab_raw_layout.addStretch()

        self.tabs.addTab(tab_raw, qta.icon("fa5s.microchip"), "Raw Voltage Converter")
        main_layout.addWidget(self.tabs)

        # Action Buttons
        btn_layout = QHBoxLayout()

        self.calc_btn = QPushButton(" Calculate All")
        self.calc_btn.setIcon(qta.icon("fa5s.calculator"))
        self.calc_btn.setStyleSheet("font-weight: bold;")
        self.calc_btn.clicked.connect(self.calculate_table)

        self.plot_btn = QPushButton(" Plot μ_H & n_H vs T")
        self.plot_btn.setIcon(qta.icon("fa5s.chart-line"))
        self.plot_btn.clicked.connect(self.plot_mobility_and_density)

        self.fit_btn = QPushButton(" Fit Scattering Exponent (μ ~ T^p)")
        self.fit_btn.setIcon(qta.icon("fa5s.brain"))
        self.fit_btn.setToolTip("Performs log(μ_H) vs log(T) linear regression to extract scattering exponent p")
        self.fit_btn.clicked.connect(self.fit_scattering_mechanism)

        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.accept)

        btn_layout.addWidget(self.calc_btn)
        btn_layout.addWidget(self.plot_btn)
        btn_layout.addWidget(self.fit_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.close_btn)

        main_layout.addLayout(btn_layout)

    def calculate_single_raw(self):
        """Calculate Hall coefficient and carrier density from single raw voltage inputs."""
        try:
            # SI standardization via the application unit converters
            # (display units: V_H, t, I, B as selected in the dialog).
            vh_v = to_base_value(
                self.raw_vh_input.value(), self.raw_vh_unit.currentText(), "voltage"
            )
            t_m = to_base_value(
                self.raw_thickness_input.value(),
                self.raw_thickness_unit.currentText(),
                "length",
            )
            i_a = to_base_value(
                self.raw_current_input.value(),
                self.raw_current_unit.currentText(),
                "current",
            )
            b_t = to_base_value(
                self.raw_field_input.value(),
                self.raw_field_unit.currentText(),
                "magnetic_flux_density",
            )

            rh_m3_c = hall_domain.calculate_hall_coefficient_from_raw(vh_v, t_m, i_a, b_t)
            rh_cm3_c = hall_coefficient_to_cm3(rh_m3_c, "m³/C")

            self._last_raw_rh_cm3_c = float(rh_cm3_c)
            self._last_raw_provenance = (
                f"raw converter V_H={vh_v:.6g} V, t={t_m:.6g} m, "
                f"I={i_a:.6g} A, B={b_t:.6g} T (R_H=V_H*t/(I*B))"
            )

            carrier_type = hall_domain.determine_carrier_type(rh_m3_c)
            hall_factor = self.hall_factor_spin.value()
            n_m3 = hall_domain.calculate_hall_carrier_density(rh_m3_c, hall_factor=hall_factor)
            n_cm3 = carrier_density_m3_to_cm3(n_m3)

            density_text = (f"{n_cm3:.4e} cm⁻³ ({n_m3:.4e} m⁻³)"
                            if np.isfinite(n_cm3) else "N/A (R_H = 0 or non-finite)")
            self.raw_result_label.setText(
                f"<b>R_H:</b> {rh_cm3_c:.5e} cm³/C ({rh_m3_c:.5e} m³/C)<br>"
                f"<b>Carrier Type:</b> <span style='color: {'#2980b9' if carrier_type=='n-type' else '#c0392b'}; font-weight: bold;'>{carrier_type.upper()}</span><br>"
                f"<b>Carrier Density ({'p_H' if carrier_type=='p-type' else 'n_H'}):</b> {density_text}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Calculation Error", str(e))

    def transfer_raw_to_table(self):
        """Explicitly insert the last raw-converter R_H into the Hall table.

        The value goes to the first row whose temperature matches the
        raw-tab temperature (and whose R_H is still blank); otherwise a
        new row is appended. Provenance is recorded in the dialog.
        """
        if self._last_raw_rh_cm3_c is None:
            QMessageBox.warning(
                self, "Nothing to Transfer",
                "Calculate R_H in the Raw Voltage Converter first.",
            )
            return
        temp_k = convert_temperature_to_kelvin(
            self.raw_temp_input.value(), self.raw_temp_unit.currentText()
        )
        # Convert the stored cm^3/C value into the table's R_H unit.
        rh_value = hall_coefficient_to_cm3(
            self._last_raw_rh_cm3_c, "cm³/C"
        ) if self.rh_unit_combo.currentText() == "cm³/C" else (
            self._last_raw_rh_cm3_c * 1e-6
        )
        target_row = None
        for i in range(self.table.rowCount()):
            t_val = _cell_float(self.table.item(i, 0))
            rh_item = self.table.item(i, 2)
            if t_val is None:
                continue
            row_temp_k = convert_temperature_to_kelvin(
                t_val, self.temp_unit_combo.currentText()
            )
            if abs(row_temp_k - temp_k) <= 1e-6 + 1e-6 * abs(temp_k) and (
                rh_item is None or not rh_item.text().strip()
            ):
                target_row = i
                break
        if target_row is None:
            target_row = self.table.rowCount()
            self.table.insertRow(target_row)
            display_temp = (
                temp_k
                if self.temp_unit_combo.currentText() == "K"
                else temp_k - 273.15
            )
            self.table.setItem(target_row, 0, _precision_item(display_temp))
        self.table.setItem(target_row, 2, _precision_item(rh_value))
        provenance = (
            f"R_H source: row {target_row + 1} from raw converter "
            f"({self._last_raw_provenance})."
        )
        self.rh_provenance_label.setText(provenance)
        self.status_label.setText(
            f"Transferred R_H into Hall table row {target_row + 1} at "
            f"T = {temp_k:.2f} K. Click Calculate All to evaluate."
        )

    def import_hall_file(self):
        """Import measured (Temperature, R_H) points and map them by temperature.

        Mapping is by explicit temperature match only: values are
        placed into rows with the same temperature, or appended as new
        rows (σ blank) when no row matches. Unmatched-temperature
        handling is reported; nothing is interpolated or inferred.
        A trailing unit in the R_H header (cm³/C or m³/C) is honoured;
        otherwise the dialog's R_H unit combo interprets the values.
        """
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Hall Coefficient File",
            "",
            "Data Files (*.csv *.xlsx *.txt *.tsv);;CSV (*.csv);;Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            if path.lower().endswith(".xlsx"):
                frame = pd.read_excel(path)
            elif path.lower().endswith((".txt", ".tsv")):
                frame = pd.read_csv(path, sep=None, engine="python", comment="#")
            else:
                frame = pd.read_csv(path)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user below
            QMessageBox.critical(self, "Import Failed", str(exc))
            return

        temp_col = find_column_index(
            frame.columns, ["temperature", "temp", "t"]
        )
        rh_col = find_column_index(
            frame.columns,
            ["hall coefficient", "hall_coeff", "r_h", "rh", "hall"],
        )
        if temp_col is None or rh_col is None:
            QMessageBox.warning(
                self, "Import Failed",
                "Could not find Temperature and Hall Coefficient (R_H) "
                f"columns in {path}. Columns found: {list(frame.columns)}",
            )
            return

        rh_header = str(frame.columns[rh_col]).lower()
        if "cm³/c" in rh_header or "cm^3/c" in rh_header or "cm3/c" in rh_header:
            rh_unit = "cm³/C"
        elif "m³/c" in rh_header or "m^3/c" in rh_header or "m3/c" in rh_header:
            rh_unit = "m³/C"
        else:
            rh_unit = self.rh_unit_combo.currentText()

        try:
            source_temps = pd.to_numeric(frame.iloc[:, temp_col], errors="coerce").to_numpy(dtype=float)
            source_rhs_raw = pd.to_numeric(frame.iloc[:, rh_col], errors="coerce").to_numpy(dtype=float)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Import Failed", str(exc))
            return

        # File temperatures: honour a (°C) header label when present,
        # otherwise interpret in the dialog temperature unit.
        temp_header = str(frame.columns[temp_col]).lower()
        file_temp_unit = "°C" if ("°" in temp_header or "celsius" in temp_header) else self.temp_unit_combo.currentText()
        source_temps_k = np.array(
            [convert_temperature_to_kelvin(t, file_temp_unit)
             if np.isfinite(t) else np.nan for t in source_temps]
        )
        source_rhs_cm3 = np.array(
            [hall_coefficient_to_cm3(v, rh_unit) if np.isfinite(v) else np.nan
             for v in source_rhs_raw]
        )

        # Current table temperatures (K) for matching.
        table_temps_k = []
        for i in range(self.table.rowCount()):
            t_val = _cell_float(self.table.item(i, 0))
            table_temps_k.append(
                convert_temperature_to_kelvin(t_val, self.temp_unit_combo.currentText())
                if t_val is not None else np.nan
            )
        finite_targets = [t for t in table_temps_k if np.isfinite(t)]
        finite_mask = np.isfinite(source_temps_k) & np.isfinite(source_rhs_cm3)
        assignments, unmatched = match_source_values_to_temperatures(
            finite_targets,
            source_temps_k[finite_mask],
            source_rhs_cm3[finite_mask],
        )
        # Map finite-target positions back to table rows.
        finite_rows = [i for i, t in enumerate(table_temps_k) if np.isfinite(t)]
        matched = 0
        appends = []
        finite_sources = source_temps_k[finite_mask]
        finite_values = source_rhs_cm3[finite_mask]
        for pos, value in assignments.items():
            row = finite_rows[pos]
            display_value = (
                value if self.rh_unit_combo.currentText() == "cm³/C" else value * 1e-6
            )
            self.table.setItem(row, 2, _precision_item(display_value))
            matched += 1
        for source_index in unmatched:
            appends.append((finite_sources[source_index], finite_values[source_index]))
        for temp_k, value_cm3 in appends:
            row = self.table.rowCount()
            self.table.insertRow(row)
            display_temp = temp_k if self.temp_unit_combo.currentText() == "K" else temp_k - 273.15
            self.table.setItem(row, 0, _precision_item(display_temp))
            display_value = (
                value_cm3 if self.rh_unit_combo.currentText() == "cm³/C" else value_cm3 * 1e-6
            )
            self.table.setItem(row, 2, _precision_item(display_value))

        skipped_nonfinite = int((~finite_mask).sum())
        self.rh_provenance_label.setText(
            f"R_H source: imported from {path} (unit interpreted as {rh_unit}); "
            f"{matched} value(s) mapped by temperature, {len(appends)} appended "
            f"as new rows, {skipped_nonfinite} non-finite source row(s) skipped."
        )
        self.status_label.setText(
            "Hall file imported. Review the R_H provenance line, then "
            "ensure σ is present for rows you calculate, and click Calculate All."
        )

    def _extract_table_data_detailed(self):
        """Like _extract_table_data, plus per-row exclusion reasons.

        Returns (temps_k, sigmas_s_cm, rhs_cm3_c, rows, skipped) where
        skipped is a list of (row_index, reason) for every non-empty
        row that could not be used. Completely empty rows are ignored.
        """
        temps_k, sigmas_s_cm, rhs_cm3_c, valid_row_indices = [], [], [], []
        skipped = []

        temp_unit = self.temp_unit_combo.currentText()
        ec_unit = self.ec_unit_combo.currentText()
        rh_unit = self.rh_unit_combo.currentText()

        for i in range(self.table.rowCount()):
            items = [self.table.item(i, c) for c in range(3)]
            texts = [it.text().strip() if it is not None else "" for it in items]
            if all(not text for text in texts):
                continue
            values = [_cell_float(it) for it in items]
            labels = ("Temperature", "Conductivity/Resistivity", "Hall Coefficient R_H")
            reasons = []
            for label, text, value in zip(labels, texts, values):
                if not text:
                    reasons.append(f"missing {label}")
                elif value is None:
                    reasons.append(f"non-numeric {label} ({text!r})")
            if reasons:
                skipped.append((i, "; ".join(reasons)))
                continue
            t_val, ec_val, rh_val = values
            try:
                t_k = convert_temperature_to_kelvin(t_val, temp_unit)
                sigma_scm = conductivity_to_scm(ec_val, ec_unit)
                rh_cm3 = hall_coefficient_to_cm3(rh_val, rh_unit)
            except ValueError as exc:
                skipped.append((i, str(exc)))
                continue
            temps_k.append(t_k)
            sigmas_s_cm.append(sigma_scm)
            rhs_cm3_c.append(rh_cm3)
            valid_row_indices.append(i)

        return (
            np.array(temps_k),
            np.array(sigmas_s_cm),
            np.array(rhs_cm3_c),
            valid_row_indices,
            skipped,
        )

    def _extract_table_data(self):
        """Extracts and standardizes numeric data from table.

        Rows that cannot be used are skipped here; use
        _extract_table_data_detailed for the per-row reasons.
        """
        temps_k, sigmas_s_cm, rhs_cm3_c, rows, _skipped = (
            self._extract_table_data_detailed()
        )
        return temps_k, sigmas_s_cm, rhs_cm3_c, rows

    def calculate_table(self):
        """Calculates Hall mobility, carrier density, and type for each row in table."""
        try:
            temps_k, sigmas_s_cm, rhs_cm3_c, rows, skipped = (
                self._extract_table_data_detailed()
            )

            if len(temps_k) == 0:
                detail = ""
                if skipped:
                    detail = "\n" + "\n".join(
                        f"Row {row + 1}: {reason}" for row, reason in skipped[:10]
                    )
                QMessageBox.warning(
                    self, "No Data",
                    "No row has complete Temperature, Transport and MEASURED "
                    "Hall Coefficient (R_H) values. μ_H and n_H require "
                    f"R_H.{detail}",
                )
                return

            hall_factor = self.hall_factor_spin.value()

            # Calculate in cm units directly
            mu_h_cm2_vs = hall_domain.calculate_hall_mobility_cm2_vs(rhs_cm3_c, sigmas_s_cm)

            # Carrier density from the SI Hall coefficient, reported in cm⁻³
            rhs_m3_c = to_base_value(rhs_cm3_c, "cm³/C", "hall_coefficient")
            n_h_m3 = hall_domain.calculate_hall_carrier_density(rhs_m3_c, hall_factor=hall_factor)
            n_h_cm3 = carrier_density_m3_to_cm3(n_h_m3)
            carrier_types = hall_domain.determine_carrier_type(rhs_cm3_c)

            # Update table items
            for idx, mu, n_val, ctype in zip(rows, mu_h_cm2_vs, n_h_cm3, carrier_types):
                mu_item = QTableWidgetItem(f"{mu:.2f}")
                mu_item.setFlags(mu_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                mu_item.setBackground(Qt.GlobalColor.lightGray)
                self.table.setItem(idx, 3, mu_item)

                n_display = f"{n_val:.3e}" if np.isfinite(n_val) else "N/A (R_H = 0)"
                n_item = QTableWidgetItem(n_display)
                n_item.setFlags(n_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                n_item.setBackground(Qt.GlobalColor.lightGray)
                self.table.setItem(idx, 4, n_item)

                type_item = QTableWidgetItem(ctype.upper())
                type_item.setFlags(type_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                type_item.setBackground(Qt.GlobalColor.lightGray)
                type_item.setForeground(Qt.GlobalColor.darkBlue if ctype == "n-type" else Qt.GlobalColor.darkRed)
                self.table.setItem(idx, 5, type_item)

            finite_n = n_h_cm3[np.isfinite(n_h_cm3)]
            avg_n_text = f"{np.mean(finite_n):.3e} cm⁻³" if finite_n.size else "N/A (no defined R_H values)"
            finite_mu = mu_h_cm2_vs[np.isfinite(mu_h_cm2_vs)]
            avg_mu_text = f"{np.mean(finite_mu):.2f} cm²/V·s" if finite_mu.size else "N/A"
            skipped_text = ""
            if skipped:
                skipped_text = "\nSkipped rows:\n" + "\n".join(
                    f"Row {row + 1}: {reason}" for row, reason in skipped[:10]
                )
                if len(skipped) > 10:
                    skipped_text += f"\n… and {len(skipped) - 10} more"
            self.status_label.setText(
                f"Calculated {len(rows)} points successfully. Average μ_H = {avg_mu_text} | "
                f"Average n_H = {avg_n_text} (n_H uses r_H = {hall_factor:g}; "
                f"{len(skipped)} row(s) skipped — see report)."
            )
            QMessageBox.information(
                self, "Success",
                f"Successfully calculated Hall transport properties for {len(rows)} data rows."
                f"{skipped_text}",
            )

        except Exception as e:
            QMessageBox.critical(self, "Calculation Error", str(e))

    def plot_mobility_and_density(self):
        """Opens publication-quality dual plot of Hall mobility and carrier density vs Temperature."""
        try:
            temps_k, sigmas_s_cm, rhs_cm3_c, _ = self._extract_table_data()
            if len(temps_k) < 2:
                QMessageBox.warning(self, "Insufficient Data", "Need at least 2 data points to generate plots.")
                return

            hall_factor = self.hall_factor_spin.value()
            mu_h = hall_domain.calculate_hall_mobility_cm2_vs(rhs_cm3_c, sigmas_s_cm)
            rhs_m3 = to_base_value(rhs_cm3_c, "cm³/C", "hall_coefficient")
            n_h = carrier_density_m3_to_cm3(
                hall_domain.calculate_hall_carrier_density(rhs_m3, hall_factor=hall_factor)
            )

            # Create Matplotlib Figure
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

            # Left: Hall Mobility vs T
            ax1.plot(temps_k, mu_h, "o-", color="#2980b9", linewidth=1.5, markersize=5, label="μ_H (measured)")
            ax1.set_xlabel("Temperature (K)", fontsize=11)
            ax1.set_ylabel("Hall Mobility μ_H (cm²/V·s)", fontsize=11)
            ax1.set_title("Hall Mobility vs. Temperature", fontsize=12, fontweight="bold")
            ax1.grid(True, linestyle="--", alpha=0.6)
            ax1.legend()

            # Right: Carrier Density vs T
            ax2.plot(temps_k, n_h, "s-", color="#e74c3c", linewidth=1.5, markersize=5, label="n_H (Hall)")
            ax2.set_xlabel("Temperature (K)", fontsize=11)
            ax2.set_ylabel("Carrier Density n_H (cm⁻³)", fontsize=11)
            ax2.set_title("Carrier Concentration vs. Temperature", fontsize=12, fontweight="bold")
            ax2.grid(True, linestyle="--", alpha=0.6)
            ax2.ticklabel_format(style="sci", axis="y", scilimits=(0, 0))
            ax2.legend()

            fig.tight_layout()

            # Show in PlotWindow, with source data attached for export.
            plot_data = [
                {
                    "title": "Hall Mobility vs. Temperature",
                    "xlabel": "Temperature (K)",
                    "ylabel": "Hall Mobility μ_H (cm²/V·s)",
                    "x": np.asarray(temps_k, dtype=float).tolist(),
                    "y": np.asarray(mu_h, dtype=float).tolist(),
                },
                {
                    "title": "Carrier Concentration vs. Temperature",
                    "xlabel": "Temperature (K)",
                    "ylabel": "Carrier Density n_H (cm⁻³)",
                    "x": np.asarray(temps_k, dtype=float).tolist(),
                    "y": np.asarray(n_h, dtype=float).tolist(),
                },
            ]
            pw = PlotWindow(
                fig, title="Hall Transport Properties vs. Temperature",
                parent=self, data=plot_data,
            )
            pw.show()

        except Exception as e:
            QMessageBox.critical(self, "Plot Error", str(e))

    def fit_scattering_mechanism(self):
        """Fits log(μ_H) vs log(T) to extract scattering exponent p."""
        try:
            temps_k, sigmas_s_cm, rhs_cm3_c, _ = self._extract_table_data()
            if len(temps_k) < 3:
                QMessageBox.warning(self, "Insufficient Data", "Need at least 3 points across temperature to fit scattering mechanism exponent.")
                return

            mu_h = hall_domain.calculate_hall_mobility_cm2_vs(rhs_cm3_c, sigmas_s_cm)
            p_exp, mu_0, r2 = hall_domain.fit_scattering_exponent(temps_k, mu_h)

            if np.isnan(p_exp):
                QMessageBox.warning(self, "Fit Failed", "Could not fit power law. Ensure temperatures and mobilities are strictly positive.")
                return

            # Determine dominant mechanism interpretation
            if -1.8 <= p_exp <= -1.2:
                regime = "Acoustic Phonon Scattering (Deformation Potential, p ≈ -1.5)"
            elif -1.2 < p_exp <= -0.4:
                regime = "Optical Phonon / Mixed Scattering (-1.2 < p ≤ -0.4)"
            elif 1.0 <= p_exp <= 2.0:
                regime = "Ionized Impurity Scattering (Brooks-Herring, p ≈ +1.5)"
            elif -0.4 < p_exp < 0.4:
                regime = "Neutral Impurity / Grain Boundary / Alloy Scattering (p ≈ 0)"
            else:
                regime = f"Mixed / Non-parabolic regime (p = {p_exp:.2f})"

            # Generate Log-Log Plot
            fig, ax = plt.subplots(figsize=(7, 5))
            ax.loglog(temps_k, mu_h, "o", color="#2c3e50", markersize=6, label="Measured μ_H")

            # Fit curve
            T_fit = np.linspace(np.min(temps_k), np.max(temps_k), 100)
            mu_fit = mu_0 * (T_fit ** p_exp)
            ax.loglog(T_fit, mu_fit, "--", color="#e67e22", linewidth=2.0, label=f"Fit: μ ∝ T^{p_exp:.2f} (R²={r2:.3f})")

            ax.set_xlabel("Temperature T (K) [Log Scale]", fontsize=11)
            ax.set_ylabel("Hall Mobility μ_H (cm²/V·s) [Log Scale]", fontsize=11)
            ax.set_title(f"Scattering Mechanism Fit: p = {p_exp:.2f}\n{regime}", fontsize=11, fontweight="bold")
            ax.grid(True, which="both", linestyle="--", alpha=0.5)
            ax.legend(loc="best")
            fig.tight_layout()

            plot_data = [
                {
                    "title": f"Scattering Mechanism Fit: p = {p_exp:.2f}",
                    "xlabel": "Temperature T (K)",
                    "ylabel": "Hall Mobility μ_H (cm²/V·s)",
                    "traces": [
                        {
                            "x": np.asarray(temps_k, dtype=float).tolist(),
                            "y": np.asarray(mu_h, dtype=float).tolist(),
                            "label": "Measured μ_H",
                        },
                        {
                            "x": np.asarray(T_fit, dtype=float).tolist(),
                            "y": np.asarray(mu_fit, dtype=float).tolist(),
                            "label": f"Fit: μ ∝ T^{p_exp:.2f} (R²={r2:.3f})",
                        },
                    ],
                }
            ]
            pw = PlotWindow(
                fig, title=f"Scattering Fit: p = {p_exp:.2f} ({regime})",
                parent=self, data=plot_data,
            )
            pw.show()

        except Exception as e:
            QMessageBox.critical(self, "Fit Error", str(e))

    def populate_data(self, temps, conductivities, hall_coeffs=None):
        """
        Populate table with data from main application window.
        Assumes default units: Temp=K, Conductivity=S/cm.

        ``hall_coeffs`` is optional measured Hall data supplied by an
        explicit caller; the main table contains no Hall measurements,
        so the main window does not pass it and the R_H column starts
        blank (with guidance in the dialog). Values are stored at
        full precision (UserRole) behind .10g display text.
        """
        self.table.blockSignals(True)
        self.table.clearContents()
        n_rows = max(20, len(temps))
        self.table.setRowCount(n_rows)

        for i, t in enumerate(temps):
            if t is not None and not np.isnan(t):
                self.table.setItem(i, 0, _precision_item(t))
            if conductivities is not None and i < len(conductivities):
                c = conductivities[i]
                if c is not None and not np.isnan(c):
                    self.table.setItem(i, 1, _precision_item(c))
            if hall_coeffs is not None and i < len(hall_coeffs):
                rh = hall_coeffs[i]
                if rh is not None and not np.isnan(rh):
                    self.table.setItem(i, 2, _precision_item(rh))

        self.table.blockSignals(False)
        if hall_coeffs is None:
            self.rh_provenance_label.setText(
                "R_H source: not supplied by the main table (it has no Hall "
                "measurements). Enter measured R_H, import a Hall file, or "
                "transfer a value from the Raw Voltage Converter."
            )
