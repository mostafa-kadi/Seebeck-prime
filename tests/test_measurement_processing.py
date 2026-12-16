"""Unit tests for pure measurement-table processing workflows."""

import numpy as np
import pandas as pd
import pytest

from seebeck_prime.application.measurement_processing import (
    combine_seebeck_uncertainty,
    combine_sigma_uncertainty,
    find_column,
    process_four_probe_table,
    process_laser_flash_table,
    process_raw_seebeck_table,
)


def test_find_column_matches_longest_alias():
    df = pd.DataFrame(columns=["Temperature (K)", "Seebeck (uV/K)", "Sigma (S/cm)"])
    assert find_column(df, ["seebeck", "alpha"]) == "Seebeck (uV/K)"
    assert find_column(df, ["unknown"]) is None


def test_process_four_probe_table_converts_and_groups():
    raw = pd.DataFrame(
        {
            "Temperature (K)": [300.0, 300.0, 350.0],
            "Conductivity (S/cm)": [100.0, 100.0, 90.0],
            "Seebeck (uV/K)": [100.0, 100.0, 120.0],
        }
    )
    result = process_four_probe_table(raw)

    assert list(result.columns) == ["T_K", "sigma", "±σ", "S", "±S"]
    assert list(result["T_K"]) == [300.0, 350.0]
    assert result.loc[result["T_K"] == 300.0, "sigma"].iloc[0] == pytest.approx(10000.0)
    assert result.loc[result["T_K"] == 300.0, "S"].iloc[0] == pytest.approx(100e-6)
    assert result.loc[result["T_K"] == 300.0, "±σ"].iloc[0] == pytest.approx(0.0)
    assert result.loc[result["T_K"] == 350.0, "sigma"].iloc[0] == pytest.approx(9000.0)


def test_process_four_probe_table_honours_the_declared_kelvin_header():
    # The header declares Kelvin, so the values are taken as Kelvin - even
    # for a cryogenic mean below the legacy 250 K inference threshold.
    raw = pd.DataFrame(
        {
            "Temperature (K)": [25.0, 25.0],
            "Conductivity (S/cm)": [100.0, 100.0],
            "Seebeck (uV/K)": [100.0, 100.0],
        }
    )
    result = process_four_probe_table(raw)
    assert list(result["T_K"]) == [25.0]


def test_process_four_probe_table_converts_a_declared_celsius_header():
    raw = pd.DataFrame(
        {
            "Temperature (degC)": [25.0, 25.0],
            "Conductivity (S/cm)": [100.0, 100.0],
            "Seebeck (uV/K)": [100.0, 100.0],
        }
    )
    result = process_four_probe_table(raw)
    assert list(result["T_K"]) == [298.15]


def test_process_four_probe_table_none_input():
    assert process_four_probe_table(None) is None


def test_process_laser_flash_table_groups_by_temperature_in_kelvin():
    # The header declares Kelvin: the values are used as they are, which
    # matches the Kappa dialog's laser-flash import path (SE-026).
    raw = pd.DataFrame(
        {
            "Temperature (K)": [300.0, 300.0, 350.0],
            "Thermal Conductivity (W/mK)": [2.0, 2.0, 1.5],
        }
    )
    result = process_laser_flash_table(raw)

    assert list(result.columns) == ["T_K", "kappa", "±κ"]
    assert list(result["T_K"]) == [300.0, 350.0]
    assert result["kappa"].tolist() == pytest.approx([2.0, 1.5])
    assert result["±κ"].tolist() == pytest.approx([0.0, 0.0])


def test_process_laser_flash_table_requires_temperature_and_kappa():
    raw = pd.DataFrame({"Diffusivity": [1.0, 2.0]})
    assert process_laser_flash_table(raw) is None
    assert process_laser_flash_table(None) is None


def test_process_raw_seebeck_table_regression_slope():
    raw = pd.DataFrame(
        {
            "T (K)": [300, 300, 300],
            "Delta T (K)": [1.0, 2.0, 3.0],
            "Delta V (mV)": [0.1, 0.2, 0.3],
        }
    )
    result = process_raw_seebeck_table(raw)

    assert list(result["T_K"]) == [300.0]
    assert result["S_uVK"].iloc[0] == pytest.approx(100.0)
    assert result["S"].iloc[0] == pytest.approx(100e-6)
    assert result["±S"].iloc[0] == pytest.approx(0.0)


def test_process_raw_seebeck_table_none_input():
    assert process_raw_seebeck_table(None) is None


def test_combine_sigma_uncertainty_without_geometry_returns_statistical_error():
    sigma = np.array([1e5, 1e5])
    stat = np.array([100.0, 200.0])
    result = combine_sigma_uncertainty(sigma, stat, None, None, None, None, None, None)
    np.testing.assert_allclose(result, stat)


