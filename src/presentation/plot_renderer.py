"""Qt-independent, validated Matplotlib figure renderer.

This module deliberately contains no Qt imports so rendering, data validation,
figure lifecycle and stress behaviour can be tested in a headless environment.
"""
from __future__ import annotations

import logging
from typing import Any, Iterable

import numpy as np

from .plot_style import publication_style_context

logger = logging.getLogger(__name__)

_LINE_STYLES = {"Solid": "-", "Dashed": "--", "Dotted": ":", "Dash-Dot": "-."}
_MARKERS = {"Circle": "o", "Square": "s", "Triangle": "^", "Diamond": "D", "Star": "*", "None": ""}


def _numeric_1d(values: Any, name: str) -> np.ndarray:
    try:
        arr = np.asarray(values, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Plot {name} data must contain only numeric values.") from exc
    if arr.ndim != 1:
        raise ValueError(f"Plot {name} data must be one-dimensional; received shape {arr.shape}.")
    return arr


def _prepare_trace(trace: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, Any, Any]:
    if "x" not in trace or "y" not in trace:
        raise ValueError("Each plot trace must contain both x and y data.")
    x = _numeric_1d(trace["x"], "x")
    y = _numeric_1d(trace["y"], "y")
    if x.size != y.size:
        raise ValueError(f"Plot x/y lengths differ ({x.size} and {y.size}).")
    if x.size == 0:
        raise ValueError("The selected dataset contains no points to plot.")
    valid = np.isfinite(x) & np.isfinite(y)
    x, y = x[valid], y[valid]
    if x.size == 0:
        raise ValueError("The selected dataset contains no finite x/y pairs.")

    def prepare_error(key: str):
        raw = trace.get(key)
        if raw is None:
            return None
        err = _numeric_1d(raw, key)
        if err.size != valid.size:
            raise ValueError(f"{key} length ({err.size}) does not match the original data length ({valid.size}).")
        err = err[valid]
        if np.any(np.isfinite(err) & (err < 0)):
            raise ValueError(f"{key} values cannot be negative.")
        # Missing uncertainty stays missing (masked), rather than being silently
        # converted to zero. Matplotlib accepts masked error arrays.
        if not np.any(np.isfinite(err) & (err > 0)):
            return None
        return np.ma.masked_invalid(err)

    return x, y, prepare_error("xerr"), prepare_error("yerr")


def render_plot_figure(
    figure,
    subplots: list[dict[str, Any]],
    *,
    style: Any = None,
    plot_type: str = "Line + Scatter",
    line_style: str = "Solid",
    marker_style: str = "Circle",
    line_width: float = 2.0,
    marker_size: float = 6.0,
    line_color: str = "#1f77b4",
    show_grid: bool = False,
    show_legend: bool = False,
    crosshair_enabled: bool = False,
    xlim: tuple[float, float] | None = None,
    ylim: tuple[float, float] | None = None,
):
    """Clear and redraw ``figure``; return axes and crosshair line references."""
    if not subplots:
        figure.clear()
        return [], []
    rows = max(1, int(getattr(figure, "_seebeck_layout_rows", 1)))
    cols = max(1, int(getattr(figure, "_seebeck_layout_cols", 1)))
    if len(subplots) > rows * cols:
        cols = (len(subplots) + rows - 1) // rows

    axes, crosshairs = [], []
    with publication_style_context(style):
        figure.clear()
        ls = _LINE_STYLES.get(line_style, "-")
        marker = _MARKERS.get(marker_style, "o")
        if plot_type == "Scatter Plot":
            ls = "None"
        elif plot_type == "Line Plot":
            marker = ""

        for index, panel in enumerate(subplots, start=1):
            ax = figure.add_subplot(rows, cols, index)
            axes.append(ax)
            if crosshair_enabled:
                crosshairs.extend([
                    ax.axvline(0, color="red", linestyle=":", linewidth=0.5, visible=False, label="v"),
                    ax.axhline(0, color="red", linestyle=":", linewidth=0.5, visible=False, label="h"),
                ])
            traces = panel.get("traces") or ([panel] if "x" in panel else [])
            autoscale_points = []
            for trace in traces:
                x, y, xerr, yerr = _prepare_trace(trace)
                fmt = marker + ls
                if not fmt:
                    fmt = "-"
                result = ax.errorbar(
                    x, y, xerr=xerr, yerr=yerr, fmt=fmt,
                    capsize=3, linewidth=line_width, markersize=marker_size,
                    color=trace.get("color") or line_color,
                    label=trace.get("label", "Data"), alpha=0.8, picker=5,
                )
                result[0].trace_data = trace
                xerr_values = np.zeros_like(x) if xerr is None else np.ma.filled(xerr, 0.0)
                yerr_values = np.zeros_like(y) if yerr is None else np.ma.filled(yerr, 0.0)
                autoscale_points.extend([
                    np.column_stack((x - xerr_values, y - yerr_values)),
                    np.column_stack((x + xerr_values, y + yerr_values)),
                ])

            title = panel.get("title")
            xlabel = panel.get("xlabel")
            ylabel = panel.get("ylabel")
            if title:
                ax.title_obj = ax.set_title(title, picker=True)
            if xlabel:
                ax.xlabel_obj = ax.set_xlabel(xlabel, picker=True)
            if ylabel:
                ax.ylabel_obj = ax.set_ylabel(ylabel, picker=True)

            # Reference overlays are data-driven and included before autoscaling.
            for line in panel.get("hlines", []) or []:
                if isinstance(line, dict):
                    ax.axhline(line["y"], color=line.get("color", "black"), linestyle=line.get("linestyle", "--"), label=line.get("label"))
                else:
                    ax.axhline(line, linestyle="--")
            for line in panel.get("vlines", []) or []:
                if isinstance(line, dict):
                    ax.axvline(line["x"], color=line.get("color", "black"), linestyle=line.get("linestyle", "--"), label=line.get("label"))
                else:
                    ax.axvline(line, linestyle="--")

            if show_grid:
                ax.grid(True)
            if show_legend:
                handles, labels = ax.get_legend_handles_labels()
                if handles:
                    ax.legend()
            # Exclude hidden crosshair artists from autoscaling.
            ax.relim(visible_only=True)
            if autoscale_points:
                ax.update_datalim(np.vstack(autoscale_points))
            ax.autoscale_view()
            ax.margins(x=0.05, y=0.08)
            if xlim is not None:
                ax.set_xlim(xlim)
            if ylim is not None:
                ax.set_ylim(ylim)

    try:
        figure.tight_layout()
    except (ValueError, RuntimeError) as exc:
        logger.warning("tight_layout could not be applied; retaining Matplotlib layout: %s", exc)
    return axes, crosshairs
