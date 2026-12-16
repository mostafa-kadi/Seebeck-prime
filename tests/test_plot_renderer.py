"""Headless regression and stress tests for the shared plot renderer."""
import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pytest

from seebeck_prime.presentation.plot_renderer import render_plot_figure


def _panel(x=None, y=None, **kwargs):
    return {
        "x": [300, 400, 500] if x is None else x,
        "y": [0.1, 0.2, 0.3] if y is None else y,
        "title": "Transport properties",
        "xlabel": "Temperature (K)",
        "ylabel": r"Seebeck coefficient ($\mu$V/K)",
        **kwargs,
    }


def test_renderer_creates_scientific_plot_with_uncertainties_and_reference_lines():
    fig = plt.figure()
    try:
        axes, crosshairs = render_plot_figure(
            fig,
            [_panel(xerr=[1, 1, 1], yerr=[0.01, 0.02, 0.20], hlines=[{"y": 0.25, "label": "Reference"}])],
            show_legend=True,
            crosshair_enabled=True,
        )
        assert len(axes) == 1
        assert len(crosshairs) == 2
        assert axes[0].get_xlabel() == "Temperature (K)"
        assert axes[0].get_ylim()[1] > 0.5  # includes the 0.20 upper error bar
        fig.canvas.draw()
    finally:
        plt.close(fig)


def test_renderer_filters_nonfinite_pairs_and_masks_missing_uncertainties():
    fig = plt.figure()
    try:
        axes, _ = render_plot_figure(
            fig,
            [_panel(x=[300, np.nan, 500, np.inf], y=[0.1, 0.2, 0.3, 0.4], yerr=[0.01, 0.02, np.nan, 0.04])],
        )
        line = axes[0].lines[0]
        assert list(line.get_xdata()) == [300.0, 500.0]
        fig.canvas.draw()
    finally:
        plt.close(fig)


@pytest.mark.parametrize(
    "panel, message",
    [
        (_panel(x=[1, 2], y=[1]), "lengths differ"),
        (_panel(x=[1, 2], y=[1, 2], yerr=[0.1]), "length"),
        (_panel(x=[1, 2], y=[1, 2], yerr=[0.1, -0.1]), "cannot be negative"),
        (_panel(x=[1, 2], y=["bad", 2]), "numeric"),
        (_panel(x=[np.nan], y=[np.inf]), "no finite"),
    ],
)
def test_renderer_rejects_invalid_trace_data_with_actionable_errors(panel, message):
    fig = plt.figure()
    try:
        with pytest.raises(ValueError, match=message):
            render_plot_figure(fig, [panel])
    finally:
        plt.close(fig)


def test_renderer_survives_100_create_render_close_cycles_without_figure_leaks():
    baseline = len(plt.get_fignums())
    for i in range(100):
        fig = plt.figure()
        render_plot_figure(
            fig,
            [_panel(x=np.linspace(300, 700, 100), y=np.linspace(0.1, 0.5 + i * 1e-4, 100), yerr=np.full(100, 0.01))],
        )
        fig.canvas.draw()
        plt.close(fig)
    assert len(plt.get_fignums()) == baseline


def test_renderer_handles_large_dataset():
    fig = plt.figure()
    try:
        x = np.linspace(250, 1000, 50_000)
        y = np.sin(x / 100) * 0.2
        axes, _ = render_plot_figure(fig, [_panel(x=x, y=y)])
        assert len(axes[0].lines[0].get_xdata()) == 50_000
        fig.canvas.draw()
    finally:
        plt.close(fig)
