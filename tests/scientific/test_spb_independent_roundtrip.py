"""Independent SPB round-trip verification (REPAIR-1 WP2).

Forward quantities are computed here from the published single-
parabolic-band relations using Blatt-normalised Fermi-Dirac integrals
evaluated by direct quadrature written in this file. No production
SPB function is called for the forward direction. The resulting
(S, n, T, lambda) are then passed to the production effective-mass
solver, which must recover the original m*/m_e.

This establishes numerical self-consistency of the implementation
(claims: implementation matches the published SPB mathematics). It is
NOT experimental validation of any specimen effective mass: no
same-specimen published m* reference exists in this project, and none
is fabricated here.
"""
from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.special import gamma as gamma_fn

from seebeck_prime.domain.spb import calculate_effective_mass

K_B = 1.380649e-23
E_CHARGE = 1.602176634e-19
PLANCK_H = 6.62607015e-34
M_E = 9.1093837015e-31
KB_OVER_E_UV = K_B / E_CHARGE * 1e6


def _blatt_fermi(j, eta):
    """Complete Fermi-Dirac integral in Blatt's normalised convention,
    F_j = (1/Gamma(j+1)) int_0^inf x^j / (1 + exp(x-eta)) dx."""
    upper = max(eta + 60.0, 60.0)
    value, _ = quad(
        lambda x: x**j / (1.0 + math.exp(x - eta)) if x - eta < 500 else 0.0,
        0.0,
        upper,
        limit=200,
        epsrel=1e-11,
        epsabs=1e-30,
    )
    return value / gamma_fn(j + 1.0)


def _forward_seebeck_uv_k(eta, lam):
    """S = (kB/e) * [(lam+2) Fhat_{lam+1}/Fhat_lam - eta]  (magnitude)."""
    ratio = _blatt_fermi(lam + 1.0, eta) / _blatt_fermi(lam, eta)
    return KB_OVER_E_UV * ((lam + 2.0) * ratio - eta)


def _forward_density_cm3(eta, mass_ratio, temperature_k):
    """n = 2 (2 pi m* kB T / h^2)^(3/2) * Fhat_{1/2}(eta), in cm^-3."""
    m_star = mass_ratio * M_E
    n_m3 = (
        2.0
        * (2.0 * math.pi * m_star * K_B * temperature_k / PLANCK_H**2) ** 1.5
        * _blatt_fermi(0.5, eta)
    )
    return n_m3 * 1e-6


CASES = [
    # (eta, m*/me, T [K], lambda)
    (-4.0, 1.0, 300.0, 0.0),   # non-degenerate
    (-4.0, 0.5, 800.0, 1.0),
    (-1.0, 1.0, 300.0, 2.0),
    (-1.0, 3.0, 500.0, 0.0),
    (0.0, 1.0, 300.0, 0.0),
    (0.0, 2.0, 700.0, 1.0),
    (2.0, 1.5, 300.0, 2.0),
    (2.0, 0.8, 1000.0, 0.0),
    (6.0, 1.0, 300.0, 1.0),    # degenerate
    (6.0, 2.5, 600.0, 2.0),
    (10.0, 1.0, 300.0, 0.0),   # strongly degenerate
    (-8.0, 1.2, 300.0, 2.0),   # deep Boltzmann regime
]


@pytest.mark.parametrize(("eta", "mass_ratio", "temperature_k", "lam"), CASES)
def test_production_solver_recovers_forward_effective_mass(
    eta, mass_ratio, temperature_k, lam
):
    seebeck = _forward_seebeck_uv_k(eta, lam)
    density = _forward_density_cm3(eta, mass_ratio, temperature_k)
    assert seebeck > 0 and density > 0

    recovered, eta_recovered = calculate_effective_mass(
        seebeck, density, temperature_k, lambda_scat=lam
    )

    # Tolerance justification: the production eta inversion uses
    # xtol=1e-5 (abs) on a quantity entering m* through F_{1/2}(eta)
    # raised to 2/3; 2e-4 relative on m*/me is >10x above the observed
    # discrepancies and far below any physical input uncertainty.
    assert recovered == pytest.approx(mass_ratio, rel=2e-4)
    assert eta_recovered == pytest.approx(eta, abs=1e-3)


@pytest.mark.parametrize("lam", [0.0, 1.0, 2.0])
def test_forward_seebeck_matches_production_curve_at_same_eta(lam):
    """Cross-check the forward S(eta) itself against the production
    seebeck_from_reduced_fermi_level at several eta values."""
    from seebeck_prime.domain.spb import seebeck_from_reduced_fermi_level

    for eta in (-3.0, 0.0, 3.0, 8.0):
        expected = _forward_seebeck_uv_k(eta, lam)
        assert float(seebeck_from_reduced_fermi_level(eta, lam)) == pytest.approx(
            expected, rel=1e-6
        )


def test_solver_failures_return_nan_not_fabricated_mass():
    # Non-positive density / temperature cannot yield a mass.
    for seebeck, density, temperature in [
        (200.0, 0.0, 300.0),
        (200.0, -1e19, 300.0),
        (200.0, 1e19, 0.0),
        (200.0, 1e19, -300.0),
        (np.nan, 1e19, 300.0),
    ]:
        mass, _eta = calculate_effective_mass(seebeck, density, temperature)
        assert np.isnan(mass)


def test_unbracketable_seebeck_returns_nan():
    """|S| far beyond the inversion bracket range yields NaN, not a
    clamped/fabricated eta."""
    mass, eta = calculate_effective_mass(100000.0, 1e19, 300.0)
    assert np.isnan(mass)
    assert np.isnan(eta)
