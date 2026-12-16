"""FINAL-2 targeted tests for the .xls file-format filter removal.

Covers:
- the updated file-dialog filters (``.xls`` removed, ``.xlsx`` kept),
- clear ``.xls`` rejection in the two dialogs that previously advertised it
  (ErrorBarDialog and KappaToolDialog).
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_error_bar_dialog_filter_excludes_xls():
    text = _src("src/presentation/dialogs/error_bar_dialog.py")
    assert '"Excel Files (*.xlsx)"' in text
    assert '"Excel Files (*.xlsx *.xls)"' not in text


def test_kappa_dialog_filter_excludes_xls():
    text = _src("src/presentation/dialogs/kappa_dialog.py")
    assert '"Excel Files (*.xlsx)"' in text
    assert '"Excel Files (*.xlsx *.xls)"' not in text


def test_xls_rejection_in_error_bar_browse(monkeypatch, tmp_path):
    from seebeck_prime.presentation.dialogs import error_bar_dialog as mod

    monkeypatch.setattr(
        mod.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(tmp_path / "raw.xls"), "")),
    )
    msgs = []
    monkeypatch.setattr(
        mod.QMessageBox,
        "critical",
        staticmethod(lambda *a, **k: msgs.append(a)),
    )

    class _Stub:
        pass

    mod.ErrorBarDialog.browse_seebeck(_Stub())
    assert msgs, "expected an unsupported-format critical message"
    assert any(".xls" in str(m) for m in msgs[0])


def test_xls_rejection_in_kappa_browse(monkeypatch, tmp_path):
    from PyQt6.QtWidgets import QFileDialog

    from seebeck_prime.presentation.dialogs import kappa_dialog as mod

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(tmp_path / "lf.xls"), "")),
    )
    msgs = []
    monkeypatch.setattr(
        mod.QMessageBox,
        "critical",
        staticmethod(lambda *a, **k: msgs.append(a)),
    )

    class _Stub:
        pass

    mod.KappaToolDialog.browse_lf(_Stub())
    assert msgs, "expected an unsupported-format critical message"
    assert any(".xls" in str(m) for m in msgs[0])


def test_xlsx_not_rejected_in_error_bar_browse(monkeypatch, tmp_path):
    from seebeck_prime.presentation.dialogs import error_bar_dialog as mod

    xlsx = tmp_path / "raw.xlsx"

    class _PathEdit:
        def __init__(self):
            self.value = None

        def setText(self, v):
            self.value = v

    class _Stub:
        def __init__(self):
            self.seebeck_path_edit = _PathEdit()
            self.parent = lambda: object()

    monkeypatch.setattr(
        mod.QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *a, **k: (str(xlsx), "")),
    )
    msgs = []
    monkeypatch.setattr(
        mod.QMessageBox,
        "critical",
        staticmethod(lambda *a, **k: msgs.append(a)),
    )

    stub = _Stub()
    mod.ErrorBarDialog.browse_seebeck(stub)
    # The .xlsx path must not be rejected as unsupported.
    assert stub.seebeck_path_edit.value == str(xlsx)
    assert not any(m[1] == "Unsupported File Format" for m in msgs)
