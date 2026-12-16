"""Unit-aware import/export regressions (Priority 1/2 of the fix campaign).

Covers:
* header-unit detection in the application mapping layer (a labeled column
  is authoritative; an explicitly labeled but unsupported unit is an error,
  never a silent pass-through), while the legacy application converter
  keeps its documented pass-through contract;
* GUI import honoring header units over the toolbar selection, with the
  toolbar fallback preserved for unlabeled files;
* the canonical SI export contract (unit-labeled headers, no trailing
  blank buffer rows) and save/reopen round-trips for csv/xlsx/txt/tsv;
* name-based (not positional) table loading for reordered/partial frames;
* injectable, non-blocking validation-notification delivery alongside the
  unchanged interactive modal default (covered by
  test_negative_kappa_l_diagnostic);
* open-file feedback for genuinely missing required columns.

Pure mapping tests run everywhere; GUI tests skip where Qt is unavailable.
"""

from __future__ import annotations

import pytest
import pandas as pd

from seebeck_prime.application.data_mapping import (
    extract_header_unit,
    get_mapped_dataframe_with_units,
    get_robust_mapped_dataframe,
)
from seebeck_prime.application.unit_conversion import to_base_value

SEARCH_GROUPS = [
    ("Temperature", ["temperature", "temp", "t"]),
    ("Seebeck Coeff.", ["seebeck", "alpha", "coeff", "s"]),
    ("Electrical Conductivity", ["sigma", "conductivity", "electrical", "ec"]),
    ("Thermal Cond.", ["kappa", "thermal", "k", "kappa_total"]),
    ("Power Factor", ["power factor", "pf"]),
]


# =====================================================================
# Header-unit detection (application layer, no Qt)
# =====================================================================

def test_extract_header_unit_handles_nested_si_labels():
    assert extract_header_unit("Seebeck (uV/K)") == "uV/K"
    assert extract_header_unit("Power Factor (mW/(m·K²))") == "mW/(m·K²)"
    assert extract_header_unit("Thermal Cond. (W/(m·K))") == "W/(m·K)"
    assert extract_header_unit("Temperature") is None


def test_detects_units_from_labeled_headers():
    frame = pd.DataFrame(
        {
            "Temperature (°C)": [27.0],
            "Seebeck (uV/K)": [-150.0],
            "Conductivity (S/cm)": [1000.0],
            "Thermal Conductivity (W/mK)": [1.5],
            "Power Factor (mW/(m·K²))": [2.5],
        }
    )
    _mapped, detected, found = get_mapped_dataframe_with_units(frame, SEARCH_GROUPS)

    assert detected == {
        "Temperature": "°C",
        "Seebeck Coeff.": "uV/K",
        "Electrical Conductivity": "S/cm",
        "Thermal Cond.": "W/mK",
        "Power Factor": "mW/(m·K²)",
    }
    assert found == set(detected)


def test_unlabeled_columns_are_found_without_detected_units():
    frame = pd.DataFrame(
        {
            "Temperature": [300.0],
            "Seebeck": [-150e-6],
            "Sigma": [1e5],
            "Kappa": [1.5],
        }
    )
    _mapped, detected, found = get_mapped_dataframe_with_units(frame, SEARCH_GROUPS)

    assert detected == {}
    assert found == {
        "Temperature",
        "Seebeck Coeff.",
        "Electrical Conductivity",
        "Thermal Cond.",
    }


@pytest.mark.parametrize(
    "header",
    [
        "Thermal Conductivity (W/(cm·K))",  # differs from SI by 100x
        "Seebeck (furlong/K)",
        "Temperature (Rankine)",
    ],
)
def test_explicitly_labeled_unsupported_unit_is_an_error(header):
    with pytest.raises(ValueError, match="Unrecognized unit"):
        get_mapped_dataframe_with_units(pd.DataFrame({header: [1.0]}), SEARCH_GROUPS)


def test_with_units_mapping_matches_the_legacy_mapping_values():
    frame = pd.DataFrame(
        {
            "Temperature (K)": [300.0],
            "Seebeck (uV/K)": [-150.0],
            "Conductivity (S/cm)": [1000.0],
            "Thermal Conductivity (W/mK)": [1.5],
        }
    )
    mapped, _detected, _found = get_mapped_dataframe_with_units(frame, SEARCH_GROUPS)
    legacy = get_robust_mapped_dataframe(frame, SEARCH_GROUPS)
    pd.testing.assert_frame_equal(mapped, legacy)


