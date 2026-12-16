"""Weighted mobility — Snyder et al. (2020) Equation 1, characterised as tests.

The published expression (Advanced Materials 32 (2020), 2001537;
DOI 10.1002/adma.202001537; author manuscript OSTI 1630067) is

    mu_w = 331 * (1/rho) * (T/300)^(-3/2)
           * [ exp(s-2)/(1+exp(-5(s-1)))
               + (3/pi^2)*s/(1+exp(5(s-1))) ],   s = |S|/(k_B/e),

with rho in mOhm*cm, T in K, S in uV/K, k_B/e = 86.3 uV/K as published,
mu_w in cm^2/(V*s). These tests verify the implementation against an
independent calculation of that published expression (written here from
the paper, importing no production helper for the reference values).

They do NOT validate the physics experimentally: no usable published
mobility reference exists in this project's benchmark set. Passing
these tests establishes claims A-C only (published traceable equation,
implementation matches it, independent reference agreement) — not
claim D (experimental validation).

Historical note: the pre-repair implementation used a second term
3*pi^2/(s+1e-9) that diverged as |S| -> 0. That term is not in the
published equation and has been corrected (see
validation/remediation/WEIGHTED_MOBILITY_AUDIT.md, addendum).
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from seebeck_prime.domain.transport import calculate_weighted_mobility

KB_OVER_E_UV_PUBLISHED = 86.3  # uV/K, as published in Snyder et al. (2020)


def _published_mu_w(temperature_k, resistivity_mohm_cm, seebeck_uv_k):
    """Independent calculation of Snyder et al. (2020) Equation 1."""
    s = abs(seebeck_uv_k) / KB_OVER_E_UV_PUBLISHED
    term1 = math.exp(s - 2.0) / (1.0 + math.exp(-5.0 * (s - 1.0)))
    term2 = (3.0 / math.pi**2) * s / (1.0 + math.exp(5.0 * (s - 1.0)))
    return 331.0 * (1.0 / resistivity_mohm_cm) * (temperature_k / 300.0) ** (-1.5) * (term1 + term2)


# =====================================================================
# Matches the published equation
# =====================================================================

@pytest.mark.parametrize(
    ("temperature", "rho", "seebeck"),
    [
        (300.0, 1.0, -150.0),
        (300.0, 10.0, 200.0),
        (320.0, 1.1, -160.0),
        (850.0, 2.5, -75.0),
        (400.0, 0.5, 25.0),      # just above the |S| > 20 uV/K qualification
        (600.0, 3.0, -300.0),
        (300.0, 1.0, 800.0),     # high |S|
    ],
)
def test_matches_published_equation_1(temperature, rho, seebeck):
    value = float(calculate_weighted_mobility(temperature, rho, seebeck))
    expected = _published_mu_w(temperature, rho, seebeck)
    assert value == pytest.approx(expected, rel=1e-12)


def test_sign_symmetry():
    """mu_w depends on |S|: +S and -S give identical results."""
    for seebeck in (20.0, 150.0, 400.0):
        assert float(calculate_weighted_mobility(300.0, 1.0, seebeck)) == pytest.approx(
            float(calculate_weighted_mobility(300.0, 1.0, -seebeck)), rel=1e-15
        )


def test_zero_seebeck_is_finite_and_matches_published_expression():
    """S = 0: the published expression is finite (no singularity, no clipping)."""
    value = float(calculate_weighted_mobility(300.0, 1.0, 0.0))
    assert np.isfinite(value)
    assert value == pytest.approx(_published_mu_w(300.0, 1.0, 0.0), rel=1e-12)
    # the pre-repair implementation returned ~1e13 here; the published
    # expression returns ~0.3 cm^2/(V*s) at rho = 1 mOhm.cm, T = 300 K.
    assert value < 1.0


@pytest.mark.parametrize("seebeck", [1.0, -1.0, 5.0, -10.0, 19.0])
def test_small_seebeck_is_finite_and_matches_published_expression(seebeck):
    """|S| <= 20 uV/K is outside the paper's ~3% accuracy qualification,
    but the expression itself stays finite (no artificial singularity)."""
    value = float(calculate_weighted_mobility(300.0, 1.0, seebeck))
    assert np.isfinite(value)
    assert value == pytest.approx(_published_mu_w(300.0, 1.0, seebeck), rel=1e-12)


# =====================================================================
# Scaling laws and unit convention
# =====================================================================

def test_input_scale_is_resistivity_in_mohm_cm():
    base = float(calculate_weighted_mobility(300.0, 1.0, -150.0))
    doubled = float(calculate_weighted_mobility(300.0, 2.0, -150.0))
    assert doubled == pytest.approx(base / 2.0, rel=1e-12)


def test_temperature_law_is_t_to_minus_3_over_2():
    base = float(calculate_weighted_mobility(300.0, 1.0, -150.0))
    for factor in (0.5, 2.0):
        scaled = float(calculate_weighted_mobility(300.0 * factor, 1.0, -150.0))
        assert scaled == pytest.approx(base * factor ** (-1.5), rel=1e-12)


def test_seebeck_input_is_microvolt_per_kelvin():
    """Feeding V/K numerics into a uV/K contract must not silently agree."""
    value_uvk = float(calculate_weighted_mobility(300.0, 1.0, -150.0))
    value_vk = float(calculate_weighted_mobility(300.0, 1.0, -150e-6))
    assert value_vk != pytest.approx(value_uvk, rel=1e-6)


# =====================================================================
# Invalid-input handling and identity
# =====================================================================

@pytest.mark.parametrize(
    ("temperature", "rho", "seebeck"),
    [
        (300.0, 0.0, -150.0),    # rho = 0
        (300.0, -1.0, -150.0),   # rho < 0
        (0.0, 1.0, -150.0),      # T = 0
        (-300.0, 1.0, -150.0),   # T < 0
        (np.inf, 1.0, -150.0),
        (300.0, np.inf, -150.0),
        (300.0, 1.0, np.nan),
        (np.nan, 1.0, -150.0),
    ],
)
def test_invalid_inputs_yield_nan(temperature, rho, seebeck):
    assert np.isnan(float(calculate_weighted_mobility(temperature, rho, seebeck)))


def test_weighted_mobility_is_not_the_hall_mobility():
    """mu_w and mu_H are different physical quantities."""
    from seebeck_prime.domain.hall import calculate_hall_mobility

    mu_w = float(calculate_weighted_mobility(300.0, 1.0, -150.0))
    mu_h_si = float(calculate_hall_mobility(1.0e-4, 1.0e5))  # m^2/(V.s)
    mu_h_cm2 = mu_h_si * 1e4

    assert mu_w != pytest.approx(mu_h_cm2, rel=1e-3)
    assert mu_w > 0.0 and mu_h_cm2 > 0.0
