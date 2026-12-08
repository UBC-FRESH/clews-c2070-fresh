"""Parsed inputs for the national ecodistrict composition front end.

The layer is composition/shape evidence only.  It reads three published
inputs and never invents an ecological attribute:

* the national SCANFI area frame, which decides the needed keys;
* the RSYC ecostrat hierarchy, which supplies the ecodistrict/ecoregion/
  ecoprovince/ecozone keys used by the model catalogue;
* the published national-scale RSYC volume catalogue.

The tile front-end dataset supplies the CMAI-age prior only; no tile model is
ever read into this layer.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..assortments.rsyc import load_rsyc_volume_models
from ..assortments.rsyc_backbone import (
    GROUP_TARGETS,
    build_model_index,
    normalise_species,
)

AREA_FRAME_COLUMNS = frozenset(
    {
        "level",
        "unit_id",
        "ecozone",
        "ecoprovince",
        "ecoprovince_id",
        "ecodistrict",
        "ecodistrict_id",
        "province",
        "scanfi_class",
        "rsyc_species",
        "area_ha",
        "crown_closure_area_ha",
        "forest_area_ha",
        "area_fraction_of_forest",
        "basis",
        "allocation_fraction",
        "confidence",
    }
)
HIERARCHY_COLUMNS = frozenset(
    {
        "ecozone",
        "ecoprovince",
        "ecoregion",
        "ecodistrict",
        "ecodistrict_id",
        "join_key",
    }
)
TILE_PRIOR_COLUMNS = frozenset(
    {
        "species",
        "species_group",
        "tile_ecozone",
        "target_cmai_age_years",
        "target_source",
        "prior_cmai_age_transformed",
    }
)
UNIT_ATTRIBUTE_COLUMNS = (
    "ecodistrict_id",
    "ecodistrict",
    "ecoprovince",
    "ecoprovince_id",
    "ecozone",
    "province",
)
ECOPROVINCE_RESIDUAL_TOLERANCE_HA = 1e-6


class InputError(ValueError):
    """Raised when an input artifact violates its expected contract."""


@dataclass(frozen=True)
class AreaCell:
    """One SCANFI ecodistrict x province x species area-frame cell."""

    cell_key: str
    curve_key: str
    unit_id: str
    province: str
    ecodistrict_id: int
    ecodistrict: str
    ecoregion: str
    ecoprovince: str
    ecozone: str
    ecodistrict_key: str
    ecoregion_key: str
    ecoprovince_key: str
    ecozone_key: str
    scanfi_class: str
    target_species: str
    species_kind: str
    species_group: str
    area_ha: float
    crown_closure_area_ha: float
    forest_area_ha: float
    area_fraction_of_forest: float
    basis: str
    allocation_fraction: float
    confidence: str

    def hierarchy_key(self, level: str) -> str:
        """Return the catalogue strata id for one ecological level."""
        return {
            "ecodistrict": self.ecodistrict_key,
            "ecoregion": self.ecoregion_key,
            "ecoprovince": self.ecoprovince_key,
            "ecozone": self.ecozone_key,
        }[level]


@dataclass(frozen=True)
class TilePrior:
    """Tile front-end CMAI-age evidence used as the ecodistrict prior."""

    species_groups: dict[str, str]
    targets: tuple[tuple[str, str, float], ...]
    priors: tuple[tuple[str, str, float], ...]
    target_source_counts: dict[str, int]

    @property
    def n_cells(self) -> int:
        return len(self.targets)


def _require_columns(frame: pd.DataFrame, required: frozenset[str], label: str) -> None:
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise InputError(f"{label} missing columns: {', '.join(missing)}")


def _text(value: Any, label: str) -> str:
    text = "" if pd.isna(value) else str(value).strip()
    if not text:
        raise InputError(f"{label} contains an empty value")
    return text


def _finite(value: Any, label: str) -> float:
    number = float(value)
    if not np.isfinite(number):
        raise InputError(f"{label} is not finite: {value!r}")
    return number


def load_hierarchy(ecostrat_path: Path) -> pd.DataFrame:
    """Load the RSYC ecodistrict hierarchy and derive the catalogue keys."""
    import geopandas as gpd

    path = Path(ecostrat_path)
    if not path.exists():
        raise FileNotFoundError(f"RSYC ecostrat layer not found: {path}")
    frame = gpd.read_file(path, layer="ecodistricts", ignore_geometry=True)
    _require_columns(frame, HIERARCHY_COLUMNS, "RSYC ecodistrict layer")
    frame = frame.copy()
    frame["ecodistrict_id"] = frame["ecodistrict_id"].astype(int)
    if frame["ecodistrict_id"].duplicated().any():
        raise InputError("RSYC ecodistrict layer contains duplicate ecodistrict_id")
    frame["ecodistrict_key"] = frame["join_key"].astype(str).str.strip()
    if (frame["ecodistrict_key"] == "").any():
        raise InputError("RSYC ecodistrict layer contains an empty join_key")
    frame["ecoregion_key"] = frame["ecodistrict_key"].str.rsplit("/", n=1).str[0]
    frame["ecoprovince_key"] = frame["ecoregion_key"].str.rsplit("/", n=1).str[0]
    frame["ecozone_key"] = frame["ecozone"].astype(str).str.strip()
    expected_ecoprovince = frame["ecozone_key"] + "/" + frame["ecoprovince"].astype(str)
    if not (frame["ecoprovince_key"] == expected_ecoprovince).all():
        raise InputError("ecodistrict join_key does not nest inside its ecoprovince")
    columns = [
        "ecodistrict_id",
        "ecodistrict",
        "ecoregion",
        "ecoprovince",
        "ecozone",
        "ecodistrict_key",
        "ecoregion_key",
        "ecoprovince_key",
        "ecozone_key",
    ]
    return frame[columns].reset_index(drop=True)


def load_tile_prior(tile_metadata_path: Path) -> TilePrior:
    """Load the tile front-end targets and priors used as the ecodistrict prior."""
    path = Path(tile_metadata_path)
    if not path.exists():
        raise FileNotFoundError(f"tile front-end metadata not found: {path}")
    frame = pd.read_csv(
        path,
        dtype={"species": str, "species_group": str, "tile_ecozone": str},
        low_memory=False,
    )
    _require_columns(frame, TILE_PRIOR_COLUMNS, "tile front-end metadata")

    species_groups: dict[str, str] = {}
    pairs = frame[["species", "species_group"]].drop_duplicates().to_dict("records")
    for row in pairs:
        species_text = _text(row["species"], "tile front-end species")
        group_text = _text(row["species_group"], "tile front-end species_group")
        known = species_groups.setdefault(species_text, group_text)
        if known != group_text:
            raise InputError(
                f"tile front-end species {species_text} maps to two species groups: "
                f"{known!r} and {group_text!r}"
            )

    targets: list[tuple[str, str, float]] = []
    priors: list[tuple[str, str, float]] = []
    for row in frame.to_dict("records"):
        group = _text(row["species_group"], "tile front-end species_group")
        ecozone = _text(row["tile_ecozone"], "tile front-end tile_ecozone")
        targets.append(
            (
                group,
                ecozone,
                _finite(row["target_cmai_age_years"], "tile target CMAI age"),
            )
        )
        priors.append(
            (
                group,
                ecozone,
                _finite(
                    row["prior_cmai_age_transformed"],
                    "tile prior cmai_age_transformed",
                ),
            )
        )

    source_counts = frame["target_source"].astype(str).value_counts().to_dict()
    return TilePrior(
        species_groups=species_groups,
        targets=tuple(targets),
        priors=tuple(priors),
        target_source_counts={str(key): int(value) for key, value in source_counts.items()},
    )


def load_model_index(
    models_path: Path,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Index the published national-scale RSYC volume models."""
    models = load_rsyc_volume_models(Path(models_path))
    return build_model_index(models)