def test_combine_sigma_uncertainty_combines_geometric_relative_errors():
    sigma = np.array([1e5])
    stat = np.array([100.0])
    result = combine_sigma_uncertainty(
        sigma,
        stat,
        width=0.004,
        width_err=0.00004,
        thickness=0.001,
        thickness_err=0.00001,
        probe_length=0.008,
        probe_length_err=0.00008,
    )
    expected = 1e5 * np.sqrt(0.001 ** 2 + 3 * 0.01 ** 2)
    assert result[0] == pytest.approx(expected)


def test_combine_seebeck_uncertainty_adds_reference_error_in_quadrature():
    stat = np.array([2e-6])
    result = combine_seebeck_uncertainty(stat, 1.0)
    assert result[0] == pytest.approx(np.sqrt(4e-12 + 1e-12))


def test_services_facade_delegates_to_pure_functions():
    from seebeck_prime.application.services import ThermoelectricAnalyzer
    from seebeck_prime.application import measurement_processing

    raw = pd.DataFrame(
        {
            "Temperature (K)": [300.0],
            "Thermal Conductivity (W/mK)": [2.0],
        }
    )

    class SingleStore:
        def __init__(self, data):
            self.data = data

        def read(self, path):
            return self.data

    analyzer = ThermoelectricAnalyzer(lf_file="unused.csv", data_store=SingleStore(raw))
    assert analyzer.lf_raw is raw
    np.testing.assert_allclose(
        analyzer.process_laser_flash()["kappa"].values,
        process_laser_flash_table(raw)["kappa"].values,
    )


# --- Phase 9D-3: declared-unit handling in the legacy importers ---

def _fp_frame(sigma_header, sigma_vals, seebeck_header, seebeck_vals,
              temp_header="Temperature (K)", temps=(300.0, 300.0)):
    return pd.DataFrame(
        {
            temp_header: list(temps),
            sigma_header: list(sigma_vals),
            seebeck_header: list(seebeck_vals),
        }
    )


def test_four_probe_si_labeled_matches_vendor_units():
    vendor = process_four_probe_table(
        _fp_frame("Conductivity (S/cm)", [1000.0, 1002.0], "Seebeck (uV/K)", [-150.0, -151.0])
    )
    si = process_four_probe_table(
        _fp_frame("Conductivity (S/m)", [100000.0, 100200.0], "Seebeck (V/K)", [-0.00015, -0.000151])
    )
    assert si["sigma"].tolist() == pytest.approx(vendor["sigma"].tolist(), rel=1e-12)
    assert si["S"].tolist() == pytest.approx(vendor["S"].tolist(), rel=1e-12)
    assert si["T_K"].tolist() == vendor["T_K"].tolist()


@pytest.mark.parametrize(
    ("header", "value", "expected_sigma"),
    [
        ("Resistivity (Ohm-cm)", 0.01, 10000.0),
        ("Resistivity (Ω·cm)", 0.01, 10000.0),
        ("Resistivity (Ω·m)", 0.0001, 10000.0),
        ("Resistivity (mOhm-cm)", 10.0, 100.0),
        ("Resistivity (mΩ·cm)", 10.0, 100.0),
    ],
)
def test_four_probe_resistivity_units(header, value, expected_sigma):
    raw = _fp_frame(header, [value, value], "Seebeck (uV/K)", [-150.0, -150.0])
    result = process_four_probe_table(raw)
    assert result["sigma"].iloc[0] == pytest.approx(expected_sigma, rel=1e-12)


def test_four_probe_conductivity_column_wins_over_resistivity():
    raw = pd.DataFrame(
        {
            "Temperature (K)": [300.0],
            "Conductivity (S/cm)": [1000.0],
            "Resistivity (Ohm-cm)": [999.0],
            "Seebeck (uV/K)": [-150.0],
        }
    )
    result = process_four_probe_table(raw)
    assert result["sigma"].iloc[0] == pytest.approx(100000.0)


@pytest.mark.parametrize(
    ("sigma_header", "seebeck_header"),
    [
        ("conductivity (s/cm)", "Seebeck (µV/K)"),
        ("Conductivity ( S/cm )", "Seebeck ( μV/K )"),
        ("SIGMA (S/CM)", "SEEBECK (UV/K)"),
    ],
)
def test_four_probe_unit_spelling_variants(sigma_header, seebeck_header):
    result = process_four_probe_table(
        _fp_frame(sigma_header, [1000.0, 1000.0], seebeck_header, [-150.0, -150.0])
    )
    assert result["sigma"].iloc[0] == pytest.approx(100000.0, rel=1e-12)
    assert result["S"].iloc[0] == pytest.approx(-150e-6, rel=1e-12)


@pytest.mark.parametrize(
    ("sigma_header", "seebeck_header"),
    [
        ("Conductivity (S/furlong)", "Seebeck (uV/K)"),
        ("Conductivity (S/cm)", "Seebeck (V/furlong)"),
    ],
)
def test_four_probe_unsupported_units_raise(sigma_header, seebeck_header):
    raw = _fp_frame(sigma_header, [1000.0, 1000.0], seebeck_header, [-150.0, -150.0])
    with pytest.raises(ValueError, match="Unsupported"):
        process_four_probe_table(raw)