def test_power_factor_column_is_not_captured_as_thermal_conductivity():
    frame = pd.DataFrame({"Power Factor (W/(m*K^2))": [0.0025]})
    mapped, detected, found = get_mapped_dataframe_with_units(frame, SEARCH_GROUPS)

    assert found == {"Power Factor"}
    assert detected == {"Power Factor": "W/(m·K²)"}
    assert mapped["Power Factor"].tolist() == [0.0025]


def test_strict_conversion_rejects_unknown_but_legacy_passthrough_remains():
    # The established application-layer contract (asserted by the unit
    # conversion matrix tests) keeps its backward-compatible pass-through;
    # strict mode is what the import path uses so nothing is ever silently
    # misinterpreted there.
    assert to_base_value(1.0, "furlong/s", "thermal_diffusivity") == 1.0
    with pytest.raises(ValueError):
        to_base_value(1.0, "furlong/s", "thermal_diffusivity", strict=True)
    # ...and supported cm^2/s now converts (not a pass-through) either way.
    assert to_base_value(0.01, "cm²/s", "thermal_diffusivity") == pytest.approx(1e-6)
    assert to_base_value(0.01, "cm²/s", "thermal_diffusivity", strict=True) == pytest.approx(1e-6)


# =====================================================================
# GUI level - runs where Qt is available
# =====================================================================

def _qt_available() -> bool:
    try:
        import PyQt6.QtWidgets  # noqa: F401
    except Exception:
        return False
    return True


def _make_window():
    from PyQt6.QtWidgets import QApplication

    from seebeck_prime.application.table_files import TableFileService
    from seebeck_prime.gui.main_window import ThermoelectricApp
    from seebeck_prime.infrastructure.io import PandasTabularDataStore

    app = QApplication.instance() or QApplication([])
    # Wire the composition root exactly as main.py does: without a
    # table_file_service, save/open paths fail into modal dialogs.
    store = PandasTabularDataStore()
    window = ThermoelectricApp(
        table_file_service=TableFileService(store),
        measurement_data_store=store,
    )
    if window.notification_handler is None:
        # Default to non-modal delivery in tests: several fixtures use
        # physically extreme values whose validation notices would
        # otherwise open a blocking dialog. Tests that assert delivery
        # (recording handler / env-var) override or inspect this below.
        window.set_notification_handler(lambda *a: None)
    return app, window


