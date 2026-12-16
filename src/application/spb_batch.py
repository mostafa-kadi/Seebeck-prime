"""Application workflows for the SPB row-wise batch table."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from seebeck_prime.domain import spb as spb_domain


@dataclass(frozen=True)
class SPBBatchRowResult:
    """Calculated values associated with their original editable-table row."""

    row_index: int
    reduced_fermi_level: float
    effective_mass: float
    lorenz_display_value: float


def calculate_spb_batch_rows(
    temperatures_k: Sequence[float],
    seebecks_uv_k: Sequence[float],
    concentrations_cm3: Sequence[float],
    row_indices: Sequence[int],
    scattering_parameter: float,
) -> tuple[list[SPBBatchRowResult], float]:
    """Run the current SPB row calculations and return the legacy mean mass.

    Input screening/unit conversion stays at the dialog boundary. This use
    case preserves row order, Lorenz display scaling (1e8), and NaN exclusion
    for the existing arithmetic mean.
    """
    results = []
    masses = []
    for row, temperature, seebeck, concentration in zip(
        row_indices, temperatures_k, seebecks_uv_k, concentrations_cm3
    ):
        effective_mass, eta = spb_domain.calculate_effective_mass(
            seebeck,
            concentration,
            temperature,
            lambda_scat=scattering_parameter,
        )
        lorenz = spb_domain.rigorous_lorenz_number(
            eta, lambda_scat=scattering_parameter
        )
        results.append(
            SPBBatchRowResult(
                row_index=row,
                reduced_fermi_level=eta,
                effective_mass=effective_mass,
                lorenz_display_value=lorenz * 1e8,
            )
        )
        masses.append(effective_mass)

    valid_masses = [mass for mass in masses if not np.isnan(mass)]
    mean_mass = float(np.mean(valid_masses)) if valid_masses else float("nan")
    return results, mean_mass


@dataclass(frozen=True)
class SPBBatchMeanParameters:
    """Paired-valid-row mean parameters with exclusion reporting.

    Both means are taken over the same rows: those for which the
    effective mass could be calculated (finite mass from finite,
    positive T/S/n inputs). ``valid_rows`` holds (position, T, mass)
    and ``excluded_rows`` holds (position, reason) for every submitted
    row that did not contribute.
    """

    mean_mass: float
    mean_temperature_k: float
    valid_rows: tuple[tuple[int, float, float], ...]
    excluded_rows: tuple[tuple[int, str], ...]


def _exclusion_reason(temperature, seebeck, concentration, mass) -> str:
    if not (
        np.isfinite(temperature) and np.isfinite(seebeck) and np.isfinite(concentration)
    ):
        return "non-finite input value"
    if temperature <= 0:
        return "temperature must be positive"
    if seebeck <= 0:
        return "Seebeck magnitude must be positive for the SPB inversion"
    if concentration <= 0:
        return "carrier concentration must be positive"
    if not np.isfinite(mass):
        return "effective-mass calculation failed (no valid SPB solution)"
    return "excluded (unspecified)"


def calculate_spb_batch_mean_parameters_detailed(
    temperatures_k: Sequence[float],
    seebecks_uv_k: Sequence[float],
    concentrations_cm3: Sequence[float],
    scattering_parameter: float,
) -> SPBBatchMeanParameters | None:
    """Mean mass/temperature over paired valid rows, with exclusions.

    Fixes audit issue SE-034: previously the mean mass was taken over
    valid rows while the mean temperature was taken over ALL submitted
    rows, so the two numbers described different populations.
    """
    valid: list[tuple[int, float, float]] = []
    excluded: list[tuple[int, str]] = []
    for position, (temperature, seebeck, concentration) in enumerate(
        zip(temperatures_k, seebecks_uv_k, concentrations_cm3)
    ):
        mass = spb_domain.calculate_effective_mass(
            seebeck,
            concentration,
            temperature,
            lambda_scat=scattering_parameter,
        )[0]
        if np.isfinite(mass) and np.isfinite(temperature) and temperature > 0:
            valid.append((position, float(temperature), float(mass)))
        else:
            excluded.append(
                (
                    position,
                    _exclusion_reason(temperature, seebeck, concentration, mass),
                )
            )
    if not valid:
        return None
    return SPBBatchMeanParameters(
        mean_mass=float(np.mean([mass for _, _, mass in valid])),
        mean_temperature_k=float(np.mean([temp for _, temp, _ in valid])),
        valid_rows=tuple(valid),
        excluded_rows=tuple(excluded),
    )


def calculate_spb_batch_mean_parameters(
    temperatures_k: Sequence[float],
    seebecks_uv_k: Sequence[float],
    concentrations_cm3: Sequence[float],
    scattering_parameter: float,
) -> tuple[float, float] | None:
    """Return (mean mass, mean temperature) over paired valid rows.

    Both means use exactly the rows whose effective mass could be
    calculated; see calculate_spb_batch_mean_parameters_detailed for
    the valid/excluded row report.
    """
    detailed = calculate_spb_batch_mean_parameters_detailed(
        temperatures_k, seebecks_uv_k, concentrations_cm3, scattering_parameter
    )
    if detailed is None:
        return None
    return detailed.mean_mass, detailed.mean_temperature_k
