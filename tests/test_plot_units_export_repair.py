"""REPAIR-1 WP4 — plot units, plot-data export, control states, version.

Main-table plot values must be in the same units as their axis labels
(toolbar display units); plot-data XLSX export must work for single
plots and pre-made figures with attached data; sidebar controls must
be disabled (not silently inert) for pre-made figures; displayed
version strings must come from the canonical package version.
"""
from __future__ import annotations

import pytest

from seebeck_prime.application.table_schema import COL_EC, COL_PF, COL_SEEBECK
from seebeck_prime.presentation.table_plot_data import get_table_data

_QT_APP = None


def _frame():
    import pandas as pd

    return pd.DataFrame(
        {
            "Temperature": [300.0, 400.0],
            "Electrical Conductivity": [100.0, 200.0],  # S/m
            "±σ": [10.0, 20.0],
            "Seebeck Coeff.": [200e-6, -100e-6],  # V/K
            "±S": [5e-6, 2e-6],
            "Power Factor": [4e-3, 2e-3],  # W/(m K^2)
            "±PF": [4e-4, 1e-4],
        }
    )


def test_plot_data_defaults_to_si_values():
    frame = _frame()
    x, y, _xe, y_err = get_table_data(frame, COL_EC, error_mode=True)
    assert x == [300.0, 400.0]
    assert y == [100.0, 200.0]
    assert y_err == [10.0, 20.0]


def test_plot_data_converts_to_toolbar_display_units():
    frame = _frame()
    units = {"temp": "°C", "ec": "S/cm", "seebeck": "µV/K", "pf": "mW/mK²"}

    x, y, _xe, y_err = get_table_data(
        frame, COL_EC, error_mode=True, display_units=units
    )
    assert x == pytest.approx([26.85, 126.85])  # °C, matching labels
    assert y == pytest.approx([1.0, 2.0])  # S/cm
    assert y_err == pytest.approx([0.1, 0.2])

    _x, y, _xe, y_err = get_table_data(
        frame, COL_SEEBECK, error_mode=True, display_units=units
    )
    assert y == pytest.approx([200.0, -100.0])  # µV/K
    assert y_err == pytest.approx([5.0, 2.0])

    _x, y, _xe, _ye = get_table_data(
        frame, COL_PF, error_mode=False, display_units=units
    )
    assert y == pytest.approx([4.0, 2.0])  # mW/(m K^2)


def test_plot_data_resistivity_display_and_derivative_errors():
    frame = _frame()
    units = {"temp": "K", "ec": "Ohm-cm", "seebeck": "V/K", "pf": "W/mK²"}
    _x, y, _xe, y_err = get_table_data(
        frame, COL_EC, error_mode=True, display_units=units
    )
    # rho [Ohm-cm] = 100 / sigma [S/m]; u(rho) = 100*u(sigma)/sigma^2
    assert y == pytest.approx([1.0, 0.5])
    assert y_err == pytest.approx([100.0 * 10.0 / 100.0**2, 100.0 * 20.0 / 200.0**2])


def _qt_or_skip():
    try:
        import PyQt6.QtWidgets  # noqa: F401
    except (ImportError, OSError):
        pytest.skip("PyQt6 QtWidgets cannot load in this environment")


def _qapp():
    global _QT_APP
    from PyQt6.QtWidgets import QApplication

    if _QT_APP is None:
        _QT_APP = QApplication.instance() or QApplication([])
    return _QT_APP


def test_plotwindow_exportable_tables_from_traces_only():
    """Root cause: subplots with traces but no top-level x/y (the old
    single-plot shape) must still export their plotted data."""
    _qt_or_skip()
    _qapp()
    from seebeck_prime.presentation.plot_window import PlotWindow

    win = PlotWindow()
    try:
        win.subplots = [
            {
                "traces": [
                    {"x": [300.0, 400.0], "y": [1.5, 2.5], "label": "Seebeck (μV/K)"}
                ],
                "title": "Seebeck vs Temperature",
                "xlabel": "Temperature (K)",
                "ylabel": "Seebeck (μV/K)",
            }
        ]
        tables = win._exportable_tables()
        assert len(tables) == 1
        sheet, frame = tables[0]
        assert sheet == "Seebeck vs Temperature"
        assert list(frame.columns) == ["Temperature (K)", "Seebeck (μV/K)"]
        assert frame["Seebeck (μV/K)"].tolist() == [1.5, 2.5]  # full precision
    finally:
        win.close()


