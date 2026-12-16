import matplotlib.pyplot as plt
import numpy as np
import logging
from seebeck_prime.presentation.plot_style import (
    STYLE_PROFILES,
    publication_style_context,
)
from PyQt6.QtWidgets import (
    QMainWindow,
    QVBoxLayout,
    QWidget,
    QToolBar,
    QApplication,
    QDockWidget,
    QFormLayout,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QPushButton,
    QLabel,
    QFrame,
    QInputDialog,
    QLineEdit,
    QFileDialog,
    QHBoxLayout,
    QColorDialog,
    QMenu,
    QDialog,
    QDialogButtonBox,
    QMessageBox,
)
from PyQt6.QtGui import QAction, QGuiApplication, QImage, QIcon, QColor, QCursor
from PyQt6.QtCore import Qt, QPoint
import qtawesome as qta
import pandas as pd
import io
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from seebeck_prime.presentation.plot_renderer import render_plot_figure

logger = logging.getLogger(__name__)


class PlotWindow(QMainWindow):
    """
    A professional Matplotlib GUI Wrapper with a feature-rich sidebar for
    real-time scientific plot customization, crosshair tracking, and data export.
    Supports OriginLab-like interactivity: click to edit traces, axes, and titles.
    """

    def __init__(self, figure=None, title=None, parent=None, data=None):
        # Preserve historical ``PlotWindow(parent)`` calls while also accepting
        # the figure/title arguments used by the scientific model dialogs.
        # ``data`` optionally attaches recoverable source data (list of
        # subplot dicts with x/y/traces) to a pre-made figure so that
        # data export works and unsupported sidebar controls can be
        # disabled honestly (REPAIR-1 WP4.3/WP4.4).
        if figure is not None and not hasattr(figure, "savefig"):
            if parent is None:
                parent = figure
            figure = None
        super().__init__(parent)
        self._premade_subplots = list(data) if data else []
        self.table_file_service = self._find_table_file_service(parent)
        self.setWindowTitle(title or "Scientific Plotting Wrapper")
        self.resize(1100, 850)
        self.setWindowIcon(qta.icon("fa5s.chart-area", color="#2980b9"))

        # Data & State
        self.subplots = []
        self.layout_rows = 1
        self.layout_cols = 1
        self.current_style = STYLE_PROFILES["Science"]
        self.plot_type = "Line + Scatter"
        self.line_style = "Solid"
        self.line_width = 2
        self.marker_style = "Circle"
        self.marker_size = 6
        self.line_color = "#1f77b4"
        self.marker_color = "#1f77b4"
        self.show_grid = False
        self.show_legend = False
        self.crosshair_enabled = True
        self.xlim = None
        self.ylim = None

        self.crosshair_lines = []

        self.init_ui(figure)
        self._update_control_states()

    @staticmethod
    def _find_table_file_service(parent):
        current = parent
        while current is not None:
            service = getattr(current, "table_file_service", None)
            if service is not None:
                return service
            current = current.parent() if hasattr(current, "parent") else None
        return None

    def init_ui(self, figure=None):
        # set_figure() may rebuild the canvas; detach old Qt widgets and mpl
        # callbacks first so repeated figure replacement cannot accumulate them.
        old_figure = getattr(self, "figure", None)
        if old_figure is not None and figure is not old_figure:
            try:
                old_figure.clear()
                plt.close(old_figure)
            except Exception:
                logger.exception("Could not dispose previous Matplotlib figure")
        old_canvas = getattr(self, "canvas", None)
        old_toolbar = getattr(self, "toolbar", None)
        if old_canvas is not None:
            try:
                old_canvas.mpl_disconnect(getattr(self, "_motion_cid", -1))
                old_canvas.mpl_disconnect(getattr(self, "_click_cid", -1))
                old_canvas.setParent(None)
                old_canvas.deleteLater()
            except Exception:
                logger.exception("Could not dispose previous Matplotlib canvas")
        if old_toolbar is not None:
            old_toolbar.setParent(None)
            old_toolbar.deleteLater()
        if self.centralWidget():
            self.centralWidget().deleteLater()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        self.figure = figure if figure is not None else plt.figure(tight_layout=True)
        self.canvas = FigureCanvas(self.figure)
        self.toolbar = NavigationToolbar(self.canvas, self)

        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas)

        self.create_sidebar()
        self.statusBar().showMessage("Publication Quality Plotting Active")

        self._motion_cid = self.canvas.mpl_connect("motion_notify_event", self.on_mouse_move)
        self._click_cid = self.canvas.mpl_connect("button_press_event", self.on_click)

    def create_sidebar(self):
        for d in self.findChildren(QDockWidget):
            d.deleteLater()

        self.dock = QDockWidget("Scientific Controls", self)
        container = QWidget()
        container_layout = QVBoxLayout(container)
        form = QFormLayout()

        # --- Theme & Global ---
        self.side_theme = QComboBox()
        self.side_theme.addItems(
            [
                "Science",
                "Science (Notebook)",
                "IEEE",
                "Nature",
                "High-Vis",
                "Vibrant",
                "Muted",
            ]
        )
        self.side_theme.setCurrentText("Science")
        self.side_theme.currentTextChanged.connect(self.sync_and_draw)
        form.addRow("Theme:", self.side_theme)

        self.side_type = QComboBox()
        self.side_type.addItems(["Line + Scatter", "Line Plot", "Scatter Plot"])
        self.side_type.setCurrentText(self.plot_type)
        self.side_type.currentTextChanged.connect(self.sync_and_draw)
        form.addRow("Mode:", self.side_type)

        container_layout.addLayout(form)
        container_layout.addWidget(self.create_sep())

        # --- Individual Properties ---
        prop_form = QFormLayout()

        self.side_marker = QComboBox()
        self.side_marker.addItems(
            ["Circle", "Square", "Triangle", "Diamond", "Star", "None"]
        )
        self.side_marker.setCurrentText(self.marker_style)
        self.side_marker.currentTextChanged.connect(self.sync_and_draw)
        prop_form.addRow("Marker:", self.side_marker)

        self.side_lstyle = QComboBox()
        self.side_lstyle.addItems(["Solid", "Dashed", "Dotted", "Dash-Dot"])
        self.side_lstyle.setCurrentText(self.line_style)
        self.side_lstyle.currentTextChanged.connect(self.sync_and_draw)
        prop_form.addRow("Line St.:", self.side_lstyle)

        # Colors
        color_layout = QHBoxLayout()
        self.line_color_btn = QPushButton()
        self.line_color_btn.setFixedSize(25, 25)
        self.line_color_btn.setStyleSheet(
            f"background-color: {self.line_color}; border: 1px solid gray;"
        )
        self.line_color_btn.clicked.connect(lambda: self.pick_color("line"))

        self.mark_color_btn = QPushButton()
        self.mark_color_btn.setFixedSize(25, 25)
        self.mark_color_btn.setStyleSheet(
            f"background-color: {self.marker_color}; border: 1px solid gray;"
        )
        self.mark_color_btn.clicked.connect(lambda: self.pick_color("marker"))

        color_layout.addWidget(QLabel("Line:"))
        color_layout.addWidget(self.line_color_btn)
        color_layout.addWidget(QLabel(" Mark:"))
        color_layout.addWidget(self.mark_color_btn)
        color_layout.addStretch()
        prop_form.addRow("Colors:", color_layout)

        container_layout.addLayout(prop_form)
        container_layout.addWidget(self.create_sep())

        # --- Toggles ---
        self.side_grid = QCheckBox("Show Grid")
        self.side_grid.setChecked(self.show_grid)
        self.side_legend = QCheckBox("Show Legend")
        self.side_legend.setChecked(self.show_legend)
        self.side_crosshair = QCheckBox("Interactive Crosshairs")
        self.side_crosshair.setChecked(self.crosshair_enabled)

        for cb in [self.side_grid, self.side_legend, self.side_crosshair]:
            cb.toggled.connect(self.sync_and_draw)
            container_layout.addWidget(cb)

        container_layout.addWidget(self.create_sep())

        # --- Limits ---
        limit_form = QFormLayout()
        self.side_xmin = QLineEdit()
        self.side_xmax = QLineEdit()
        self.side_ymin = QLineEdit()
        self.side_ymax = QLineEdit()
        for le in [self.side_xmin, self.side_xmax, self.side_ymin, self.side_ymax]:
            le.setPlaceholderText("Auto")
            le.editingFinished.connect(self.sync_and_draw)
        limit_form.addRow("X Range:", self.wrap_limits(self.side_xmin, self.side_xmax))
        limit_form.addRow("Y Range:", self.wrap_limits(self.side_ymin, self.side_ymax))
        container_layout.addLayout(limit_form)

        container_layout.addStretch()

        # --- Footer Actions ---
        copy_btn = QPushButton(" Copy Image")
        copy_btn.setIcon(qta.icon("fa5s.copy"))
        copy_btn.clicked.connect(self.copy_to_clipboard)
        container_layout.addWidget(copy_btn)

        figure_btn = QPushButton(" Export Figure (PDF / SVG / EPS / TIFF / PNG)")
        figure_btn.setIcon(qta.icon("fa5s.file-image"))
        figure_btn.clicked.connect(self.export_figure)
        container_layout.addWidget(figure_btn)

        self.excel_btn = QPushButton(" Export Data (XLSX)")
        self.excel_btn.setIcon(qta.icon("fa5s.file-excel"))
        self.excel_btn.clicked.connect(self.export_data_to_excel)
        container_layout.addWidget(self.excel_btn)

        container_layout.addWidget(
            QLabel(
                "<i>Click trace/labels to edit properties.<br>Right-click for options.</i>"
            )
        )

        self.dock.setWidget(container)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)

    def create_sep(self):
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    def wrap_limits(self, min_le, max_le):
        w = QWidget()
        l = QHBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.addWidget(min_le)
        l.addWidget(max_le)
        return w

    def pick_color(self, target):
        initial = self.line_color if target == "line" else self.marker_color
        color = QColorDialog.getColor(QColor(initial), self, "Pick Color")
        if color.isValid():
            hex_c = color.name()
            if target == "line":
                self.line_color = hex_c
                self.line_color_btn.setStyleSheet(
                    f"background-color: {hex_c}; border: 1px solid gray;"
                )
            else:
                self.marker_color = hex_c
                self.mark_color_btn.setStyleSheet(
                    f"background-color: {hex_c}; border: 1px solid gray;"
                )
            self.draw_plot()

    def sync_and_draw(self):
        self.current_style = STYLE_PROFILES.get(
            self.side_theme.currentText(), STYLE_PROFILES["Science"]
        )
        self.plot_type = self.side_type.currentText()
        self.marker_style = self.side_marker.currentText()
        self.line_style = self.side_lstyle.currentText()
        self.show_grid = self.side_grid.isChecked()
        self.show_legend = self.side_legend.isChecked()
        self.crosshair_enabled = self.side_crosshair.isChecked()
        try:
            self.xlim = (
                (float(self.side_xmin.text()), float(self.side_xmax.text()))
                if self.side_xmin.text() and self.side_xmax.text()
                else None
            )
            self.ylim = (
                (float(self.side_ymin.text()), float(self.side_ymax.text()))
                if self.side_ymin.text() and self.side_ymax.text()
                else None
            )
        except ValueError as exc:
            self.statusBar().showMessage(f"Invalid axis limit: {exc}", 8000)
        self.draw_plot()

    def on_mouse_move(self, event):
        if not event.inaxes or not self.crosshair_enabled:
            for l in self.crosshair_lines:
                l.set_visible(False)
            self.canvas.draw_idle()
            return
        self.statusBar().showMessage(
            f"Coordinates - X: {event.xdata:.4f}, Y: {event.ydata:.4f} "
            f"(axis units as labelled)"
        )
        for l in self.crosshair_lines:
            if l.get_label() == "v":
                l.set_xdata([event.xdata, event.xdata])
            else:
                l.set_ydata([event.ydata, event.ydata])
            l.set_visible(True)
        self.canvas.draw_idle()

    def on_click(self, event):
        """Interact with plot elements (OriginLab style)."""
        if event.inaxes:
            # Right Click -> Context Menu
            if event.button == 3:
                self.show_context_menu(event)
                return

            if event.dblclick:
                ax = event.inaxes

                # Check Text Hits
                if hasattr(ax, "title_obj") and ax.title_obj.contains(event)[0]:
                    self.edit_text(ax.title_obj, ax, "title")
                    return
                if hasattr(ax, "xlabel_obj") and ax.xlabel_obj.contains(event)[0]:
                    self.edit_text(ax.xlabel_obj, ax, "xlabel")
                    return
                if hasattr(ax, "ylabel_obj") and ax.ylabel_obj.contains(event)[0]:
                    self.edit_text(ax.ylabel_obj, ax, "ylabel")
                    return

                # Check Line Hits
                for line in ax.get_lines():
                    if line.contains(event)[0] and hasattr(line, "trace_data"):
                        self.edit_trace_props(line.trace_data)
                        return

                # Fallback: prompt label edit for the subplot
                for i, axis in enumerate(self.figure.axes):
                    if axis == ax and i < len(self.subplots):
                        self.prompt_label_edit(i)
                        break

    def show_context_menu(self, event):
        menu = QMenu(self)
        toggle_grid = menu.addAction("Toggle Grid")
        toggle_grid.setCheckable(True)
        toggle_grid.setChecked(self.show_grid)
        toggle_grid.triggered.connect(
            lambda: self.side_grid.click()
        )  # Click sidebox to trigger sync

        toggle_leg = menu.addAction("Toggle Legend")
        toggle_leg.setCheckable(True)
        toggle_leg.setChecked(self.show_legend)
        toggle_leg.triggered.connect(lambda: self.side_legend.click())

        menu.addSeparator()
        menu.addAction("Auto-Scale Axis").triggered.connect(self.autoscale)
        menu.exec(QCursor.pos())

    def autoscale(self):
        for le in [self.side_xmin, self.side_xmax, self.side_ymin, self.side_ymax]:
            le.clear()
        self.xlim, self.ylim = None, None
        self.draw_plot()

    def edit_text(self, text_obj, ax, key):
        # Find data
        data = next(
            (
                d
                for i, d in enumerate(self.subplots)
                if i < len(self.figure.axes) and self.figure.axes[i] == ax
            ),
            None,
        )
        if data:
            txt, ok = QInputDialog.getText(
                self,
                "Edit Text",
                f"New {key}:",
                QLineEdit.EchoMode.Normal,
                text_obj.get_text(),
            )
            if ok:
                data[key] = txt
                self.draw_plot()

    def edit_trace_props(self, trace_data):
        d = TraceStyleDialog(trace_data, self)
        if d.exec():
            trace_data.update(d.get_properties())
            self.draw_plot()

    def prompt_label_edit(self, index):
        data = self.subplots[index]
        t, ok1 = QInputDialog.getText(
            self,
            "Edit Labels",
            "Title:",
            QLineEdit.EchoMode.Normal,
            data.get("title", ""),
        )
        if ok1:
            xl, ok2 = QInputDialog.getText(
                self,
                "Edit Labels",
                "X-Axis:",
                QLineEdit.EchoMode.Normal,
                data.get("xlabel", ""),
            )
            if ok2:
                yl, ok3 = QInputDialog.getText(
                    self,
                    "Edit Labels",
                    "Y-Axis:",
                    QLineEdit.EchoMode.Normal,
                    data.get("ylabel", ""),
                )
                if ok3:
                    data["title"], data["xlabel"], data["ylabel"] = t, xl, yl
                    self.draw_plot()

    def plot(self, x, y, title=None, xlabel=None, ylabel=None):
        self.subplots = [
            {"x": x, "y": y, "title": title, "xlabel": xlabel, "ylabel": ylabel}
        ]
        self._premade_subplots = []
        self.draw_plot()
        self._update_control_states()

    def plot_multi(self, subplots, rows=1, cols=1):
        self.subplots = subplots
        self._premade_subplots = []
        self.layout_rows = rows
        self.layout_cols = cols
        self.draw_plot()
        self._update_control_states()

    def set_figure(self, figure, data=None):
        self._premade_subplots = list(data) if data else []
        self.figure = figure
        self.init_ui(figure)
        self.canvas.draw()
        self._update_control_states()

    def _effective_subplots(self):
        """Data-driven subplots take precedence; pre-made data otherwise."""
        return self.subplots if self.subplots else self._premade_subplots

    def _update_control_states(self):
        """Enable sidebar controls only when they can act on this figure.

        Data-driven plots (``self.subplots`` set via plot/plot_multi or
        direct assignment followed by draw) support restyling. Pre-made
        figures handed in by dialogs cannot be restyled by the sidebar
        (the renderer owns data-driven figures only), so those controls
        are disabled with an explanatory tooltip instead of silently
        doing nothing. Figure export and image copy always work.
        """
        data_driven = bool(getattr(self, "subplots", []))
        reason = (
            "Available for data-driven plots."
            if data_driven
            else "Not available for this pre-made figure: it was built by a "
            "dialog with its own styling. Use the dialog controls, the "
            "Matplotlib navigation toolbar (pan/zoom), or export the figure."
        )
        try:
            for widget in (
                self.side_theme,
                self.side_type,
                self.side_marker,
                self.side_lstyle,
                self.line_color_btn,
                self.mark_color_btn,
                self.side_grid,
                self.side_legend,
                self.side_crosshair,
                self.side_xmin,
                self.side_xmax,
                self.side_ymin,
                self.side_ymax,
            ):
                widget.setEnabled(data_driven)
                widget.setToolTip(reason)
            has_data = bool(self._exportable_tables())
            self.excel_btn.setEnabled(has_data)
            self.excel_btn.setToolTip(
                "Export the plotted source data (full precision) to XLSX."
                if has_data
                else "No source data is attached to this figure, so there "
                "is nothing to export. (Data-driven plots and figures "
                "created with attached data can be exported.)"
            )
        except AttributeError:
            # Sidebar not built yet (during __init__ before create_sidebar).
            pass

    def _exportable_tables(self):
        """Build (sheet_name, DataFrame) pairs from recoverable source data.

        Uses top-level x/y when present, else the traces. Values are
        taken exactly as plotted (no recomputation, no rounding).
        Returns [] when no subplot carries usable source data.
        """
        tables = []
        for i, data in enumerate(self._effective_subplots()):
            if not isinstance(data, dict):
                continue
            traces = data.get("traces") or [
                {"x": data.get("x"), "y": data.get("y"), "label": data.get("ylabel")}
            ]
            columns = {}
            x_label = data.get("xlabel") or "X"
            for trace_index, trace in enumerate(traces):
                if not isinstance(trace, dict):
                    continue
                trace_x = trace.get("x", data.get("x"))
                trace_y = trace.get("y", data.get("y"))
                if trace_x is None or trace_y is None:
                    continue
                if trace_index == 0:
                    columns[x_label] = list(trace_x)
                y_label = (
                    trace.get("label")
                    or data.get("ylabel")
                    or f"Y{trace_index + 1}"
                )
                # Disambiguate duplicate column names.
                unique_y_label = y_label
                suffix = 2
                while unique_y_label in columns:
                    unique_y_label = f"{y_label} ({suffix})"
                    suffix += 1
                columns[unique_y_label] = list(trace_y)
            if len(columns) < 2:
                continue
            frame = pd.DataFrame(columns)
            sheet_name = str(data.get("title") or f"Plot_{i + 1}")[:30].replace("/", "")
            tables.append((sheet_name, frame))
        return tables

    def draw_plot(self):
        """Render the current plot without allowing callback errors to kill Qt."""
        if not self.subplots:
            return
        try:
            self.figure._seebeck_layout_rows = self.layout_rows
            self.figure._seebeck_layout_cols = self.layout_cols
            _, self.crosshair_lines = render_plot_figure(
                self.figure,
                self.subplots,
                style=self.current_style,
                plot_type=self.plot_type,
                line_style=self.line_style,
                marker_style=self.marker_style,
                line_width=self.line_width,
                marker_size=self.marker_size,
                line_color=self.line_color,
                show_grid=self.show_grid,
                show_legend=self.show_legend,
                crosshair_enabled=self.crosshair_enabled,
                xlim=self.xlim,
                ylim=self.ylim,
            )
            self.canvas.draw_idle()
            self._update_control_states()
        except Exception as exc:
            # Exceptions raised from Qt signal handlers can terminate the whole
            # desktop process on some PyQt builds. Log the full traceback and
            # show a bounded, actionable message instead of silently aborting.
            logger.exception("Plot rendering failed")
            self.statusBar().showMessage(f"Plot failed: {exc}", 15000)
            QMessageBox.critical(
                self,
                "Unable to create plot",
                f"The plot could not be rendered. The application is still running.\n\n{exc}\n\nSee the application log for technical details.",
            )

    def closeEvent(self, event):
        """Release Matplotlib callbacks and figure resources when the window closes."""
        try:
            if hasattr(self, "canvas"):
                self.canvas.mpl_disconnect(getattr(self, "_motion_cid", -1))
                self.canvas.mpl_disconnect(getattr(self, "_click_cid", -1))
                self.canvas.close()
            if getattr(self, "figure", None) is not None:
                self.figure.clear()
                plt.close(self.figure)
        except Exception:
            logger.exception("Error while releasing plot window resources")
        super().closeEvent(event)

    def copy_to_clipboard(self):
        buf = io.BytesIO()
        self.figure.savefig(buf, format="png", dpi=300)
        QGuiApplication.clipboard().setImage(QImage.fromData(buf.getvalue()))
        self.statusBar().showMessage("Image copied to clipboard", 2000)

    def export_figure(self):
        """Export the current figure in publication-ready raster or vector form."""
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Publication Figure",
            "Seebeck_Prime_Figure.pdf",
            "PDF (*.pdf);;SVG (*.svg);;TIFF (*.tif *.tiff);;PNG (*.png);;EPS (*.eps)",
        )
        if not path:
            return
        extension = path.rsplit(".", 1)[-1].lower() if "." in path else ""
        if not extension:
            extension = {
                "PDF (*.pdf)": "pdf",
                "SVG (*.svg)": "svg",
                "TIFF (*.tif *.tiff)": "tif",
                "PNG (*.png)": "png",
                "EPS (*.eps)": "eps",
            }.get(selected_filter, "pdf")
            path = f"{path}.{extension}"
        raster_formats = {"png", "tif", "tiff"}
        try:
            self.figure.savefig(
                path,
                format=extension,
                dpi=600 if extension in raster_formats else None,
                bbox_inches="tight",
                facecolor="white",
                edgecolor="none",
            )
            self.statusBar().showMessage(
                f"Publication figure exported: {path}", 7000
            )
        except Exception as exc:
            self.statusBar().showMessage(f"Figure export failed: {exc}", 10000)

    def export_data_to_excel(self):
        tables = self._exportable_tables()
        if not tables:
            self.statusBar().showMessage(
                "Data export unavailable: no source data is attached to "
                "this figure.",
                8000,
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export", "Plot_Data.xlsx", "Excel Files (*.xlsx)"
        )
        if not path:
            return
        try:
            if self.table_file_service is None:
                raise RuntimeError("The application table file service is not configured.")
            self.table_file_service.save_workbook(tables, path)
            self.statusBar().showMessage(f"Exported to {path}", 5000)
        except Exception as e:
            self.statusBar().showMessage(f"Error: {str(e)}", 5000)


