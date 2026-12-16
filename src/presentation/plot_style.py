"""Consistent publication-oriented Matplotlib styling for Seebeck Prime.

SciencePlots supplies journal-inspired style sheets.  The additional rcParams
below establish reproducible typography, line weights, tick direction, and
export resolution without requiring a local LaTeX installation.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Iterator, Sequence, cast

if TYPE_CHECKING:
    try:
        from matplotlib.typing import RcKeyType  # type: ignore[attr-defined]
    except ImportError:  # Matplotlib < 3.11 stubs type RcParams keys as str
        RcKeyType = str  # type: ignore[no-redef, misc]

import matplotlib.pyplot as plt
import importlib.util
import logging

logger = logging.getLogger(__name__)

# SciencePlots is an optional style provider.  The application must still be
# able to render scientific figures when its style package is unavailable.
if importlib.util.find_spec("scienceplots") is not None:
    try:
        import scienceplots  # noqa: F401 -- registers style sheets
    except Exception:  # pragma: no cover - defensive against broken optional installs
        logger.warning("SciencePlots could not be loaded; using Matplotlib defaults", exc_info=True)


PUBLICATION_RCPARAMS = {
    "text.usetex": False,
    "font.family": "serif",
    "font.serif": ["STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8.0,
    "axes.labelsize": 9.0,
    "axes.titlesize": 9.0,
    "axes.linewidth": 0.8,
    "axes.labelpad": 4.0,
    "lines.linewidth": 1.5,
    "lines.markersize": 4.0,
    "legend.fontsize": 7.0,
    "legend.frameon": False,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.minor.visible": True,
    "ytick.minor.visible": True,
    "savefig.dpi": 600,
    "figure.dpi": 120,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
    "axes.grid": False,
}

STYLE_PROFILES = {
    "Science": ["science", "no-latex"],
    "Science (Notebook)": ["science", "notebook", "no-latex"],
    "IEEE": ["science", "ieee", "no-latex"],
    "Nature": ["science", "nature", "no-latex"],
    "High-Vis": ["science", "high-vis", "no-latex"],
    "Vibrant": ["science", "vibrant", "no-latex"],
    "Muted": ["science", "muted", "no-latex"],
}


@contextmanager
def publication_style_context(
    styles: str | Sequence[str] | None = None,
) -> Iterator[None]:
    """Temporarily apply a SciencePlots profile and publication rcParams."""
    selected = (
        list(styles)
        if styles is not None and not isinstance(styles, str)
        else styles
    )
    if selected is None:
        selected = STYLE_PROFILES["Science"]
    rcparams = dict(PUBLICATION_RCPARAMS)
    if "nature" in selected:
        rcparams["font.family"] = "sans-serif"
    if isinstance(selected, str):
        selected = [selected]
    available = set(plt.style.available)
    usable = [style for style in selected if style in available]
    # SciencePlots profiles contain names such as "science" and "no-latex".
    # Filter unavailable styles rather than letting style lookup terminate a
    # plotting callback.  Publication rcParams below provide a stable fallback.
    if len(usable) != len(selected):
        logger.debug("Unavailable Matplotlib styles ignored: %s", sorted(set(selected) - available))
    with plt.style.context(usable):
        with plt.rc_context():
            # Per-key assignment (identical semantics to passing the dict
            # to rc_context): every key above is a real rcParam, cast only
            # bridges Matplotlib 3.11's Literal-key stub typing.
            for key, value in rcparams.items():
                plt.rcParams[cast("RcKeyType", key)] = value
            yield


def set_publication_defaults() -> None:
    """Set application-wide defaults for figures created outside a context."""
    available = set(plt.style.available)
    styles = [s for s in STYLE_PROFILES["Science"] if s in available]
    if styles:
        plt.style.use(styles)
    for key, value in PUBLICATION_RCPARAMS.items():
        plt.rcParams[cast("RcKeyType", key)] = value
