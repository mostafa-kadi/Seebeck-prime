"""Normalize externally supplied column labels into application contracts."""

from __future__ import annotations

import re

import pandas as pd

from seebeck_prime.application.unit_conversion import to_base_value


def _alias_is_plausible(alias: str, src_col: str) -> bool:
    """Reject matches between physically different quantities.

    Guards (audit issues SE-031 / SE-032):

    * ``"conductivity"`` must not capture a *thermal* conductivity column
      ("Thermal Conductivity (W/mK)"), which would otherwise feed kappa
      values into the electrical-conductivity slot and leave the
      thermal-conductivity target unmapped.
    * ``"k"`` must not capture a temperature column ("T (K)").
    * ``"s"`` must not capture an S/cm conductivity column.
    """
    if alias == "conductivity" and (
        "thermal" in src_col or "kappa" in src_col or "\u03ba" in src_col
    ):
        return False
    if alias == "k" and ("temp" in src_col or src_col.endswith("(k)")):
        return False
    if alias == "s" and (
        re.search(r"s/[mc]", src_col) or "conductivity" in src_col
    ):
        return False
    if alias in ("k", "kappa", "kappa_total", "thermal") and "power" in src_col:
        # A Power Factor column ("Power Factor (W/(m·K^2))") contains a
        # standalone "k" (in K^2) that the thermal-conductivity aliases
        # would otherwise capture, feeding PF values into the kappa slot.
        return False
    return True


def find_column_index(source_columns, aliases, used_indices=None) -> int | None:
    """Return the index of the first source column matching any alias.

    Matching rules (shared by every import path so that they cannot diverge):

    * source column names are lower-cased and stripped;
    * aliases are lower-cased as well, so "uV/K" matches "Seebeck (uV/K)";
    * longer aliases are tried first (longest, most specific match wins);
    * aliases of three characters or more match as a substring, shorter ones
      match on word boundaries;
    * physically implausible matches are rejected (see
      :func:`_alias_is_plausible`).
    """
    normalized = [str(column).lower().strip() for column in source_columns]
    used = used_indices if used_indices is not None else set()

    for alias in sorted(aliases, key=len, reverse=True):
        alias = str(alias).lower()
        for index, src_col in enumerate(normalized):
            if index in used:
                continue
            if len(alias) > 2:
                matched = alias in src_col
            else:
                matched = bool(re.search(rf"\b{re.escape(alias)}\b", src_col))
            if matched and _alias_is_plausible(alias, src_col):
                return index
    return None


def get_robust_mapped_dataframe(source_df: pd.DataFrame, search_groups):
    """Map source columns to requested targets using the legacy alias rules.

    Alias ordering, whole-word handling for short aliases, and special cases
    are intentionally preserved for compatibility with existing imports.
    """
    mapped_df, _, _ = _map_columns(source_df, search_groups, collect_units=False)
    return mapped_df


def _map_columns(source_df: pd.DataFrame, search_groups, *, collect_units: bool):
    mapped_df = pd.DataFrame()
    detected_units: dict[str, str] = {}
    found: set[str] = set()
    used_indices: set[int] = set()

    for target, aliases in search_groups:
        index = find_column_index(source_df.columns, aliases, used_indices)
        if index is None:
            continue
        mapped_df[target] = source_df.iloc[:, index]
        used_indices.add(index)
        found.add(target)
        if collect_units:
            raw_unit = extract_header_unit(source_df.columns[index])
            if raw_unit is not None:
                detected_units[target] = _validated_header_unit(
                    raw_unit, target, str(source_df.columns[index])
                )
    return mapped_df, detected_units, found


# ─── Header-unit detection ───────────────────────────────────────────────────
#
# Imported files frequently label their columns, e.g. "Seebeck (uV/K)" or
# "Electrical Conductivity (S/cm)". Those labels are authoritative: values
# must be converted from the labeled unit to SI, never reinterpreted in
# whatever unit happens to be selected in the GUI toolbar (that mismatch is
# a 1000x Seebeck / 1e6 power-factor error waiting to happen). Detection
# therefore extracts the trailing parenthesized unit, normalizes common
# spellings to the canonical forms the domain converters accept, and
# validates strictly - an explicit but unrecognized unit is an error, never
# a silent pass-through. Columns without a unit label are reported as found
# but unit-less so the caller can ask the user / fall back explicitly.

_QUANTITY_BY_TARGET = {
    "Temperature": "temperature",
    "Electrical Conductivity": "conductivity",
    "Seebeck Coeff.": "seebeck",
    "Thermal Cond.": "thermal_conductivity",
    "Power Factor": "power_factor",
    "Electronic TC": "thermal_conductivity",
    "Lattice TC": "thermal_conductivity",
    # Multi-Sample dialog target names (same physical quantities).
    "Seebeck": "seebeck",
    "Sigma": "conductivity",
    "Kappa_total": "thermal_conductivity",
}

