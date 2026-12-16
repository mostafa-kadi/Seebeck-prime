"""REPAIR-1 WP3 — Hall/SPB data-pathway repair tests.

Covers: temperature-matched import of measured Hall coefficients and
carrier densities (nothing inferred from Seebeck), explicit raw-Hall
transfer with provenance, per-row exclusion diagnostics (no silent
skipping), and full-precision dialog cell storage.
"""
from __future__ import annotations

import pytest

from seebeck_prime.application.data_mapping import (  # noqa: E402
    match_source_values_to_temperatures,
)


# =====================================================================
# Temperature matching helper (Qt-free)
# =====================================================================

def test_match_by_temperature_exact_and_tolerance():
    assignments, unmatched = match_source_values_to_temperatures(
        [300.0, 400.0, 500.0],
        [300.0, 500.0000001, 700.0],
        [1.0e-2, 2.0e-2, 3.0e-2],
    )
    assert assignments == {0: 1.0e-2, 2: 2.0e-2}
    assert unmatched == [2]


def test_match_by_temperature_first_target_wins_and_no_interpolation():
    assignments, unmatched = match_source_values_to_temperatures(
        [300.0, 300.0],
        [300.0, 300.0],
        [1.0, 2.0],
    )
    assert assignments == {0: 1.0, 1: 2.0}
    assert unmatched == []
    # A source temperature between targets is NOT interpolated.
    assignments, unmatched = match_source_values_to_temperatures(
        [300.0, 400.0], [350.0], [9.0]
    )
    assert assignments == {}
    assert unmatched == [0]


# =====================================================================
# Dialog tests (offscreen Qt, skipped when QtWidgets cannot load)
# =====================================================================

_QT_APP = None  # module-level reference: QApplication must outlive widgets


def _qapp():
    global _QT_APP
    from PyQt6.QtWidgets import QApplication

    if _QT_APP is None:
        _QT_APP = QApplication.instance() or QApplication([])
    return _QT_APP


def _qt_or_skip():
    try:
        import PyQt6.QtWidgets  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("PyQt6 QtWidgets cannot load in this environment")


def test_hall_dialog_blank_rh_is_reported_not_inferred():
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.dialogs.hall_mobility_dialog import (
        HallMobilityDialog,
    )

    dialog = HallMobilityDialog()
    try:
        dialog.populate_data([300.0, 400.0], [100.0, 90.0])  # no hall_coeffs
        assert "not supplied" in dialog.rh_provenance_label.text()
        _temps, _sigmas, _rhs, rows, skipped = dialog._extract_table_data_detailed()
        assert rows == []
        assert len(skipped) == 2
        assert all("missing Hall Coefficient" in reason for _row, reason in skipped)
    finally:
        dialog.close()


def test_hall_dialog_raw_transfer_records_provenance():
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.dialogs.hall_mobility_dialog import (
        HallMobilityDialog,
    )

    dialog = HallMobilityDialog()
    try:
        dialog.populate_data([300.0], [100.0])
        dialog.calculate_single_raw()
        assert dialog._last_raw_rh_cm3_c is not None
        dialog.transfer_raw_to_table()

        assert "raw converter" in dialog.rh_provenance_label.text()
        _temps, _sigmas, rhs, rows, skipped = dialog._extract_table_data_detailed()
        assert rows == [0]
        assert skipped == []
        assert rhs[0] == pytest.approx(dialog._last_raw_rh_cm3_c, rel=1e-12)
    finally:
        dialog.close()


def test_hall_dialog_full_precision_population():
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.dialogs.hall_mobility_dialog import (
        HallMobilityDialog,
    )

    dialog = HallMobilityDialog()
    try:
        dialog.populate_data([300.123456789], [123.456789], [0.0123456789])
        temps, sigmas, rhs, rows, _skipped = dialog._extract_table_data_detailed()
        assert rows == [0]
        assert temps[0] == pytest.approx(300.123456789, rel=1e-12)
        assert sigmas[0] == pytest.approx(123.456789, rel=1e-12)
        assert rhs[0] == pytest.approx(0.0123456789, rel=1e-12)
    finally:
        dialog.close()


