import numpy as np
import pytest
from scipy.special import gamma
from seebeck_prime.domain import spb, hall

@pytest.mark.parametrize("lam", [0.0, 1.0, 2.0])
def test_spb_mobility_boltzmann_limit_is_mu0(lam):
    mu0 = 125.0
    got = spb._spb_mobility_from_reduced_fermi_level(-35.0, mu0, lam)
    assert got == pytest.approx(mu0, rel=1e-10)

def test_spb_mobility_uses_lambda_at_finite_eta():
    vals = [spb._spb_mobility_from_reduced_fermi_level(1.0, 100.0, x) for x in (0.0, 1.0, 2.0)]
    assert len(set(round(x, 8) for x in vals)) == 3

def test_spb_optimal_transport_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        spb.predict_optimal_transport(1.0, 300.0, 100.0, -1.0)

@pytest.mark.parametrize("value", [0.0, -0.0])
def test_hall_zero_rh_is_undefined(value):
    assert np.isnan(hall.calculate_hall_carrier_density(value))

def test_hall_zero_and_nonfinite_array_entries_are_nan():
    result = hall.calculate_hall_carrier_density(np.array([1e-8, 0.0, np.nan, np.inf, -1e-8]))
    assert np.isfinite(result[0]) and np.isnan(result[1]) and np.isnan(result[2]) and np.isnan(result[3]) and np.isfinite(result[4])
