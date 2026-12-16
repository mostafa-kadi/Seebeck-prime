"""Independent thermoelectric transport models."""

from __future__ import annotations

import numpy as np

# Snyder et al. (2020) define the reduced Seebeck with k_B/e = 86.3 uV/K
# (the published rounded constant). The exact CODATA value is
# 86.173332621... uV/K; the published weighted-mobility expression uses
# 86.3, and this implementation reproduces the published expression.
_KB_E_UV_K_PUBLISHED = 86.3
_WEIGHTED_MOBILITY_COEFFICIENT = 331.0


def _sigmoid(x):
    """Numerically stable logistic sigmoid 1/(1+exp(-x))."""
    x = np.asarray(x, dtype=float)
    out = np.empty_like(x)
    positive = x >= 0
    out[positive] = 1.0 / (1.0 + np.exp(-x[positive]))
    exp_x = np.exp(x[~positive])
    out[~positive] = exp_x / (1.0 + exp_x)
    return out


def calculate_weighted_mobility(temperature_k, resistivity_mohm_cm, seebeck_uv_k):
    """Calculate the weighted mobility from Snyder et al. (2020), Equation 1.

    G. J. Snyder et al., "Weighted Mobility", Advanced Materials 32 (2020),
    2001537 (DOI: 10.1002/adma.202001537); author manuscript OSTI 1630067.

    Units: temperature [K], resistivity [mΩ·cm], Seebeck [µV/K], output
    [cm²/(V·s)]. With s = |S|/(k_B/e), k_B/e = 86.3 µV/K as published:

        mu_w = 331 * (1/rho) * (T/300)^(-3/2)
               * [ exp(s-2)/(1+exp(-5(s-1)))
                   + (3/pi^2)*s/(1+exp(5(s-1))) ]

    The expression is a closed-form approximation of the exact
    Drude-Sommerfeld (free-electron, constant mean-free-path) result.
    Snyder et al. state it approximates that exact result within about
    3% for |S| > 20 µV/K; below that range the formula remains finite
    (no singularity at S = 0) but the stated accuracy does not apply.
    The temperature factor assumes acoustic-phonon scattering
    (mu ~ T^(-3/2) in the underlying model).

    Weighted mobility is **not** the Hall mobility: mu_H = |R_H|*sigma
    is a different quantity (they are related through the density-of-
    states effective mass, mu_w ~ mu_drift*(m*/m_e)^(3/2)).

    Invalid inputs (non-finite values, T <= 0, rho <= 0) yield NaN at
    the corresponding positions instead of raising, so array workflows
    keep their shape. There is no experimental validation of this
    implementation against specimens in this project (no usable
    published mobility reference exists in the benchmark set); the
    implementation is verified against the published equation only.
    """
    temperature = np.array(temperature_k, dtype=float)
    resistivity = np.array(resistivity_mohm_cm, dtype=float)
    seebeck = np.abs(np.array(seebeck_uv_k, dtype=float))

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        reduced_seebeck = seebeck / _KB_E_UV_K_PUBLISHED
        # 1/(1+exp(-5(s-1))) is sigmoid(5(s-1)); likewise the second
        # logistic denominator is sigmoid(-5(s-1)) inverted. Stable
        # forms avoid overflow in either tail.
        term1 = np.exp(reduced_seebeck - 2.0) * _sigmoid(5.0 * (reduced_seebeck - 1.0))
        term2 = (3.0 / (np.pi**2)) * reduced_seebeck * _sigmoid(-5.0 * (reduced_seebeck - 1.0))
        shape_factor = term1 + term2
        temperature_factor = (temperature / 300.0) ** (-1.5)
        result = (
            _WEIGHTED_MOBILITY_COEFFICIENT
            * (1.0 / resistivity)
            * temperature_factor
            * shape_factor
        )

    invalid = (
        ~np.isfinite(temperature)
        | ~np.isfinite(resistivity)
        | ~np.isfinite(seebeck)
        | (temperature <= 0)
        | (resistivity <= 0)
    )
    return np.where(invalid, np.nan, result)


def resistivity_to_mohm_cm(value, unit):
    """Convert the supported UI transport units to mΩ·cm.

    Raises:
        ValueError: For an unsupported unit. (Previously unknown units
            passed through unchanged, silently corrupting downstream
            weighted-mobility values.)
    """
    if unit == "mΩ·cm":
        return value
    if unit in ("Ω·cm", "Ohm-cm"):
        return value * 1000.0
    if unit == "Ω·m":
        return value * 1e5
    if unit == "S/cm":
        return 1000.0 / value
    if unit == "S/m":
        return 1e5 / value
    raise ValueError(
        f"Unknown transport unit: {unit!r}. "
        "Supported units: 'mΩ·cm', 'Ω·cm', 'Ohm-cm', 'Ω·m', 'S/cm', 'S/m'."
    )
