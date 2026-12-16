"""Column contracts for the legacy tabular workflow."""

COL_TEMP = 0
COL_EC = 1
COL_SEEBECK = 2
COL_PF = 3
COL_K_TOTAL = 4
COL_K_E = 5
COL_K_L = 6
COL_ZT = 7
BASE_COLUMN_COUNT = 8

COLUMN_HEADERS = [
    "Temperature",
    "Electrical Conductivity",
    "Seebeck Coeff.",
    "Power Factor",
    "Thermal Cond.",
    "Electronic TC",
    "Lattice TC",
    "ZT",
]

ERROR_COLUMN_HEADERS = [
    "Temperature",
    "Electrical Conductivity",
    "±σ",
    "Seebeck Coeff.",
    "±S",
    "Power Factor",
    "±PF",
    "Thermal Cond.",
    "±κ",
    "Electronic TC",
    "±κₑ",
    "Lattice TC",
    "±κₗ",
    "ZT",
    "±ZT",
]

INPUT_COLUMNS_BASE = [COL_TEMP, COL_EC, COL_SEEBECK, COL_K_TOTAL]

# Canonical SI export contract for main-table files.
#
# The GUI's internal frame (app.data) always holds SI base units
# (K, S/m, V/K, W/(m·K), W/(m·K²)). Files written by the GUI carry these
# labeled headers so the exported values are self-describing and a reload
# reproduces the same physical quantities regardless of the toolbar unit
# selections. Import honors a labeled header unit whenever one is present
# (see application.data_mapping.get_mapped_dataframe_with_units); ZT is
# dimensionless and stays unlabeled.
EXPORT_HEADERS = {
    "Temperature": "Temperature (K)",
    "Electrical Conductivity": "Electrical Conductivity (S/m)",
    "Seebeck Coeff.": "Seebeck Coeff. (V/K)",
    "Power Factor": "Power Factor (W/(m·K²))",
    "Thermal Cond.": "Thermal Cond. (W/(m·K))",
    "Electronic TC": "Electronic TC (W/(m·K))",
    "Lattice TC": "Lattice TC (W/(m·K))",
    "ZT": "ZT",
    "±σ": "±σ (S/m)",
    "±S": "±S (V/K)",
    "±PF": "±PF (W/(m·K²))",
    "±κ": "±κ (W/(m·K))",
    "±κₑ": "±κₑ (W/(m·K))",
    "±κₗ": "±κₗ (W/(m·K))",
    "±ZT": "±ZT",
}