def _base_frame():
    """Three physical rows in the application's base-unit column contract."""
    from seebeck_prime.application.table_schema import COLUMN_HEADERS

    frame = pd.DataFrame({column: [float("nan")] * 3 for column in COLUMN_HEADERS})
    frame.loc[0, "Temperature"] = 300.0
    frame.loc[1, "Temperature"] = 400.0
    frame.loc[2, "Temperature"] = 500.0
    frame.loc[:, "Electrical Conductivity"] = [1e5, 8e4, 6e4]
    frame.loc[:, "Seebeck Coeff."] = [-150e-6, -180e-6, -200e-6]
    frame.loc[:, "Thermal Cond."] = [1.5, 1.4, 1.3]
    return frame


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_gui_import_honors_header_units_over_toolbar():
    app, window = _make_window()
    try:
        # Deliberately wrong toolbar assumptions: mV/K and S/m.
        window.seebeck_combo.setCurrentText("mV/K")
        window.ec_combo.setCurrentText("S/m")
        app.processEvents()

        source = pd.DataFrame(
            {
                "Temperature (K)": [300.0, 400.0],
                "Conductivity (S/cm)": [1000.0, 800.0],
                "Seebeck (uV/K)": [-150.0, -180.0],
                "Thermal Conductivity (W/mK)": [1.5, 1.4],
            }
        )
        window.load_data_into_table(window._get_mapped_dataframe(source))
        window.recalculate_all_properties()

        assert window.data["Seebeck Coeff."].iloc[:2].tolist() == pytest.approx(
            [-150e-6, -180e-6]
        )
        assert window.data["Electrical Conductivity"].iloc[:2].tolist() == pytest.approx(
            [1e5, 8e4]
        )
        assert window.data["ZT"].iloc[0] == pytest.approx(0.45)
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_gui_load_handles_reordered_subset_frame_by_name():
    app, window = _make_window()
    try:
        partial = pd.DataFrame(
            {
                "Thermal Cond.": [1.5],
                "Seebeck Coeff.": [-150e-6],
                "Temperature": [300.0],
                "Electrical Conductivity": [1e5],
            }
        )
        window.load_data_into_table(partial, is_base_units=True)
        window.recalculate_all_properties()
        assert window.data["ZT"].iloc[0] == pytest.approx(0.45)
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
@pytest.mark.parametrize("suffix", [".csv", ".xlsx", ".txt", ".tsv"])
def test_gui_save_reopen_round_trip_preserves_canonical_values(tmp_path, suffix):
    app, window = _make_window()
    try:
        window.load_data_into_table(_base_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        expected = window.data.iloc[:3].copy()

        path = tmp_path / f"roundtrip{suffix}"
        assert window._write_to_file(str(path)) is True

        raw = window.table_file_service.load(str(path))
        # Self-describing SI headers, exact row count (no buffer blanks).
        assert "Seebeck Coeff. (V/K)" in raw.columns
        assert "Electrical Conductivity (S/m)" in raw.columns
        assert len(raw) == 3

        # Reopen under deliberately wrong toolbar units.
        window.reset_and_create_new_sheet()
        window.seebeck_combo.setCurrentText("mV/K")
        window.ec_combo.setCurrentText("S/cm")
        app.processEvents()
        loaded = window.table_file_service.load(str(path))
        mapped, detected, _found = window._get_mapped_dataframe_with_units(loaded)
        window.load_data_into_table(mapped, detected_units=detected)
        window.recalculate_all_properties()

        got = window.data.iloc[:3]
        for column in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                       "Power Factor", "Thermal Cond.", "Electronic TC",
                       "Lattice TC", "ZT"]:
            assert got[column].tolist() == pytest.approx(
                expected[column].tolist(), rel=1e-9
            ), column
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_injected_notification_handler_replaces_modal_and_keeps_values(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    def _forbidden(*args, **kwargs):  # pragma: no cover - failure path
        raise AssertionError("modal QMessageBox.warning must not be shown")

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(_forbidden))

    app, window = _make_window()
    try:
        delivered = []
        window.set_notification_handler(
            lambda severity, title, text: delivered.append((severity, title, text))
        )
        # Negative kappa_L: sigma so large that kappa_e > kappa_total.
        frame = _base_frame()
        frame = frame.iloc[:1].copy()
        frame.loc[0, "Electrical Conductivity"] = 1e6
        frame.loc[0, "Thermal Cond."] = 1.0
        window.data = frame
        window.recalculate_all_properties()

        assert delivered, "handler was not called for the negative kappa_L notice"
        assert delivered[0][0] == "warning"
        assert "kappa_L" in delivered[0][2]
        # Calculation completed and the diagnostic value is preserved.
        assert float(window.data["Lattice TC"].iloc[0]) < 0.0
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_nonmodal_env_var_selects_logging_notification_handler(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setenv("SEEBECK_PRIME_NONMODAL_NOTIFICATIONS", "1")
    monkeypatch.setattr(
        QMessageBox, "warning",
        staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("modal shown"))),
    )
    app, window = _make_window()
    try:
        assert window.notification_handler is not None
        frame = _base_frame().iloc[:1].copy()
        frame.loc[0, "Electrical Conductivity"] = 1e6
        frame.loc[0, "Thermal Cond."] = 1.0
        window.data = frame
        window.recalculate_all_properties()  # must complete without a dialog
        assert float(window.data["Lattice TC"].iloc[0]) < 0.0
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_gui_export_preserves_full_precision(tmp_path):
    """Saved values must not be rounded to the .5g cell display precision."""
    app, window = _make_window()
    try:
        frame = _base_frame()
        frame.loc[0, "Seebeck Coeff."] = -123.456789e-6
        frame.loc[0, "Electrical Conductivity"] = 98765.4321
        window.load_data_into_table(frame, is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()

        path = tmp_path / "precise.csv"
        assert window._write_to_file(str(path)) is True
        raw = pd.read_csv(path)
        assert raw.loc[0, "Seebeck Coeff. (V/K)"] == pytest.approx(
            -123.456789e-6, rel=1e-12
        )
        assert raw.loc[0, "Electrical Conductivity (S/m)"] == pytest.approx(
            98765.4321, rel=1e-12
        )
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_stale_import_stash_is_never_applied_to_a_different_frame():
    """A mapping stash must only be consumed by the frame it came from."""
    app, window = _make_window()
    try:
        window.seebeck_combo.setCurrentText("mV/K")
        window.ec_combo.setCurrentText("S/cm")
        app.processEvents()
        labeled = pd.DataFrame(
            {
                "Temperature (K)": [300.0],
                "Seebeck (uV/K)": [-150.0],
                "Conductivity (S/cm)": [1000.0],
                "Thermal Conductivity (W/mK)": [1.5],
            }
        )
        _mapped_but_not_loaded = window._get_mapped_dataframe(labeled)

        # A different, unlabeled frame loaded afterwards must use the
        # toolbar units (mV/K here), NOT the stale uV/K stash.
        other = pd.DataFrame(
            {
                "Temperature": [300.0],
                "Electrical Conductivity": [1000.0],
                "Seebeck Coeff.": [-0.15],
                "Power Factor": [float("nan")],
                "Thermal Cond.": [1.5],
                "Electronic TC": [float("nan")],
                "Lattice TC": [float("nan")],
                "ZT": [float("nan")],
            }
        )
        window.load_data_into_table(other)
        assert window.data["Seebeck Coeff."].iloc[0] == pytest.approx(-0.15e-3)
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_multi_sample_import_converts_labeled_units_to_si(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    from seebeck_prime.presentation.dialogs.multi_sample_dialog import (
        MultiSampleDialog,
    )

    app, window = _make_window()
    try:
        warnings = []
        monkeypatch.setattr(
            QMessageBox, "warning",
            staticmethod(lambda *a, **k: warnings.append(a) or QMessageBox.StandardButton.Ok),
        )
        dialog = MultiSampleDialog(parent=window, table_file_service=window.table_file_service)
        frame = pd.DataFrame(
            {
                "Temperature (°C)": [27.0],
                "Seebeck (uV/K)": [-150.0],
                "Conductivity (S/cm)": [1000.0],
                "Thermal Conductivity (W/(m·K))": [1.5],
            }
        )
        dialog._add_to_dict_and_list("labeled", frame)
        stored = dialog.samples["labeled"]

        assert stored["Temperature"].tolist() == pytest.approx([300.15])
        assert stored["Seebeck"].tolist() == pytest.approx([-150e-6])
        assert stored["Sigma"].tolist() == pytest.approx([1e5])
        assert stored["Kappa_total"].tolist() == pytest.approx([1.5])
        # Fully labeled: no assumed-SI warning.
        assert warnings == []
        dialog.close()
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_multi_sample_mixed_header_units(monkeypatch):
    """Labeled samples convert to SI; unlabeled assume SI with a warning;
    unsupported-unit and incomplete samples are skipped with a warning."""
    from PyQt6.QtWidgets import QMessageBox

    from seebeck_prime.application.use_cases import process_multi_sample_batch
    from seebeck_prime.presentation.dialogs.multi_sample_dialog import (
        MultiSampleDialog,
    )

    app, window = _make_window()
    try:
        warnings = []
        monkeypatch.setattr(
            QMessageBox, "warning",
            staticmethod(lambda *a, **k: warnings.append(str(a[2]) if len(a) > 2 else "") or QMessageBox.StandardButton.Ok),
        )
        dialog = MultiSampleDialog(
            parent=window, table_file_service=window.table_file_service
        )
        labeled = pd.DataFrame(
            {
                "Temperature (°C)": [26.85],
                "Seebeck (uV/K)": [-150.0],
                "Conductivity (S/cm)": [1000.0],
                "Thermal Conductivity (W/(m·K))": [1.5],
            }
        )
        unlabeled_si = pd.DataFrame(
            {
                "Temperature": [300.0],
                "Seebeck": [-150e-6],
                "Sigma": [1e5],
                "Kappa_total": [1.5],
            }
        )
        unsupported = pd.DataFrame(
            {
                "Temperature (K)": [300.0],
                "Seebeck (uV/K)": [-150.0],
                "Sigma (S/cm)": [1000.0],
                "Thermal Conductivity (W/(cm·K))": [0.015],
            }
        )
        incomplete = pd.DataFrame(
            {
                "Temperature (K)": [300.0],
                "Seebeck (uV/K)": [-150.0],
                "Conductivity (S/cm)": [1000.0],
            }
        )
        for name, frame in [
            ("labeled", labeled),
            ("unlabeled", unlabeled_si),
            ("unsupported", unsupported),
            ("incomplete", incomplete),
        ]:
            dialog._add_to_dict_and_list(name, frame)

        assert set(dialog.samples) == {"labeled", "unlabeled"}
        processed = process_multi_sample_batch(dialog.samples)
        for name in ("labeled", "unlabeled"):
            assert processed[name]["ZT"].tolist() == pytest.approx([0.45])
        # One assumed-SI warning (unlabeled), one unsupported-unit, one
        # incomplete-data warning - nothing silent.
        assert len(warnings) == 3
        assert any("assuming SI" in w for w in warnings)
        assert any("W/(cm·K)" in w for w in warnings)
        dialog.close()
    finally:
        window.close()
        app.processEvents()


def _precision_frame():
    """High-precision 4-row frame in the base-unit column contract."""
    import numpy as np
    import pandas as pd
    from seebeck_prime.application.table_schema import COLUMN_HEADERS

    frame = pd.DataFrame({c: [float("nan")] * 4 for c in COLUMN_HEADERS})
    frame.loc[:, "Temperature"] = [300.1234567890123, 400.9876543210987, 500.5, 273.15]
    frame.loc[:, "Electrical Conductivity"] = [
        98765.43219876543, 123456.789012345, 9.87654321e7, 55555.5555555555,
    ]
    frame.loc[:, "Seebeck Coeff."] = [
        -123.4567890123e-6, -0.987654321e-6, -200.123456789e-6, 0.0,
    ]
    frame.loc[:, "Thermal Cond."] = [1.23456789012345, 0.98765432109876, 2.5, 0.00123456789]
    return frame


def _select_cells(table, r1, c1, r2, c2):
    """Select a rectangular cell range the way a user selection would."""
    from PyQt6.QtCore import QItemSelection, QItemSelectionModel

    top_left = table.model().index(r1, c1)
    bottom_right = table.model().index(r2, c2)
    selection = QItemSelection(top_left, bottom_right)
    table.selectionModel().select(
        selection, QItemSelectionModel.SelectionFlag.ClearAndSelect
    )
    table.setCurrentIndex(top_left)


def _assert_bitwise_equal(left, right, label):
    import numpy as np

    a = left.to_numpy(dtype=float)
    b = right.to_numpy(dtype=float)
    same = (a == b) | (np.isnan(a) & np.isnan(b))
    assert bool(same.all()), f"{label}: cells differ:\n{np.argwhere(~same)}\n{a}\nvs\n{b}"


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_paste_preserves_untouched_cells_bitwise():
    """Required Test 1: one-cell paste leaves every other cell exact."""
    from PyQt6.QtCore import Qt

    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()

        app.clipboard().setText("501.555555555")
        _select_cells(window.table, 2, 0, 2, 0)
        window.table.paste_selection()
        app.processEvents()

        after = window.data
        assert after["Temperature"].iloc[2] == 501.555555555
        changed_rows = [r for r in range(4) if r != 2]
        for r in changed_rows:
            for col in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                        "Power Factor", "Thermal Cond.", "Electronic TC",
                        "Lattice TC", "ZT"]:
                assert after[col].iloc[r] == before[col].iloc[r], (r, col)
        role = window.table.item(0, 0).data(Qt.ItemDataRole.UserRole)
        assert role == before["Temperature"].iloc[0]
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_multi_cell_paste_parses_full_precision_values():
    """Required Test 2: multi-row/column paste (sci notation, negatives, zero)."""
    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()

        # Columns pasted at (0,0): T(K) EC(S/cm) S(uV/K) PF(mW, overwritten
        # by recalc) kappa(W/mK). Row 2 kappa = 0 is intentional.
        app.clipboard().setText(
            "310.123456789\t1.111222333444e3\t-155.666777888\t0\t1.25\n"
            "410.5\t2222.333444555\t-1.5e2\t0\t0"
        )
        _select_cells(window.table, 0, 0, 1, 4)
        window.table.paste_selection()
        app.processEvents()

        after = window.data
        assert after["Temperature"].iloc[0] == pytest.approx(310.123456789, rel=1e-12)
        assert after["Electrical Conductivity"].iloc[0] == pytest.approx(
            1111.222333444 * 100.0, rel=1e-12
        )
        assert after["Seebeck Coeff."].iloc[0] == pytest.approx(-155.666777888e-6, rel=1e-12)
        assert after["Electrical Conductivity"].iloc[1] == pytest.approx(
            2222.333444555 * 100.0, rel=1e-12
        )
        assert after["Seebeck Coeff."].iloc[1] == pytest.approx(-150e-6, rel=1e-12)
        assert after["Thermal Cond."].iloc[1] == 0.0
        for r in (2, 3):
            for col in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                        "Thermal Cond."]:
                assert after[col].iloc[r] == before[col].iloc[r], (r, col)
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_single_cell_edit_preserves_untouched_and_dependent_only():
    """Required Test 3: one edit stores full precision; only its row recalcs."""
    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()

        window.table.item(1, 0).setText("401.9876543210987")
        app.processEvents()

        after = window.data
        assert after["Temperature"].iloc[1] == 401.9876543210987
        for r in (0, 2, 3):
            for col in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                        "Power Factor", "Thermal Cond.", "Electronic TC",
                        "Lattice TC", "ZT"]:
                assert after[col].iloc[r] == before[col].iloc[r], (r, col)
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
@pytest.mark.parametrize(
    "bad_text", ["not-a-number", "", "   ", "12a34", "1.2.3", "--5"]
)
def test_invalid_numeric_edit_restores_previous_value(bad_text):
    """Required Test 4: invalid edits never crash and never alter data."""
    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()
        delivered = []
        window.set_notification_handler(lambda *a: delivered.append(a))

        window.table.item(0, 1).setText(bad_text)
        app.processEvents()

        _assert_bitwise_equal(window.data, before, f"invalid edit {bad_text!r}")
        from PyQt6.QtCore import Qt

        role = window.table.item(0, 1).data(Qt.ItemDataRole.UserRole)
        assert role == before["Electrical Conductivity"].iloc[0]
        assert window.table.item(0, 1).text() == "987.65"
        assert delivered, "expected a non-blocking warning via the notification handler"
        assert delivered[0][0] == "warning"
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_text_inputs_are_not_numerically_guarded():
    """Required Test 5: genuine text inputs are unaffected by numeric guards.

    The main table has no text columns (verified: every header is a numeric
    quantity), so the text pathway exercised here is the Kappa dialog's
    chemical-formula field, plus a numeric edit in a calculated column.
    """
    from PyQt6.QtWidgets import QLineEdit, QPushButton

    app, window = _make_window()
    try:
        dialog = window.kappa_tool_dialog
        formula = next(
            w for w in dialog.findChildren(QLineEdit) if "Al2O3" in w.placeholderText()
        )
        formula.setText("Bi2Te3")
        button = next(
            b for b in dialog.findChildren(QPushButton)
            if "Molecular Weight" in b.text()
        )
        button.click()
        app.processEvents()
        assert formula.text() == "Bi2Te3"
        assert dialog.molecular_weight == pytest.approx(800.76)

        # Numeric guard still applies on the main table itself.
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()
        window.table.item(0, 3).setText("9.99")  # Power Factor column, mW/mK^2 display
        app.processEvents()
        assert window.data["Power Factor"].iloc[0] == pytest.approx(9.99e-3, rel=1e-12)
        assert window.data["Temperature"].iloc[0] == before["Temperature"].iloc[0]
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_unit_conversion_round_trip_preserves_data_bitwise():
    """Required Test 6: cycling display units never alters app.data."""
    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()

        for combo, values in [
            (window.ec_combo, ["S/m", "Ohm-cm", "S/cm"]),
            (window.seebeck_combo, ["V/K", "mV/K", "μV/K"]),
            (window.temp_combo, ["°C", "K"]),
            (window.pf_combo, ["W/mK²", "μW/mK²", "mW/mK²"]),
        ]:
            for value in values:
                combo.setCurrentText(value)
                app.processEvents()

        _assert_bitwise_equal(window.data, before, "unit cycle")
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
@pytest.mark.parametrize("suffix", [".csv", ".txt", ".xlsx"])
def test_export_reload_after_paste_and_edit_preserves_values(tmp_path, suffix):
    """Required Test 7: export/reload after paste+edit keeps full precision."""
    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()

        app.clipboard().setText("501.555555555")
        _select_cells(window.table, 2, 0, 2, 0)
        window.table.paste_selection()
        app.processEvents()
        window.table.item(0, 2).setText("-123.999888777")  # Seebeck edit, uV/K
        app.processEvents()

        expected = window.data.copy()
        path = tmp_path / f"precision{suffix}"
        assert window._write_to_file(str(path)) is True

        window.reset_and_create_new_sheet()
        app.processEvents()
        loaded = window.table_file_service.load(str(path))
        mapped, detected, _found = window._get_mapped_dataframe_with_units(loaded)
        window.load_data_into_table(mapped, detected_units=detected)
        window.recalculate_all_properties()
        app.processEvents()

        for col in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                    "Thermal Cond."]:
            assert window.data[col].iloc[:4].tolist() == pytest.approx(
                expected[col].iloc[:4].tolist(), rel=1e-9
            ), col
        # The .5g display rounding (rel ~4e-6) would fail this bound.
        assert window.data["Electrical Conductivity"].iloc[0] == pytest.approx(
            98765.43219876543, rel=1e-9
        )
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_recalculation_after_paste_uses_full_precision_inputs():
    """Required Test 8: derived values after paste match domain math exactly."""
    from seebeck_prime.domain.calculations import (
        calculate_kappa_e,
        calculate_kappa_l,
        calculate_pf,
        calculate_zt,
    )

    app, window = _make_window()
    try:
        window.load_data_into_table(_precision_frame(), is_base_units=True)
        window.recalculate_all_properties()
        app.processEvents()
        before = window.data.copy()

        app.clipboard().setText("-160.111222333")
        _select_cells(window.table, 0, 2, 0, 2)  # Seebeck column, uV/K display
        window.table.paste_selection()
        app.processEvents()

        after = window.data
        pf = calculate_pf(after["Seebeck Coeff."], after["Electrical Conductivity"])
        ke = calculate_kappa_e(after["Electrical Conductivity"], after["Temperature"])
        kl = calculate_kappa_l(after["Thermal Cond."], ke)
        zt = calculate_zt(pf, after["Temperature"], after["Thermal Cond."])
        for name, expected in [("Power Factor", pf), ("Electronic TC", ke),
                               ("Lattice TC", kl), ("ZT", zt)]:
            assert after[name].iloc[:4].tolist() == pytest.approx(
                expected.iloc[:4].tolist() if hasattr(expected, "iloc") else list(expected[:4]),
                rel=1e-12,
            ), name
        # Untouched row 3 inputs bitwise unchanged.
        for col in ["Temperature", "Electrical Conductivity", "Seebeck Coeff.",
                    "Thermal Cond."]:
            assert after[col].iloc[3] == before[col].iloc[3], col
    finally:
        window.close()
        app.processEvents()


@pytest.mark.skipif(not _qt_available(), reason="PyQt6 QtWidgets is not available")
def test_open_file_warns_and_aborts_on_missing_required_column(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    from seebeck_prime.gui import file_commands

    app, window = _make_window()
    try:
        path = tmp_path / "missing.csv"
        path.write_text("Temperature (K),Sigma (S/m)\n300.0,100000.0\n", encoding="utf-8")

        warnings = []
        monkeypatch.setattr(
            file_commands.QFileDialog, "getOpenFileName",
            staticmethod(lambda *a, **k: (str(path), "")),
        )
        monkeypatch.setattr(
            file_commands.QMessageBox, "warning",
            staticmethod(lambda parent, title, text, *a, **k: warnings.append((title, text)) or QMessageBox.StandardButton.Ok),
        )

        before = window.data.copy()
        window.open_file()

        assert warnings, "expected a missing-columns warning"
        assert "Seebeck Coeff." in warnings[0][1]
        # Import aborted: the previous table content is untouched.
        pd.testing.assert_frame_equal(window.data, before)
    finally:
        window.close()
        app.processEvents()
