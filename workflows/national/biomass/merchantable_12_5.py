"""Convert 7.5 cm whole-stem volume to 12.5 cm net merchantable volume.

The BC v3/v3.10 yield curves are on a **whole-stem 7.5 cm gross** basis
(``VHA_WSV_LIV`` at ``UTIL = 7.5`` in the FAIB PSP compiler).  VRI
``LIVE_STAND_VOLUME_125`` is **net merchantable at 12.5 cm**
(``VHA_DWB_LIV`` at ``UTIL = 12.5``: 30 cm stump, 10 cm top DIB, BEC
decay/waste/breakage).  The two bases are not interchangeable and the
Boudewyn (2007) Table 14 total-to-merchantable model is a different
conversion: its input is the full live-tree total, not a 7.5 cm whole-stem
volume.

This module applies the observed BC PSP basis ratio

    ratio(group, V) = sum(VHA_DWB_LIV at 12.5) / sum(VHA_WSV_LIV at 7.5)

in species-group and whole-stem-volume bins.  The coefficients are in
``parameters/psp_merchantable_12_5_ratio.csv``; the derivation is described
in ``parameters/README.md``.  The ratio is a measured basis conversion, not
a yield calibration and not a policy/AAC statement.
"""

from __future__ import annotations

import csv
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

__all__ = [
    "PSP_RATIO_FILE",
    "MerchantableRatioError",
    "load_ratio_table",
    "merchantable_group",
    "ratio_for_volume",
    "vol_total_7_5_to_merchantable_12_5",
]

PSP_RATIO_FILE = (
    Path(__file__).resolve().parent
    / "parameters"
    / "psp_merchantable_12_5_ratio.csv"
)

# Curve species are NFI genus codes.  The PSP table groups are the coarse
# stand-type groups used by the BC curve payload.
GROUP_PREFIXES: tuple[tuple[str, str], ...] = (
    ("PINU", "pine"),
    ("PICE", "spruce"),
    ("PSEU", "fir"),
    ("ABIE", "fir"),
    ("POPU", "deciduous"),
    ("BETU", "deciduous"),
    ("ALNU", "deciduous"),
    ("ACER", "deciduous"),
    ("GENH", "deciduous"),
    ("LARI", "larch"),
    ("GENC", "other_conifer"),
    ("THUJ", "other_conifer"),
    ("TSUG", "other_conifer"),
    ("CUPR", "other_conifer"),
)

GROUPS = frozenset(
    {"pine", "spruce", "fir", "deciduous", "larch", "other_conifer"}
)


class MerchantableRatioError(ValueError):
    """Raised when a species or ratio-table row cannot be resolved."""


def merchantable_group(species: str) -> str:
    """Return the PSP stand-type group for an NFI species code."""

    text = str(species).strip().upper()
    if not text:
        raise MerchantableRatioError("species code is empty")
    for prefix, group in GROUP_PREFIXES:
        if text.startswith(prefix):
            return group
    raise MerchantableRatioError(
        f"no 12.5 cm net merchantable group for species {species!r}"
    )


@lru_cache(maxsize=1)
def load_ratio_table() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Load the PSP ratio table as monotone interpolation arrays per group."""

    if not PSP_RATIO_FILE.is_file():
        raise MerchantableRatioError(f"missing PSP ratio table: {PSP_RATIO_FILE}")

    rows_by_group: dict[str, list[dict[str, float]]] = {}
    with PSP_RATIO_FILE.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {
            "species_group",
            "volume_min_m3ha",
            "volume_max_m3ha",
            "n_visits",
            "ratio",
            "wsv_7_5_m3",
            "dwb_12_5_m3",
        }
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise MerchantableRatioError(
                f"{PSP_RATIO_FILE} lacks columns: {sorted(missing)}"
            )
        for row in reader:
            group = row["species_group"].strip()
            if group not in GROUPS:
                raise MerchantableRatioError(
                    f"unknown species group {group!r} in {PSP_RATIO_FILE}"
                )
            values = {
                "volume_min_m3ha": float(row["volume_min_m3ha"]),
                "volume_max_m3ha": float(row["volume_max_m3ha"]),
                "n_visits": float(row["n_visits"]),
                "ratio": float(row["ratio"]),
                "wsv_7_5_m3": float(row["wsv_7_5_m3"]),
                "dwb_12_5_m3": float(row["dwb_12_5_m3"]),
            }
            if not all(math.isfinite(value) for value in values.values()):
                raise MerchantableRatioError(
                    f"non-finite ratio-table value for {group}: {row}"
                )
            if values["volume_min_m3ha"] < 0.0:
                raise MerchantableRatioError(
                    f"negative volume bound for {group}: {row}"
                )
            if not 0.0 <= values["ratio"] <= 1.0:
                raise MerchantableRatioError(
                    f"ratio outside 0..1 for {group}: {row}"
                )
            rows_by_group.setdefault(group, []).append(values)

    table: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for group, rows in rows_by_group.items():
        rows = sorted(rows, key=lambda record: record["volume_min_m3ha"])
        x = [0.0]
        y = [0.0]
        previous_ratio = 0.0
        for record in rows:
            midpoint = 0.5 * (
                record["volume_min_m3ha"] + record["volume_max_m3ha"]
            )
            if x and midpoint <= x[-1]:
                raise MerchantableRatioError(
                    f"overlapping volume bins for {group}"
                )
            if record["ratio"] + 1e-12 < previous_ratio:
                raise MerchantableRatioError(
                    f"ratio table is not monotone for {group}"
                )
            x.append(midpoint)
            y.append(record["ratio"])
            previous_ratio = record["ratio"]
        table[group] = (np.asarray(x), np.asarray(y))

    missing_groups = GROUPS - set(table)
    if missing_groups:
        raise MerchantableRatioError(
            f"{PSP_RATIO_FILE} misses groups: {sorted(missing_groups)}"
        )
    return table


def ratio_for_volume(volume: float, group: str) -> float:
    """Return the 12.5 cm net / 7.5 cm whole-stem ratio for one group."""

    try:
        value = float(volume)
    except (TypeError, ValueError) as exc:
        raise MerchantableRatioError(
            f"volume must be numeric, got {volume!r}"
        ) from exc
    if not math.isfinite(value):
        raise MerchantableRatioError(f"volume must be finite, got {volume!r}")
    if value < 0.0:
        raise MerchantableRatioError(
            f"volume must be non-negative, got {volume!r}"
        )
    if group not in GROUPS:
        raise MerchantableRatioError(f"unknown merchantable group {group!r}")
    x, y = load_ratio_table()[group]
    return float(np.interp(value, x, y))


def vol_total_7_5_to_merchantable_12_5(
    volume: float, species: str
) -> dict[str, Any]:
    """Convert 7.5 cm whole-stem gross volume to 12.5 cm net merchantable.

    Returns ``vol_merchantable``, ``prop_merch`` and ``merchantable_group``.
    """

    group = merchantable_group(species)
    proportion = ratio_for_volume(volume, group)
    return {
        "vol_merchantable": proportion * float(volume),
        "prop_merch": proportion,
        "merchantable_group": group,
    }