# Keys are normalized (lower-cased, spaces removed, '*' -> '·', '^2' -> '²',
# and Ω lower-cased to ω); values are canonical spellings accepted by the
# domain converters in seebeck_prime.domain.units.
_UNIT_ALIASES: dict[str, dict[str, str]] = {
    "temperature": {
        "k": "K",
        "kelvin": "K",
        "°c": "°C",
        "c": "°C",
        "degc": "°C",
        "celsius": "°C",
    },
    "conductivity": {
        "s/m": "S/m",
        "s/cm": "S/cm",
        "ohm-cm": "Ohm-cm",
        "ohm·cm": "Ohm·cm",
        "ω·cm": "Ω·cm",
        "ω-cm": "Ω-cm",
    },
    "seebeck": {
        "v/k": "V/K",
        "µv/k": "µV/K",
        "μv/k": "μV/K",
        "uv/k": "uV/K",
        "mv/k": "mV/K",
    },
    "thermal_conductivity": {
        "w/(m·k)": "W/(m·K)",
        "w/mk": "W/mK",
        "w/m·k": "W/(m·K)",
    },
    "power_factor": {
        "w/(m·k²)": "W/(m·K²)",
        "w/mk²": "W/mK²",
        "mw/(m·k²)": "mW/(m·K²)",
        "mw/mk²": "mW/mK²",
        "µw/(m·k²)": "µW/(m·K²)",
        "µw/mk²": "µW/mK²",
        "μw/(m·k²)": "μW/(m·K²)",
        "μw/mk²": "μW/mK²",
    },
}

_SUPPORTED_UNITS_TEXT = {
    "temperature": "K, °C",
    "conductivity": "S/m, S/cm, Ohm-cm, Ω·cm, Ohm·cm",
    "seebeck": "V/K, mV/K, µV/K, μV/K, uV/K",
    "thermal_conductivity": "W/(m·K), W/(m*K), W/mK",
    "power_factor": "W/(m·K²), mW/(m·K²), µW/(m·K²) (and W/mK² spellings)",
}

_HEADER_UNIT_RE = re.compile(r"[\(\[]\s*([^\(\)\[\]]+?)\s*[\)\]]\s*$")


def extract_header_unit(column_name) -> str | None:
    """Return the trailing parenthesized/bracketed unit of a header, if any.

    Handles one level of nesting, which SI-style labels need:
    ``"Power Factor (mW/(m·K²))"`` -> ``"mW/(m·K²)"``.

    >>> extract_header_unit("Seebeck (uV/K)")
    'uV/K'
    >>> extract_header_unit("Power Factor (mW/(m·K²))")
    'mW/(m·K²)'
    >>> extract_header_unit("Temperature") is None
    True
    """
    header = str(column_name).strip()
    match = _HEADER_UNIT_RE.search(header)
    if match:
        return match.group(1).strip()
    if header.endswith("))") and "(" in header:
        return header[header.index("(") + 1 : -1].strip() or None
    return None


def _validated_header_unit(raw_unit: str, target: str, column_name: str) -> str:
    """Normalize a header unit and validate it strictly against the domain.

    Returns the canonical spelling the domain converters accept. Raises
    ``ValueError`` with an actionable message for an explicitly labeled but
    unsupported unit (for example ``W/(cm·K)`` thermal conductivity, which
    differs from SI by a factor of 100 and must never be guessed at).
    """
    quantity = _QUANTITY_BY_TARGET.get(target)
    if quantity is None:
        return raw_unit
    key = (
        raw_unit.strip()
        .lower()
        .replace(" ", "")
        .replace("*", "·")
        .replace("^2", "²")
    )
    canonical = _UNIT_ALIASES.get(quantity, {}).get(key, raw_unit.strip())
    try:
        to_base_value(1.0, canonical, quantity, strict=True)
    except ValueError as exc:
        raise ValueError(
            f"Unrecognized unit {raw_unit!r} in column {column_name!r} "
            f"(mapped to {target!r}). Supported units for this quantity: "
            f"{_SUPPORTED_UNITS_TEXT.get(quantity, 'see domain.units')}. "
            "Fix the header or remove the unit label before importing."
        ) from exc
    return canonical


def get_mapped_dataframe_with_units(source_df: pd.DataFrame, search_groups):
    """Map columns like :func:`get_robust_mapped_dataframe`, plus header units.

    Returns:
        ``(mapped_df, detected_units, found_targets)`` where
        ``detected_units`` maps a target name to the canonical unit detected
        in that column's header (only for columns that carry a recognized
        label), and ``found_targets`` is the set of targets for which a
        source column was found at all (labeled or not). An explicitly
        labeled but unsupported unit raises ``ValueError``.
    """
    return _map_columns(source_df, search_groups, collect_units=True)


def match_source_values_to_temperatures(
    target_temperatures_k,
    source_temperatures_k,
    source_values,
    *,
    rtol: float = 1e-6,
    atol: float = 1e-6,
):
    """Match externally supplied values onto target temperature points.

    Used to attach measured Hall coefficients or carrier densities
    (which the main thermoelectric table does not contain) to existing
    table rows by temperature. A source value is assigned to a target
    row when the temperatures agree within ``atol + rtol*|T|``; the
    first matching target wins and each target receives at most one
    value. Nothing is interpolated or invented: unmatched source
    points are reported, not silently approximated.

    Returns ``(assignments, unmatched_source_indices)`` where
    ``assignments`` maps target position -> source value (float).
    """
    targets = [float(t) for t in target_temperatures_k]
    assignments: dict[int, float] = {}
    unmatched: list[int] = []
    for source_index, (source_temp, value) in enumerate(
        zip(source_temperatures_k, source_values)
    ):
        source_temp = float(source_temp)
        matched_position = None
        for position, target_temp in enumerate(targets):
            if position in assignments:
                continue
            if abs(source_temp - target_temp) <= atol + rtol * abs(target_temp):
                matched_position = position
                break
        if matched_position is None:
            unmatched.append(source_index)
        else:
            assignments[matched_position] = float(value)
    return assignments, unmatched
