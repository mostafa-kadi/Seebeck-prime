"""Regression tests for the requested Seebeck-Prime maintenance fixes."""
import numpy as np
import pytest

from seebeck_prime.application.use_cases import (
    calculate_thermoelectric_properties,
    estimate_lorenz_spb,
)
from seebeck_prime.domain.hall import calculate_hall_carrier_density, calculate_hall_coefficient_from_raw
from seebeck_prime.domain.units import (
    hall_coefficient_to_si,
    hall_coefficient_from_si,
    hall_coefficient_to_cm3,
)
from seebeck_prime.domain.uncertainty import (
    propagate_kappa_error,
    interpolate_independent_uncertainty,
)


def test_spb_lorenz_method_returns_pointwise_values_and_changes_with_lambda():
    seebeck = np.array([-100e-6, -200e-6, -300e-6])
    l0 = estimate_lorenz_spb(seebeck, 0.0)
    l2 = estimate_lorenz_spb(seebeck, 2.0)
    assert l0.shape == seebeck.shape
    assert np.all(np.isfinite(l0))
    assert np.all(np.isfinite(l2))
    assert not np.allclose(l0, l2)


def test_spb_lorenz_array_is_used_in_main_transport_calculation():
    t = np.array([300.0, 400.0, 500.0])
    sigma = np.array([1e4, 1.2e4, 1.4e4])
    seebeck = np.array([-100e-6, -150e-6, -200e-6])
    kappa = np.array([1.0, 1.1, 1.2])
    lorenz = estimate_lorenz_spb(seebeck, 1.0)
    result = calculate_thermoelectric_properties(t, sigma, seebeck, kappa, lorenz=lorenz)
    np.testing.assert_allclose(result["kappa_e"], lorenz * sigma * t)


def test_hall_unit_converters_accept_scalars_and_vectors():
    assert hall_coefficient_to_si(100.0, "cm³/C") == pytest.approx(1e-4)
    np.testing.assert_allclose(hall_coefficient_to_si([100.0, -200.0], "cm³/C"), [1e-4, -2e-4])
    np.testing.assert_allclose(hall_coefficient_from_si([1e-4, -2e-4], "cm³/C"), [100.0, -200.0])
    np.testing.assert_allclose(hall_coefficient_to_cm3([1e-4, -2e-4], "m³/C"), [100.0, -200.0])


def test_hall_carrier_density_handles_zero_dimensional_and_array_inputs():
    scalar = calculate_hall_carrier_density(np.asarray(1e-3))
    assert isinstance(scalar, float)
    assert scalar == pytest.approx(1 / (1.602176634e-19 * 1e-3))
    values = calculate_hall_carrier_density(np.array([1e-3, -2e-3, 0.0]))
    assert values.shape == (3,)
    assert values[0] > 0 and values[1] > 0 and np.isnan(values[2])


def test_hall_raw_calculation_accepts_voltage_arrays():
    result = calculate_hall_coefficient_from_raw(np.array([1e-3, -1e-3]), 1e-3, 1e-2, 0.5)
    np.testing.assert_allclose(result, [2e-4, -2e-4])


def test_kappa_uncertainty_is_finite_when_nominal_inputs_are_zero():
    assert propagate_kappa_error(0.0, 1e-6, 100.0, 1.0, 5000.0, 10.0) == pytest.approx(0.5)
    values = propagate_kappa_error(
        np.array([0.0, 1e-6]), np.array([1e-7, 1e-7]),
        np.array([100.0, 100.0]), np.array([1.0, 1.0]),
        np.array([5000.0, 5000.0]), np.array([10.0, 10.0]),
    )
    assert np.all(np.isfinite(values))


def test_kappa_uncertainty_rejects_negative_standard_uncertainty():
    with pytest.raises(ValueError, match="uncertainty"):
        propagate_kappa_error(1e-6, -1e-7, 100.0, 1.0, 5000.0, 10.0)


def test_independent_endpoint_uncertainty_uses_quadrature_weights():
    result = interpolate_independent_uncertainty([0, 10], [2, 4], 5)
    assert result == pytest.approx(np.sqrt(0.5**2 * 2**2 + 0.5**2 * 4**2))
    assert interpolate_independent_uncertainty([0, 10], [2, 4], -1) == 2
    assert interpolate_independent_uncertainty([0, 10], [2, 4], 11) == 4


def test_measurement_analyzer_uses_spb_lorenz_and_lambda_for_file_workflow():
    import pandas as pd
    from seebeck_prime.application.services import ThermoelectricAnalyzer

    temperature = np.array([300.0, 400.0, 500.0])
    seebeck = np.array([-100e-6, -150e-6, -200e-6])
    sigma = np.array([1e4, 1.2e4, 1.4e4])
    analyzer = ThermoelectricAnalyzer(lorenz="spb", spb_lambda=2.0)
    fp = pd.DataFrame({
        "T_K": temperature,
        "sigma": sigma,
        "±σ": [100.0, 120.0, 140.0],
        "S": seebeck,
        "±S": [1e-6, 1.5e-6, 2e-6],
    })
    lf = pd.DataFrame({
        "T_K": temperature,
        "kappa": [1.0, 1.1, 1.2],
        "±κ": [0.02, 0.02, 0.03],
    })
    result = analyzer.calculate_transport(fp_df=fp, lf_df=lf)
    expected_l = estimate_lorenz_spb(seebeck, 2.0)
    np.testing.assert_allclose(result["kappa_e"], sigma * temperature * expected_l)
    assert np.all(np.isfinite(result["±κₑ"]))