def test_plotwindow_premade_figure_controls_disabled_without_data(monkeypatch):
    _qt_or_skip()
    _qapp()
    import matplotlib.pyplot as plt

    from seebeck_prime.presentation.plot_window import PlotWindow

    fig, ax = plt.subplots()
    ax.plot([1, 2], [3, 4])
    win = PlotWindow(fig, title="premade")
    try:
        # Inert-looking controls must be disabled with an explanation.
        assert not win.side_theme.isEnabled()
        assert not win.side_marker.isEnabled()
        assert not win.side_xmin.isEnabled()
        assert not win.excel_btn.isEnabled()
        assert "No source data" in win.excel_btn.toolTip()

        # Programmatic export attempt explains instead of writing empty file.
        called = []
        monkeypatch.setattr(
            win, "_exportable_tables", lambda: []
        )
        from PyQt6.QtWidgets import QFileDialog

        monkeypatch.setattr(
            QFileDialog, "getSaveFileName",
            staticmethod(lambda *a, **k: called.append(a) or ("", "")),
        )
        win.export_data_to_excel()
        assert called == []  # no file dialog, no empty workbook
    finally:
        win.close()
        plt.close(fig)


def test_plotwindow_premade_figure_with_attached_data_exports(monkeypatch, tmp_path):
    _qt_or_skip()
    _qapp()
    import matplotlib.pyplot as plt
    import pandas as pd

    from seebeck_prime.infrastructure.io import PandasTabularDataStore
    from seebeck_prime.presentation.plot_window import PlotWindow

    fig, ax = plt.subplots()
    ax.plot([300.0, 400.0], [0.012, 0.009])
    data = [
        {
            "title": "Hall Mobility vs. Temperature",
            "xlabel": "Temperature (K)",
            "ylabel": "Hall Mobility μ_H (cm²/V·s)",
            "x": [300.0, 400.0],
            "y": [0.012345678901234567, 0.009],
        }
    ]
    win = PlotWindow(fig, title="premade with data", data=data)
    try:
        assert win.excel_btn.isEnabled()
        assert not win.side_theme.isEnabled()  # restyling still unsupported
        out = tmp_path / "plot_data.xlsx"
        win.table_file_service = type(
            "Svc", (), {"save_workbook": staticmethod(lambda tables, path: PandasTabularDataStore().write_workbook(tables, path))}
        )()
        win.table_file_service.save_workbook(
            win._exportable_tables(), str(out)
        )
        frame = pd.read_excel(out, sheet_name=0)
        assert list(frame.columns) == ["Temperature (K)", "Hall Mobility μ_H (cm²/V·s)"]
        # Full precision preserved (no display rounding).
        assert frame.iloc[0, 1] == pytest.approx(0.012345678901234567, rel=1e-12)
    finally:
        win.close()
        plt.close(fig)


def test_canonical_version_strings():
    from types import SimpleNamespace

    import seebeck_prime
    from seebeck_prime import APP_TITLE, __version__
    from seebeck_prime.gui import file_commands

    assert APP_TITLE == f"Seebeck Prime {__version__}"
    assert APP_TITLE == "Seebeck Prime 1.0.0"

    titles = []
    fake_app = SimpleNamespace(
        reset_and_create_new_sheet=lambda: None,
        current_file_path=None,
        setWindowTitle=lambda t: titles.append(t),
    )
    file_commands.new_file(fake_app)
    assert titles == [f"{APP_TITLE} - New Project"]
    assert "ThermoElectric Analysis Pro" not in titles[0]


def test_gui_sources_have_no_stale_version_strings():
    from pathlib import Path

    gui_dir = Path(__file__).resolve().parents[1] / "src" / "gui"
    for path in gui_dir.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "ThermoElectric Analysis Pro" not in text
        assert "Version 2.0" not in text
        assert "v2.4" not in text