def _merge_hierarchy(frame: pd.DataFrame, hierarchy: pd.DataFrame) -> pd.DataFrame:
    merged = frame.merge(
        hierarchy,
        on="ecodistrict_id",
        how="left",
        suffixes=("", "_hierarchy"),
        validate="many_to_one",
    )
    unmapped = merged["ecodistrict_key"].isna()
    if unmapped.any():
        missing = sorted(merged.loc[unmapped, "ecodistrict_id"].unique().tolist())
        raise InputError(
            f"area frame references {len(missing)} ecodistricts absent from the "
            f"RSYC hierarchy: {missing[:5]}"
        )
    for column in ("ecozone", "ecoprovince", "ecodistrict"):
        mismatch = merged[column].astype(str) != merged[f"{column}_hierarchy"].astype(str)
        if mismatch.any():
            example = merged.loc[mismatch, ["unit_id", column, f"{column}_hierarchy"]]
            raise InputError(
                f"area frame {column} disagrees with the RSYC hierarchy: "
                f"{example.head(3).to_dict('records')}"
            )
    return merged.drop(
        columns=[f"{column}_hierarchy" for column in ("ecozone", "ecoprovince", "ecodistrict")]
    )


def _require_unit_consistency(frame: pd.DataFrame) -> None:
    counts = frame.groupby("unit_id")[list(UNIT_ATTRIBUTE_COLUMNS)].nunique()
    conflicting = counts.index[(counts > 1).any(axis=1)].tolist()
    if conflicting:
        raise InputError(
            f"{len(conflicting)} area-frame unit_ids carry conflicting attributes: "
            f"{conflicting[:5]}"
        )


