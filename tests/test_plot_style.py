"""Regression tests for publication-oriented plotting defaults."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from seebeck_prime.presentation.plot_style import (
    PUBLICATION_RCPARAMS,
    publication_style_context,
)


def test_publication_style_context_applies_non_latex_journal_defaults():
    original_usetex = plt.rcParams["text.usetex"]
    with publication_style_context():
        assert plt.rcParams["text.usetex"] is False
        assert plt.rcParams["font.size"] == PUBLICATION_RCPARAMS["font.size"]
        assert plt.rcParams["xtick.direction"] == "in"
        assert plt.rcParams["ytick.direction"] == "in"
        assert plt.rcParams["savefig.dpi"] == 600
    assert plt.rcParams["text.usetex"] == original_usetex


def test_publication_figure_exports_as_vector_and_high_resolution_raster(tmp_path):
    with publication_style_context():
        fig, ax = plt.subplots(figsize=(3.54, 2.75))
        ax.plot([300, 400, 500], [0.1, 0.2, 0.3], marker="o")
        ax.set_xlabel("Temperature (K)")
        ax.set_ylabel("Seebeck coefficient (mV/K)")
        for extension in ("pdf", "svg", "png"):
            path = tmp_path / f"publication_figure.{extension}"
            fig.savefig(path, dpi=600, bbox_inches="tight")
            assert path.exists() and path.stat().st_size > 1000
        plt.close(fig)