class TraceStyleDialog(QDialog):
    def __init__(self, trace_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Customize Curve")
        self.data = trace_data
        self.init_ui()

    def init_ui(self):
        l = QVBoxLayout(self)
        f = QFormLayout()
        self.lbl = QLineEdit(self.data.get("label", "Data"))
        f.addRow("Label:", self.lbl)
        self.col_btn = QPushButton()
        self.col = self.data.get("color", "#1f77b4")
        self.col_btn.setStyleSheet(f"background-color: {self.col}; min-width: 40px;")
        self.col_btn.clicked.connect(self.pick)
        f.addRow("Color:", self.col_btn)
        self.mk = QComboBox()
        self.mk.addItems(["Circle", "Square", "Triangle", "Diamond", "Star", "None"])
        rev = {
            "o": "Circle",
            "s": "Square",
            "^": "Triangle",
            "D": "Diamond",
            "*": "Star",
            "": "None",
        }
        self.mk.setCurrentText(rev.get(self.data.get("marker", "o"), "Circle"))
        f.addRow("Marker:", self.mk)
        l.addLayout(f)
        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        l.addWidget(bb)

    def pick(self):
        c = QColorDialog.getColor(QColor(self.col), self)
        if c.isValid():
            self.col = c.name()
            self.col_btn.setStyleSheet(
                f"background-color: {self.col}; min-width: 40px;"
            )

    def get_properties(self):
        m = {
            "Circle": "o",
            "Square": "s",
            "Triangle": "^",
            "Diamond": "D",
            "Star": "*",
            "None": "",
        }
        return {
            "label": self.lbl.text(),
            "color": self.col,
            "marker": m.get(self.mk.currentText(), "o"),
        }