def load_area_frame(
    path: Path,
    hierarchy: pd.DataFrame,
    species_groups: Mapping[str, str],
) -> tuple[list[AreaCell], dict[str, Any]]:
    """Parse the SCANFI ecodistrict area frame into the needed keys."""
    frame_path = Path(path)
    if not frame_path.exists():
        raise FileNotFoundError(f"SCANFI area frame not found: {frame_path}")
    frame = pd.read_csv(frame_path, low_memory=False)
    _require_columns(frame, AREA_FRAME_COLUMNS, "SCANFI ecodistrict area frame")

    unknown_levels = sorted(set(frame["level"].astype(str)) - {"ecodistrict"})
    if unknown_levels:
        raise InputError(f"area frame contains non-ecodistrict levels: {unknown_levels}")

    frame = frame.copy()
    frame["unit_id"] = frame["unit_id"].astype(str).str.strip()
    frame["province"] = frame["province"].astype(str).str.strip().str.upper()
    frame["ecodistrict_id"] = frame["ecodistrict_id"].astype(int)
    frame["area_ha"] = pd.to_numeric(frame["area_ha"], errors="coerce")
    if frame["area_ha"].isna().any():
        raise InputError("area frame contains non-numeric area_ha")
    frame["target_species"] = frame["rsyc_species"].map(normalise_species)
    if frame.duplicated(["unit_id", "target_species"]).any():
        raise InputError("area frame contains duplicate unit_id x species rows")

    positive = frame.loc[frame["area_ha"] > 0.0].copy()
    diagnostics = {
        "source_rows": len(frame),
        "positive_area_rows": len(positive),
        "zero_area_rows_excluded": len(frame) - len(positive),
        "zero_area_ha_excluded": float(frame.loc[frame["area_ha"] <= 0.0, "area_ha"].sum()),
        "total_area_ha": float(positive["area_ha"].sum()),
    }
    if positive.empty:
        raise InputError("area frame has no positive-area cells")

    _require_unit_consistency(positive)
    merged = _merge_hierarchy(positive, hierarchy)

    cells: list[AreaCell] = []
    for row in merged.to_dict("records"):
        target_species = str(row["target_species"])
        group = species_groups.get(target_species)
        if group is None:
            raise InputError(
                f"area-frame species {target_species} has no tile front-end "
                "species_group; refusing to invent one"
            )
        unit_id = _text(row["unit_id"], "unit_id")
        ecodistrict_id = int(row["ecodistrict_id"])
        cells.append(
            AreaCell(
                cell_key=f"ecodistrict:{unit_id}|{target_species}",
                curve_key=f"ecodistrict:{ecodistrict_id}|{target_species}",
                unit_id=unit_id,
                province=_text(row["province"], "province"),
                ecodistrict_id=ecodistrict_id,
                ecodistrict=_text(row["ecodistrict"], "ecodistrict"),
                ecoregion=_text(row["ecoregion"], "ecoregion"),
                ecoprovince=_text(row["ecoprovince"], "ecoprovince"),
                ecozone=_text(row["ecozone"], "ecozone"),
                ecodistrict_key=_text(row["ecodistrict_key"], "ecodistrict_key"),
                ecoregion_key=_text(row["ecoregion_key"], "ecoregion_key"),
                ecoprovince_key=_text(row["ecoprovince_key"], "ecoprovince_key"),
                ecozone_key=_text(row["ecozone_key"], "ecozone_key"),
                scanfi_class=_text(row["scanfi_class"], "scanfi_class"),
                target_species=target_species,
                species_kind="group" if target_species in GROUP_TARGETS else "species",
                species_group=group,
                area_ha=_finite(row["area_ha"], "area_ha"),
                crown_closure_area_ha=_finite(
                    row["crown_closure_area_ha"], "crown_closure_area_ha"
                ),
                forest_area_ha=_finite(row["forest_area_ha"], "forest_area_ha"),
                area_fraction_of_forest=_finite(
                    row["area_fraction_of_forest"], "area_fraction_of_forest"
                ),
                basis=_text(row["basis"], "basis"),
                allocation_fraction=_finite(
                    row["allocation_fraction"], "allocation_fraction"
                ),
                confidence=_text(row["confidence"], "confidence"),
            )
        )
    cells.sort(key=lambda cell: cell.cell_key)
    diagnostics["distinct_curve_keys"] = len({cell.curve_key for cell in cells})
    diagnostics["distinct_ecodistricts"] = len({cell.ecodistrict_id for cell in cells})
    diagnostics["distinct_units"] = len({cell.unit_id for cell in cells})
    return cells, diagnostics