def test_hall_dialog_import_maps_rh_by_temperature(monkeypatch, tmp_path):
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.dialogs import hall_mobility_dialog as hall_module
    from seebeck_prime.presentation.dialogs.hall_mobility_dialog import (
        HallMobilityDialog,
    )

    source = tmp_path / "hall.csv"
    source.write_text(
        "Temperature (K),Hall Coefficient R_H (cm³/C)\n300,0.010\n500,0.020\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        hall_module.QFileDialog, "getOpenFileName",
        staticmethod(lambda *a, **k: (str(source), "")),
    )

    dialog = HallMobilityDialog()
    try:
        dialog.populate_data([300.0, 400.0], [100.0, 90.0])
        dialog.import_hall_file()
        assert "imported from" in dialog.rh_provenance_label.text()
        _t, _s, rhs, rows, skipped = dialog._extract_table_data_detailed()
        # 300 K mapped onto row 0; 500 K appended as a new row (no sigma).
        assert rows == [0]
        assert rhs[0] == pytest.approx(0.010, rel=1e-12)
        assert len(skipped) == 2  # appended row (missing sigma) + 400 K row (missing R_H)
    finally:
        dialog.close()


def test_spb_dialog_import_maps_density_by_temperature(monkeypatch, tmp_path):
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.dialogs import spb_dialog as spb_module
    from seebeck_prime.presentation.dialogs.spb_dialog import SPBModelingDialog

    source = tmp_path / "density.csv"
    source.write_text(
        "Temperature (K),Carrier Concentration n (cm⁻³)\n300,1.5e19\n700,2.5e19\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        spb_module.QFileDialog, "getOpenFileName",
        staticmethod(lambda *a, **k: (str(source), "")),
    )

    dialog = SPBModelingDialog()
    try:
        dialog.populate_data([300.0, 400.0], [200.0, 180.0])
        dialog.import_density_file()
        assert "imported carrier densities" in dialog.n_provenance_label.text()
        _t, _s, ns, rows, _skipped = dialog._extract_table_data_detailed()
        assert rows == [0]
        assert ns[0] == pytest.approx(1.5e19, rel=1e-12)
        # Unmatched 700 K point appended as a new row with n present.
        assert dialog.table.item(20, 2) is not None
    finally:
        dialog.close()


def test_spb_dialog_missing_density_reported_and_precision_kept(monkeypatch):
    _qt_or_skip()
    _qapp()
    from PyQt6.QtWidgets import QMessageBox

    from seebeck_prime.presentation.dialogs import spb_dialog as spb_module
    from seebeck_prime.presentation.dialogs.spb_dialog import SPBModelingDialog

    messages = []
    monkeypatch.setattr(
        spb_module.QMessageBox, "information",
        staticmethod(lambda *a, **k: messages.append(a)),
    )
    monkeypatch.setattr(
        spb_module.QMessageBox, "warning",
        staticmethod(lambda *a, **k: messages.append(a)),
    )
    monkeypatch.setattr(
        spb_module.QMessageBox, "critical",
        staticmethod(lambda *a, **k: messages.append(a)),
    )

    dialog = SPBModelingDialog()
    try:
        # No carrier densities supplied (main table has none).
        dialog.populate_data([300.123456789, 400.0], [200.0, 180.0])
        assert "not supplied" in dialog.n_provenance_label.text()

        _t, _s, _n, rows, skipped = dialog._extract_table_data_detailed()
        assert rows == []
        assert len(skipped) == 2
        assert all("missing Carrier Concentration" in r for _i, r in skipped)

        # Supply n for row 0 only (user entry via precision item);
        # row 1 must be reported, not silently skipped or filled.
        from seebeck_prime.presentation.dialogs.spb_dialog import _precision_item

        dialog.table.setItem(0, 2, _precision_item(1.5e19))
        texts, seebecks, ns, rows, skipped = dialog._extract_table_data_detailed()
        assert rows == [0]
        assert texts[0] == pytest.approx(300.123456789, rel=1e-12)
        assert ns[0] == pytest.approx(1.5e19, rel=1e-12)
        assert len(skipped) == 1 and "missing Carrier Concentration" in skipped[0][1]

        dialog.calculate_table()
        assert dialog.table.item(0, 4) is not None  # m_d* written
        assert "1 row(s) skipped" in dialog.table_status.text()
        assert any("Skipped rows" in str(m[-1]) for m in messages)
    finally:
        dialog.close()