def _rs_frame(dv_header, dv_vals, t_header="T (K)", t_vals=(300.0, 300.0, 300.0),
              spt_header=None, spt_vals=None):
    data = {t_header: list(t_vals), "deltaT": [1.0, 2.0, 3.0], dv_header: list(dv_vals)}
    if spt_header is not None:
        data[spt_header] = list(spt_vals)
    return pd.DataFrame(data)


def test_raw_seebeck_microvolt_and_volt_delta_v_match_millivolt():
    mv = process_raw_seebeck_table(_rs_frame("deltaV (mV)", [0.15, 0.30, 0.45]))
    uv = process_raw_seebeck_table(_rs_frame("deltaV (uV)", [150.0, 300.0, 450.0]))
    v = process_raw_seebeck_table(_rs_frame("deltaV (V)", [0.00015, 0.00030, 0.00045]))
    assert uv["S"].iloc[0] == pytest.approx(mv["S"].iloc[0], rel=1e-12)
    assert v["S"].iloc[0] == pytest.approx(mv["S"].iloc[0], rel=1e-12)


def test_raw_seebeck_spt_in_volts_matches_microvolts():
    uv = process_raw_seebeck_table(
        _rs_frame("deltaV (mV)", [0.15, 0.30, 0.45],
                  spt_header="Spt (uV/K)", spt_vals=[-150.0] * 3)
    )
    vv = process_raw_seebeck_table(
        _rs_frame("deltaV (mV)", [0.15, 0.30, 0.45],
                  spt_header="Spt (V/K)", spt_vals=[-0.00015] * 3)
    )
    assert vv["S"].iloc[0] == pytest.approx(uv["S"].iloc[0], rel=1e-12)
    assert uv["S"].iloc[0] == pytest.approx(0.0, abs=1e-15)


def test_raw_seebeck_declared_celsius_matches_kelvin():
    k = process_raw_seebeck_table(_rs_frame("deltaV (mV)", [0.15, 0.30, 0.45]))
    c = process_raw_seebeck_table(
        _rs_frame("deltaV (mV)", [0.15, 0.30, 0.45],
                  t_header="T (°C)", t_vals=(26.85, 26.85, 26.85))
    )
    assert c["T_K"].iloc[0] == pytest.approx(k["T_K"].iloc[0], abs=0.11)
    assert c["S"].tolist() == pytest.approx(k["S"].tolist(), rel=1e-12)


def test_raw_seebeck_unsupported_delta_v_unit_raises():
    with pytest.raises(ValueError, match="Unsupported"):
        process_raw_seebeck_table(_rs_frame("deltaV (nV)", [150.0, 300.0, 450.0]))


def test_laser_flash_w_per_cm_k_matches_w_per_mk():
    si = process_laser_flash_table(
        pd.DataFrame({"Temperature (K)": [300.0, 300.0],
                      "Thermal Conductivity (W/mK)": [1.5, 1.52]})
    )
    cm = process_laser_flash_table(
        pd.DataFrame({"Temperature (K)": [300.0, 300.0],
                      "Thermal Conductivity (W/(cm·K))": [0.015, 0.0152]})
    )
    assert cm["kappa"].tolist() == pytest.approx(si["kappa"].tolist(), rel=1e-12)


def test_laser_flash_unsupported_kappa_unit_raises():
    raw = pd.DataFrame(
        {"Temperature (K)": [300.0],
         "Thermal Conductivity (kcal/(m·h·K))": [1.29]}
    )
    with pytest.raises(ValueError, match="Unsupported"):
        process_laser_flash_table(raw)


def test_unlabeled_temperature_warns_but_keeps_legacy_values():
    raw = _fp_frame(
        "Conductivity (S/cm)", [1000.0, 800.0], "Seebeck (uV/K)", [-150.0, -180.0],
        temp_header="Temperature", temps=(300.0, 400.0),
    )
    with pytest.warns(UserWarning, match="not declared"):
        result = process_four_probe_table(raw)
    # Legacy magnitude heuristic values are preserved (mean > 250 -> K),
    # but the inference is no longer silent.
    assert list(result["T_K"]) == [300.0, 400.0]


@pytest.mark.parametrize(
    ("temp_header", "values", "expected_k"),
    [("Temperature (K)", [25.0, 25.0], [25.0]), ("Temperature (°C)", [25.0, 25.0], [298.15])],
)
def test_declared_temperature_headers_emit_no_inference_warning(temp_header, values, expected_k):
    import warnings

    raw = _fp_frame(
        "Conductivity (S/cm)", [100.0, 100.0], "Seebeck (uV/K)", [100.0, 100.0],
        temp_header=temp_header, temps=tuple(values),
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = process_four_probe_table(raw)
    assert not [w for w in caught if "not declared" in str(w.message)]
    assert list(result["T_K"]) == pytest.approx(expected_k)