def check_ecoprovince_residual(
    ecodistrict_path: Path, ecoprovince_path: Path
) -> dict[str, Any]:
    """Prove the ecodistrict frame needs no extra ecoprovince residual keys.

    ``national_area_weights.csv`` is the ecoprovince control frame.  Any area it
    carries that no ecodistrict cell represents would need a key this layer does
    not build, so a positive residual is a hard stop rather than a silent gap.
    """
    districts = pd.read_csv(ecodistrict_path, low_memory=False)
    provinces = pd.read_csv(ecoprovince_path, low_memory=False)
    for frame, label in (
        (districts, "ecodistrict area frame"),
        (provinces, "ecoprovince area frame"),
    ):
        _require_columns(
            frame,
            frozenset({"unit_id", "ecozone", "ecoprovince", "rsyc_species", "area_ha"}),
            label,
        )
    for frame in (districts, provinces):
        frame["ecoprovince_key"] = (
            frame["ecozone"].astype(str) + "/" + frame["ecoprovince"].astype(str)
        )
        frame["target_species"] = frame["rsyc_species"].map(normalise_species)
    district_total = districts.groupby(
        ["ecoprovince_key", "target_species"], as_index=False
    )["area_ha"].sum()
    province_total = provinces.groupby(
        ["ecoprovince_key", "target_species"], as_index=False
    )["area_ha"].sum()
    residual = province_total.merge(
        district_total,
        on=["ecoprovince_key", "target_species"],
        how="outer",
        suffixes=("_province", "_ecodistrict"),
        indicator=True,
    )
    residual[["area_ha_province", "area_ha_ecodistrict"]] = residual[
        ["area_ha_province", "area_ha_ecodistrict"]
    ].fillna(0.0)
    residual["residual_ha"] = (
        residual["area_ha_province"] - residual["area_ha_ecodistrict"]
    )
    positive = residual.loc[residual["residual_ha"] > ECOPROVINCE_RESIDUAL_TOLERANCE_HA]
    if not positive.empty:
        raise InputError(
            f"ecoprovince frame carries {len(positive)} ecoprovince x species cells "
            f"with {float(positive['residual_ha'].sum()):.3f} ha that no ecodistrict "
            "cell represents; this layer builds ecodistrict keys only"
        )
    return {
        "ecoprovince_cells": len(province_total),
        "ecodistrict_cells": len(district_total),
        "max_abs_residual_ha": float(residual["residual_ha"].abs().max()),
        "positive_residual_cells": len(positive),
        "ecoprovince_only_area_ha": float(positive["residual_ha"].sum()),
        "tolerance_ha": ECOPROVINCE_RESIDUAL_TOLERANCE_HA,
    }
