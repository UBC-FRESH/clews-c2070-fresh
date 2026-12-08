#!/usr/bin/env python3
"""P9.2 Quebec basis-conversion pilot for the national VRI-calibrated layer.

The pilot joins the open Quebec 21M IEQM sample to the final 674 QC curves and
applies the Option A stand-level factor

    factor = clip(VRI basis volume / curve basis volume at the VRI age, 0, 10).

Three basis sources are supported:

``qc_bfec_net_gross``
    The QC basis requested for the P9.2 rerun.  ``vmb_ha`` is gross
    merchantable 9.1 cm (live commercial stems, bark included, before defect).
    The BFEC ``.con`` files fix ``FCT_RED_* = 1.06383``, a 4% decay + 2%
    non-use net-to-gross constant (``gross = net / 0.94``), so
    ``VRI_net = vmb_ha / 1.06383``.  The curve is treated as already being on
    the BFEC net merchantable managed/AAC basis and is used as-is.  The BFEC
    net top diameter is **undocumented**; the 6% is a net/gross constant, not
    a 12.5 cm top conversion, and this basis must not be called net 12.5 cm.

``qc_derived_12_5``
    The QC tree table ``dendro_pee_tiges_ori`` is used to derive the share of
    gross merchantable 9.1 cm volume held by trees with DBH >= 12.5 cm, by
    species group and volume class (``qc_tree_ratio.py``).  This is a **gross
    DBH-threshold** ratio, not a net 12.5 cm top-diameter conversion.  The
    IEQM tree table has no defect/net volume field.  Retained as the
    gross-QC comparison run.

``bc_psp_proxy``
    The observed BC PSP basis ratio
    ``VHA_DWB_LIV(12.5) / VHA_WSV_LIV(7.5)`` is applied as a flagged proxy.
    It is not applicable to QC and is retained only as the BC comparison run.

Raw curve arrays are never written.  The pilot reads the accepted final QC
curve payload and hashes it before and after the run.

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_pilot.py \
        --basis-source qc_bfec_net_gross \
        --gpkg tmp/qc_yield/p9_qc_pilot/work/PRODUITS_IEQM_21M.gpkg

If ``--gpkg`` is omitted, the script extracts the archived 21M GeoPackage from
``data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/
PRODUITS_IEQM_21M_GPKG.zip`` into the output work directory.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sqlite3
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.national.biomass.merchantable_12_5 import (
    MerchantableRatioError,
    merchantable_group,
)

CURVES_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/curves.json"
METRICS_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/metrics.csv"
PRIOR_PATH = REPO_ROOT / "tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv"
TYPE_DIST_PATH = REPO_ROOT / "tmp/qc_yield/manual_decode/type_eco_domain_distribution.csv"
STRATUM_CLASSIFIER_PATH = (
    REPO_ROOT / "tmp/qc_yield/qc_layer_stratum/10_layer_stratum.py"
)
RATIO_TABLE_PATH = (
    REPO_ROOT
    / "workflows/national/biomass/parameters/psp_merchantable_12_5_ratio.csv"
)
QC_DERIVED_RATIO_PATH = REPO_ROOT / "tmp/qc_yield/p9_qc_pilot/qc_derived_12_5_ratio.csv"
QC_DERIVED_VALIDATION_PATH = (
    REPO_ROOT / "tmp/qc_yield/p9_qc_pilot/qc_derived_12_5_validation.json"
)
IEQM_ZIP_PATH = (
    REPO_ROOT
    / "data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/"
    "PRODUITS_IEQM_21M_GPKG.zip"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/p9_qc_pilot"
DEFAULT_WORK_DIR = DEFAULT_OUTPUT_DIR / "work"
DEFAULT_GPKG_PATH = DEFAULT_WORK_DIR / "PRODUITS_IEQM_21M.gpkg"

MIN_PEP_SHARE = 0.01
EXPECTED_CURVES = 674
CURVE_POINTS = 200
STOCKING_YEAR = 2023
ROTATION_MIN = 40
ROTATION_MAX = 200
FACTOR_CAP = 10.0
BASIS_CHOICES = ("qc_bfec_net_gross", "qc_derived_12_5", "bc_psp_proxy")
BASIS_SOURCE_BFEC = "qc_bfec_net_gross"
BASIS_SOURCE_QC = "qc_derived_12_5"
BASIS_SOURCE_BC = "bc_psp_proxy"
BFEC_GROSSUP_FACTOR = 1.06383
BFEC_NET_GROSS_RATIO = 1.0 / BFEC_GROSSUP_FACTOR
BFEC_CONSTANT_SOURCE = (
    "BFEC .con FCT_RED_* = 1.06383 "
    "(4% decay + 2% non-use; gross = net / 0.94)"
)
BASIS_LIMITATION_BFEC = (
    "QC vmb_ha is gross merchantable (live commercial stems, DBH >= 9.1 cm, "
    "bark included, before defect). VRI gross is converted to net with the "
    "BFEC .con constant FCT_RED_* = 1.06383 (4% decay + 2% non-use; "
    "gross = net / 0.94), so VRI_net = vmb_ha / 1.06383. The curve is treated "
    "as BFEC net merchantable managed/AAC and used as-is. The BFEC net top "
    "diameter is undocumented; the 6% is a net/gross constant, not a "
    "top-diameter conversion. VRI gross is 9.1 cm, so this basis must not be "
    "described as net 12.5 cm. The 674-curve payload is documented as PEP "
    "total volume for the local curves and BFEC merchantable prior for 156 "
    "curves; the curves selected by this 21M sample are all local PEP "
    "total-volume curves (bfec_merchantable_prior=false), so the run compares "
    "VRI net merchantable with curve total volume and is a basis-mismatch "
    "diagnostic, not an accepted calibration."
)
BASIS_LIMITATION_QC = (
    "QC vmb_ha is gross merchantable (live commercial stems, DBH >= 9.1 cm, "
    "bark included, before defect). The QC-derived ratio is the share of gross "
    "9.1+ volume held by trees with DBH >= 12.5 cm, by species group and "
    "volume class. It is a gross DBH-threshold ratio, not a net 12.5 cm "
    "top-diameter conversion; decay, waste, breakage, and bark are not "
    "deducted because the IEQM tree table has no defect/net volume field."
)
BASIS_LIMITATION_BC = (
    "QC vmb_ha is gross merchantable (live commercial stems, DBH >= 9.1 cm, "
    "bark included, before defect), not net 12.5 cm. The BC PSP "
    "VHA_DWB_LIV(12.5)/VHA_WSV_LIV(7.5) ratio is used as a flagged proxy and "
    "is not a QC-derived observation."
)

# PEP / IEQM dom_bio codes to the curve BEC labels used by the 674 catalogue.
DOM_BIO_TO_BEC: dict[str, str] = {
    "2": "Érablière à tilleul",
    "3": "Érablière à bouleau jaune",
    "4": "Sapinière à bouleau jaune",
    "5": "Sapinière à bouleau blanc",
    "6": "Pessière à mousses",
    "7": "Pessière à lichens",
    "8": "Toundra forestière",
    "9": "Toundra à arbustes dressés",
    "10": "Toundra à arbustes prostrés",
}

# Numeric cl_age values are 20-year class midpoints (10 = 0-20, 30 = 21-40, ...).
VALID_AGE_CLASSES = frozenset({10, 30, 50, 70, 90, 110, 120, 130})
AGE_CLASS_PATTERN = re.compile(r"^[0-9]{2,3}$")
YEAR_PATTERN = re.compile(r"^[0-9]{4}$")

CURVE_GROUP_ORDER = (
    "spruce_fir",
    "pine",
    "deciduous",
    "larch",
    "conifer_mixed",
    "unmapped",
)
RATIO_GROUP_ORDER = (
    "spruce",
    "fir",
    "pine",
    "deciduous",
    "larch",
    "other_conifer",
)

NUMERIC_OUTPUT_COLUMNS = (
    "area_ha",
    "age_vri_years",
    "vmb_gross_9_1_m3ha",
    "vri_basis_m3ha",
    "curve_total_m3ha_at_age",
    "curve_basis_m3ha_at_age",
    "factor",
    "scaled_curve_basis_m3ha_at_age",
    "rotation_age_years",
    "curve_total_m3ha_at_rotation",
    "curve_basis_m3ha_at_rotation",
    "scaled_curve_basis_m3ha_at_rotation",
    "vri_basis_m3",
    "curve_basis_m3_at_age",
    "scaled_curve_basis_m3_at_age",
    "curve_basis_m3_at_rotation",
    "scaled_curve_basis_m3_at_rotation",
)


class PilotError(ValueError):
    """Raised when an input or intermediate state violates the pilot contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PilotError(message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_stratum_classifier() -> Any:
    spec = importlib.util.spec_from_file_location(
        "qc_stratum_classifier", STRATUM_CLASSIFIER_PATH
    )
    _require(spec is not None and spec.loader is not None, "stratum classifier is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@dataclass(frozen=True, slots=True)
class Curve:
    """One accepted QC curve on its raw 1..200 annual age grid."""

    uid: str
    group: str
    species: str
    bec: str
    target_cmai_age: float
    cmai_age: float
    chosen_volume: np.ndarray
    ratio_group: str
    ratio_group_source: str
    curve_types: frozenset[str]
    prior_basis: str


@dataclass(frozen=True, slots=True)
class Lookup:
    """Candidate curves keyed by the join hierarchy used for the pilot."""

    exact: Mapping[tuple[str, str, str], tuple[str, ...]]
    bec_group: Mapping[tuple[str, str], tuple[str, ...]]
    group: Mapping[str, tuple[str, ...]]
    group_province: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class BasisTable:
    """One loaded basis conversion and its interpolation curves.

    ``constant_ratio`` is set for a flat net/gross conversion such as the BFEC
    ``FCT_RED_*`` constant.  ``curve_is_net`` records whether the curve payload
    is already on the converted basis and must not be converted again.
    """

    source: str
    path: Path | None
    table: pd.DataFrame
    curves: Mapping[str, tuple[np.ndarray, np.ndarray]]
    summary: Mapping[str, Any]
    limitation: str
    constant_ratio: float | None = None
    curve_is_net: bool = False

    def ratio_for_volume(self, volume: float, group: str) -> float:
        """Return the basis ratio for one volume and group."""
        value = float(volume)
        _require(np.isfinite(value), f"basis volume must be finite, got {volume!r}")
        _require(value >= 0.0, f"basis volume must be non-negative, got {volume!r}")
        _require(group in self.curves, f"no basis ratio group {group!r}")
        if self.constant_ratio is not None:
            return self.constant_ratio
        x, y = self.curves[group]
        return float(np.interp(value, x, y))

    def vri_basis_volume(self, gross: float, group: str) -> tuple[float, float]:
        """Return ``(basis volume, applied ratio)`` for one VRI polygon."""
        ratio = self.ratio_for_volume(gross, group) if gross > 0.0 else 0.0
        return gross * ratio, ratio

    def curve_basis_volume(self, total: float, group: str) -> tuple[float, float]:
        """Return ``(basis volume, applied ratio)`` for one curve point."""
        if self.curve_is_net:
            return total, (1.0 if total > 0.0 else 0.0)
        ratio = self.ratio_for_volume(total, group) if total > 0.0 else 0.0
        return total * ratio, ratio


def _build_basis_curves(
    table: pd.DataFrame, *, zero_origin: bool
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Build monotone interpolation curves from a ratio-table CSV."""
    required = {
        "species_group",
        "volume_min_m3ha",
        "volume_max_m3ha",
        "ratio",
    }
    missing = required - set(table.columns)
    _require(not missing, f"basis table lacks columns {sorted(missing)}")
    _require(table["ratio"].notna().all(), "basis table has a missing ratio")
    _require(
        table["ratio"].between(0.0, 1.0).all(),
        "basis table ratio is outside 0..1",
    )
    _require(
        (table["volume_max_m3ha"] > table["volume_min_m3ha"]).all(),
        "basis table has an empty volume class",
    )
    curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for group, part in table.groupby("species_group"):
        ordered = part.sort_values("volume_min_m3ha")
        midpoints = (
            0.5
            * (ordered["volume_min_m3ha"] + ordered["volume_max_m3ha"])
        ).to_numpy(float)
        ratios = ordered["ratio"].to_numpy(float)
        _require(
            (np.diff(midpoints) > 0.0).all(),
            f"basis table volume classes overlap for {group!r}",
        )
        _require(
            (np.diff(ratios) >= -1e-12).all(),
            f"basis table ratio is not monotone for {group!r}",
        )
        if zero_origin:
            midpoints = np.concatenate(([0.0], midpoints))
            ratios = np.concatenate(([0.0], ratios))
        curves[str(group)] = (midpoints, ratios)
    _require(bool(curves), "basis table has no species groups")
    return curves


def _load_bfec_basis() -> BasisTable:
    """Build the flat BFEC net/gross conversion from ``FCT_RED_*``."""
    ratio = BFEC_NET_GROSS_RATIO
    table = pd.DataFrame(
        {
            "species_group": list(RATIO_GROUP_ORDER),
            "volume_min_m3ha": [0.0] * len(RATIO_GROUP_ORDER),
            "volume_max_m3ha": [0.0] * len(RATIO_GROUP_ORDER),
            "ratio": [ratio] * len(RATIO_GROUP_ORDER),
            "net_gross_ratio": [ratio] * len(RATIO_GROUP_ORDER),
            "grossup_factor": [BFEC_GROSSUP_FACTOR] * len(RATIO_GROUP_ORDER),
            "basis": ["bfec_net_to_gross_constant"] * len(RATIO_GROUP_ORDER),
            "vri_conversion": ["vmb_ha / 1.06383"] * len(RATIO_GROUP_ORDER),
            "curve_conversion": ["none (curve used as-is)"] * len(RATIO_GROUP_ORDER),
            "top_diameter_basis": ["undocumented"] * len(RATIO_GROUP_ORDER),
            "n_polygons": [0] * len(RATIO_GROUP_ORDER),
        }
    )
    curves = {
        str(group): (np.asarray([0.0, 1.0]), np.asarray([ratio, ratio]))
        for group in RATIO_GROUP_ORDER
    }
    groups = {
        str(group): {
            "cells": 1,
            "n_units": 1,
            "ratio_min": ratio,
            "ratio_median": ratio,
            "ratio_max": ratio,
        }
        for group in RATIO_GROUP_ORDER
    }
    summary = {
        "source": BFEC_CONSTANT_SOURCE,
        "basis_source": BASIS_SOURCE_BFEC,
        "proxy": False,
        "rows": len(table),
        "unit_label": "rules",
        "n_units_total": len(RATIO_GROUP_ORDER),
        "groups": groups,
        "limitation": BASIS_LIMITATION_BFEC,
        "validation": None,
        "constant_ratio": ratio,
        "grossup_factor": BFEC_GROSSUP_FACTOR,
        "derivation": "4% decay + 2% non-use net-to-gross constant; gross = net / 0.94",
        "curve_basis": "BFEC net merchantable managed/AAC (curve used as-is)",
        "top_diameter_basis": "undocumented",
        "bc_12_5_ratio_applied": False,
    }
    return BasisTable(
        source=BASIS_SOURCE_BFEC,
        path=None,
        table=table,
        curves=curves,
        summary=summary,
        limitation=BASIS_LIMITATION_BFEC,
        constant_ratio=ratio,
        curve_is_net=True,
    )


def load_basis(source: str, path: Path | None = None) -> BasisTable:
    """Load the BFEC, QC-derived, or BC proxy basis conversion."""
    _require(source in BASIS_CHOICES, f"unknown basis source {source!r}")
    if source == BASIS_SOURCE_BFEC:
        _require(path is None, "the BFEC basis is a constant; --ratio-table is not used")
        return _load_bfec_basis()
    if source == BASIS_SOURCE_QC:
        table_path = Path(path) if path is not None else QC_DERIVED_RATIO_PATH
        limitation = BASIS_LIMITATION_QC
        unit_label = "polygon-groups"
        zero_origin = False
    else:
        table_path = Path(path) if path is not None else RATIO_TABLE_PATH
        limitation = BASIS_LIMITATION_BC
        unit_label = "visits"
        zero_origin = True

    _require(table_path.is_file(), f"missing basis ratio table: {table_path}")
    table = pd.read_csv(table_path)
    curves = _build_basis_curves(table, zero_origin=zero_origin)
    _require(len(curves) == 6, "basis table does not cover six ratio groups")

    count_column = (
        "n_visits" if "n_visits" in table.columns else "n_polygons"
    )
    _require(
        count_column in table.columns,
        "basis table has neither n_visits nor n_polygons",
    )
    groups: dict[str, Any] = {}
    for group in RATIO_GROUP_ORDER:
        part = table.loc[table["species_group"] == group]
        if part.empty:
            continue
        groups[group] = {
            "cells": len(part),
            "n_units": int(part[count_column].fillna(0).sum()),
            "ratio_min": float(part["ratio"].min()),
            "ratio_median": float(part["ratio"].median()),
            "ratio_max": float(part["ratio"].max()),
        }
    _require(len(groups) == 6, "basis table does not cover six ratio groups")

    validation: dict[str, Any] | None = None
    if source == BASIS_SOURCE_QC:
        validation_path = QC_DERIVED_VALIDATION_PATH
        if validation_path.is_file():
            validation = json.loads(validation_path.read_text(encoding="utf-8"))

    summary = {
        "source": _display_path(table_path),
        "basis_source": source,
        "proxy": source == BASIS_SOURCE_BC,
        "rows": len(table),
        "unit_label": unit_label,
        "n_units_total": int(table[count_column].fillna(0).sum()),
        "groups": groups,
        "limitation": limitation,
        "validation": validation,
    }
    if source == BASIS_SOURCE_BC:
        summary["n_visits_total"] = summary["n_units_total"]
    return BasisTable(
        source=source,
        path=table_path,
        table=table,
        curves=curves,
        summary=summary,
        limitation=limitation,
    )


def load_curves(path: Path = CURVES_PATH) -> dict[str, np.ndarray]:
    """Load and validate the accepted 674 curve arrays."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    curves = payload.get("curves")
    _require(isinstance(curves, dict), f"{path} has no curves object")
    _require(
        len(curves) == EXPECTED_CURVES,
        f"{path} has {len(curves)} curves, expected {EXPECTED_CURVES}",
    )

    loaded: dict[str, np.ndarray] = {}
    for uid, record in curves.items():
        chosen = record.get("chosen_volume") if isinstance(record, dict) else None
        _require(
            isinstance(chosen, list) and len(chosen) == CURVE_POINTS,
            f"curve {uid}: chosen_volume is not a {CURVE_POINTS}-point list",
        )
        array = np.asarray(chosen, dtype=float)
        _require(array.shape == (CURVE_POINTS,), f"curve {uid}: bad array shape")
        _require(np.isfinite(array).all(), f"curve {uid}: non-finite volume")
        _require((array >= 0.0).all(), f"curve {uid}: negative volume")
        loaded[str(uid)] = array
    return loaded


def _ratio_group_for_species(species: str) -> tuple[str, str]:
    """Map an NFI/QC curve species code to the BC PSP ratio group."""
    text = str(species).strip().upper()
    _require(bool(text), "curve species is empty")
    if text == "CONIFEROUS":
        return "other_conifer", "proxy_group_token"
    if text == "BROADLEAF":
        return "deciduous", "proxy_group_token"
    try:
        return merchantable_group(text), "species_prefix"
    except MerchantableRatioError as error:
        raise PilotError(f"no BC PSP ratio group for curve species {species!r}") from error


def load_catalog(curves: Mapping[str, np.ndarray]) -> tuple[dict[str, Curve], pd.DataFrame]:
    """Merge metrics, prior targets, and curve-type support into one catalogue."""
    metrics = pd.read_csv(METRICS_PATH, dtype={"uid": str})
    prior = pd.read_csv(PRIOR_PATH, dtype={"uid": str})
    type_dist = pd.read_csv(TYPE_DIST_PATH, dtype={"type_eco": str})

    for frame, label in ((metrics, "metrics"), (prior, "prior")):
        _require(len(frame) == EXPECTED_CURVES, f"{label} is not {EXPECTED_CURVES} rows")
        _require(frame["uid"].nunique() == EXPECTED_CURVES, f"{label} UIDs are not unique")
    _require(set(metrics["uid"]) == set(prior["uid"]), "metrics/prior UIDs differ")
    _require(set(metrics["uid"]) == set(curves), "metrics/curve UIDs differ")
    _require(metrics["valid"].astype(bool).all(), "final metrics contains invalid curves")

    required_prior = {"uid", "species", "group", "bec", "prior_basis", "target_cmai_age_years"}
    missing = required_prior - set(prior.columns)
    _require(not missing, f"prior lacks columns {sorted(missing)}")
    _require(
        metrics.set_index("uid")["prior_basis"]
        .sort_index()
        .equals(prior.set_index("uid")["prior_basis"].sort_index()),
        "metrics/prior prior_basis differ",
    )

    supported = type_dist.loc[type_dist["pep_share"] >= MIN_PEP_SHARE]
    types_by_bec = (
        supported.groupby("dom_bio_name")["type_eco"]
        .agg(lambda values: frozenset(str(value) for value in values))
        .to_dict()
    )

    merged = metrics.merge(
        prior[
            [
                "uid",
                "species",
                "group",
                "bec",
                "prior_basis",
                "target_cmai_age_years",
            ]
        ],
        on="uid",
        how="left",
        validate="one_to_one",
        suffixes=("", "_prior"),
    )
    _require(len(merged) == EXPECTED_CURVES, "catalogue merge changed the row count")
    _require(merged["species"].notna().all(), "catalogue has a missing species")

    catalog: dict[str, Curve] = {}
    rows: list[dict[str, Any]] = []
    for row in merged.itertuples(index=False):
        uid = str(row.uid)
        ratio_group, ratio_source = _ratio_group_for_species(row.species)
        bec = "" if pd.isna(row.bec) else str(row.bec)
        curve_types = frozenset(types_by_bec.get(bec, frozenset())) if bec else frozenset()
        curve = Curve(
            uid=uid,
            group=str(row.group),
            species=str(row.species),
            bec=bec,
            target_cmai_age=float(row.target_cmai_age_years),
            cmai_age=float(row.cmai_age_years),
            chosen_volume=curves[uid],
            ratio_group=ratio_group,
            ratio_group_source=ratio_source,
            curve_types=curve_types,
            prior_basis=str(row.prior_basis),
        )
        catalog[uid] = curve
        rows.append(
            {
                "uid": uid,
                "group": curve.group,
                "species": curve.species,
                "bec": curve.bec,
                "target_cmai_age_years": curve.target_cmai_age,
                "cmai_age_years": curve.cmai_age,
                "ratio_group": curve.ratio_group,
                "ratio_group_source": curve.ratio_group_source,
                "prior_basis": str(row.prior_basis),
                "curve_type_count": len(curve.curve_types),
            }
        )
    _require(len(catalog) == EXPECTED_CURVES, "catalogue is not 674 curves")
    return catalog, pd.DataFrame(rows)


def build_lookup(catalog: Mapping[str, Curve]) -> Lookup:
    """Build the exact -> BEC+group -> group -> group-province hierarchy."""
    exact: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    bec_group: dict[tuple[str, str], list[str]] = defaultdict(list)
    group: dict[str, list[str]] = defaultdict(list)
    group_province: dict[str, list[str]] = defaultdict(list)

    for curve in catalog.values():
        group[curve.group].append(curve.uid)
        if curve.prior_basis == "group_province":
            group_province[curve.group].append(curve.uid)
        if curve.bec:
            bec_group[(curve.group, curve.bec)].append(curve.uid)
            for type_eco in curve.curve_types:
                exact[(curve.group, curve.bec, type_eco)].append(curve.uid)

    def freeze(values: Mapping[Any, list[str]]) -> dict[Any, tuple[str, ...]]:
        return {key: tuple(sorted(uids, key=int)) for key, uids in values.items()}

    lookup = Lookup(
        exact=freeze(exact),
        bec_group=freeze(bec_group),
        group=freeze(group),
        group_province=freeze(group_province),
    )
    _require(len(lookup.group) > 0, "curve lookup has no species groups")
    _require(len(lookup.exact) > 0, "curve lookup has no exact type keys")
    return lookup


def _classify_group(classifier: Any, gr_ess: Any, type_couv: Any) -> str:
    """Classify the 21M species group, with an explicit cover-type fallback."""
    text = "" if pd.isna(gr_ess) else str(gr_ess).strip()
    if text:
        group = str(classifier.classify_label(text))
        if group != "unmapped":
            return group
    cover = "" if pd.isna(type_couv) else str(type_couv).strip().upper()
    return {"F": "deciduous", "M": "conifer_mixed", "R": "spruce_fir"}.get(
        cover, "unmapped"
    )


def _bec_from_dom_bio(value: Any) -> str:
    if pd.isna(value):
        return ""
    return DOM_BIO_TO_BEC.get(str(value).strip(), "")


def _age_from_fields(cl_age: Any, an_origine: Any) -> tuple[float, str]:
    """Return the VRI age and its documented source."""
    if not pd.isna(cl_age):
        text = str(cl_age).strip()
        if AGE_CLASS_PATTERN.fullmatch(text):
            age_class = int(text)
            if age_class in VALID_AGE_CLASSES:
                return float(age_class), "cl_age_midpoint"
    if not pd.isna(an_origine):
        text = str(an_origine).strip()
        if YEAR_PATTERN.fullmatch(text):
            year = int(text)
            if 1900 <= year <= STOCKING_YEAR:
                age = float(STOCKING_YEAR - year)
                if 1.0 <= age <= 200.0:
                    return age, "an_origine_2023"
    return 0.0, "missing"


def _ensure_gpkg(gpkg: Path, zip_path: Path) -> Path:
    if gpkg.is_file():
        return gpkg
    _require(zip_path.is_file(), f"missing 21M GeoPackage archive: {zip_path}")
    gpkg.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        members = [name for name in archive.namelist() if name.endswith(".gpkg")]
        _require(len(members) == 1, f"{zip_path} must contain one GeoPackage")
        archive.extract(members[0], gpkg.parent)
        extracted = gpkg.parent / members[0]
        if extracted != gpkg:
            extracted.replace(gpkg)
    return gpkg


def _require_table_columns(
    connection: sqlite3.Connection, table: str, columns: Iterable[str]
) -> None:
    present = {row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')}
    missing = set(columns) - present
    _require(not missing, f"{table} lacks columns {sorted(missing)}")


def load_ieqm(gpkg: Path) -> pd.DataFrame:
    """Read the attribute tables needed by the pilot; geometry is not used.

    The ``etage_ori`` join selects one row per polygon: the polygon's
    dominant storey ``pee_ori.et_domi`` when present, otherwise the maximum
    ``densite`` storey.  Ties are broken by null-last ``densite`` descending,
    ``etage``, and ``fid``.  ``etage_source`` records
    ``exact_dominant_storey``, ``max_densite_fallback``, or ``missing``.
    ``st_ha`` comes from the ``cat_co_cmp = 'TOT'`` dendro row.
    """
    _require(gpkg.is_file(), f"missing 21M GeoPackage: {gpkg}")
    connection = sqlite3.connect(gpkg)
    try:
        _require_table_columns(
            connection,
            "pee_ori",
            (
                "geocode",
                "cl_age",
                "an_origine",
                "origine",
                "type_couv",
                "gr_ess",
                "type_eco",
                "superficie",
                "et_domi",
            ),
        )
        _require_table_columns(
            connection,
            "dendro_pee_tiges_ori",
            ("geocode", "cat_co_cmp", "vmb_ha", "st_ha"),
        )
        _require_table_columns(
            connection,
            "classi_eco_pee_ori",
            ("geocode", "dom_bio"),
        )
        _require_table_columns(
            connection,
            "etage_ori",
            ("fid", "geocode", "etage", "densite"),
        )

        polygon_count = connection.execute("SELECT COUNT(*) FROM pee_ori").fetchone()[0]
        unique_geocode = connection.execute(
            "SELECT COUNT(DISTINCT geocode) FROM pee_ori"
        ).fetchone()[0]
        _require(polygon_count == unique_geocode, "pee_ori geocode is not unique")

        frame = pd.read_sql_query(
            """
            WITH etage_ranked AS (
                SELECT
                    e.geocode,
                    e.etage,
                    e.densite,
                    e.fid,
                    CASE
                        WHEN e.etage = p.et_domi
                        THEN 'exact_dominant_storey'
                        ELSE 'max_densite_fallback'
                    END AS etage_source,
                    ROW_NUMBER() OVER (
                        PARTITION BY e.geocode
                        ORDER BY
                            CASE WHEN e.etage = p.et_domi THEN 0 ELSE 1 END,
                            CASE WHEN e.densite IS NULL THEN 1 ELSE 0 END,
                            e.densite DESC,
                            e.etage,
                            e.fid
                    ) AS rn
                FROM etage_ori AS e
                JOIN pee_ori AS p ON p.geocode = e.geocode
            )
            SELECT
                p.geocode,
                p.cl_age,
                p.an_origine,
                p.origine,
                p.type_couv,
                p.gr_ess,
                p.type_eco,
                p.superficie,
                p.et_domi,
                d.vmb_ha,
                d.st_ha,
                e.etage,
                e.densite,
                COALESCE(e.etage_source, 'missing') AS etage_source,
                c.dom_bio
            FROM pee_ori AS p
            LEFT JOIN dendro_pee_tiges_ori AS d
                ON p.geocode = d.geocode AND d.cat_co_cmp = 'TOT'
            LEFT JOIN etage_ranked AS e
                ON e.geocode = p.geocode AND e.rn = 1
            LEFT JOIN classi_eco_pee_ori AS c
                ON p.geocode = c.geocode
            """,
            connection,
        )
        dhp_check = pd.read_sql_query(
            """
            SELECT
                geocode,
                SUM(vmb_ha) AS dhp_total_m3ha,
                SUM(CASE WHEN CAST(cl_dhp AS INTEGER) >= 12 THEN vmb_ha ELSE 0 END)
                    AS dhp_above_12_5_m3ha
            FROM dendro_pee_tiges_dhp_ori
            GROUP BY geocode
            """,
            connection,
        )
    except sqlite3.Error as error:
        raise PilotError(f"cannot read {gpkg}: {error}") from error
    finally:
        connection.close()

    _require(len(frame) == polygon_count, "IEQM join changed the polygon row count")
    _require(not frame["geocode"].duplicated().any(), "IEQM join duplicated a polygon")
    _require(frame["superficie"].notna().all(), "IEQM polygon area is missing")
    _require((frame["superficie"] >= 0.0).all(), "IEQM polygon area is negative")
    _require(len(dhp_check) <= len(frame), "DBH check has more polygons than the sample")

    frame = frame.merge(dhp_check, on="geocode", how="left", validate="one_to_one")
    return frame


def _candidate_count_summary(lookup: Lookup) -> dict[str, int]:
    counts = [len(uids) for uids in lookup.exact.values()]
    counts.extend(len(uids) for uids in lookup.bec_group.values())
    counts.extend(len(uids) for uids in lookup.group.values())
    return {
        "exact_keys": len(lookup.exact),
        "bec_group_keys": len(lookup.bec_group),
        "group_keys": len(lookup.group),
        "group_province_keys": len(lookup.group_province),
        "max_candidates_exact": int(max((len(v) for v in lookup.exact.values()), default=0)),
        "max_candidates_bec_group": int(
            max((len(v) for v in lookup.bec_group.values()), default=0)
        ),
        "max_candidates_group": int(max((len(v) for v in lookup.group.values()), default=0)),
        "candidate_arrays": len(counts),
    }


def _select_curve(
    candidates: Sequence[str], age: float, catalog: Mapping[str, Curve]
) -> tuple[Curve, int, int]:
    """Select the closest target age with the estate-join tie-break."""
    best: Curve | None = None
    best_key: tuple[int, int, int] | None = None
    for uid in candidates:
        curve = catalog[uid]
        distance = round(abs(curve.target_cmai_age - age) * 1_000_000)
        key = (distance, round(abs(curve.cmai_age - age) * 1_000_000), int(uid))
        if best_key is None or key < best_key:
            best_key = key
            best = curve
    _require(best is not None and best_key is not None, "empty candidate list")
    minimum = best_key[0]
    ties = 0
    for uid in candidates:
        curve = catalog[uid]
        distance = round(abs(curve.target_cmai_age - age) * 1_000_000)
        if distance == minimum:
            ties += 1
    return best, len(candidates), ties


def assign_curves(
    frame: pd.DataFrame,
    catalog: Mapping[str, Curve],
    lookup: Lookup,
    classifier: Any,
) -> pd.DataFrame:
    """Assign one curve per polygon using BEC, group, type, and age."""
    work = frame.copy()
    work["group"] = [
        _classify_group(classifier, gr_ess, cover)
        for gr_ess, cover in zip(work["gr_ess"], work["type_couv"], strict=True)
    ]
    work["bec"] = work["dom_bio"].map(_bec_from_dom_bio)
    ages = [_age_from_fields(cl_age, an_origine) for cl_age, an_origine in zip(
        work["cl_age"], work["an_origine"], strict=True
    )]
    work["age_vri_years"] = [age for age, _ in ages]
    work["age_source"] = [source for _, source in ages]

    assigned_uid: list[str] = []
    match_level: list[str] = []
    candidate_count: list[int] = []
    ambiguity_count: list[int] = []
    target_age: list[float] = []
    for row in work.itertuples(index=False):
        if row.vmb_ha is None or pd.isna(row.vmb_ha) or float(row.vmb_ha) <= 0.0:
            assigned_uid.append("")
            match_level.append("no_volume")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue
        if row.age_source == "missing":
            assigned_uid.append("")
            match_level.append("no_age")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue
        if row.group == "unmapped":
            assigned_uid.append("")
            match_level.append("group_unmapped")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue
        if not row.bec:
            assigned_uid.append("")
            match_level.append("bec_unmapped")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue
        if pd.isna(row.type_eco):
            assigned_uid.append("")
            match_level.append("type_missing")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue

        exact_key = (row.group, row.bec, str(row.type_eco))
        bec_group_key = (row.group, row.bec)
        if exact_key in lookup.exact:
            candidates = lookup.exact[exact_key]
            level = "exact_bec_group_type"
        elif bec_group_key in lookup.bec_group:
            candidates = lookup.bec_group[bec_group_key]
            level = "bec_group"
        elif row.group in lookup.group:
            candidates = lookup.group[row.group]
            level = "group"
        elif row.group in lookup.group_province:
            candidates = lookup.group_province[row.group]
            level = "group_province"
        else:
            assigned_uid.append("")
            match_level.append("no_curve_candidate")
            candidate_count.append(0)
            ambiguity_count.append(0)
            target_age.append(0.0)
            continue

        curve, n_candidates, n_ties = _select_curve(
            candidates, float(row.age_vri_years), catalog
        )
        assigned_uid.append(curve.uid)
        match_level.append(level)
        candidate_count.append(n_candidates)
        ambiguity_count.append(n_ties)
        target_age.append(curve.target_cmai_age)

    work["assigned_qc_uid"] = assigned_uid
    work["match_level"] = match_level
    work["match_candidate_count"] = candidate_count
    work["ambiguity_count"] = ambiguity_count
    work["target_cmai_age_years"] = target_age
    return work


def rotation_age(curve: Curve) -> int:
    """Integer age of maximum MAI on the chosen curve, capped 40-200."""
    ages = np.arange(1, CURVE_POINTS + 1, dtype=float)
    mai = curve.chosen_volume / ages
    if not np.isfinite(mai).all() or not (mai > 0.0).any():
        return int(min(ROTATION_MAX, max(ROTATION_MIN, round(curve.cmai_age))))
    age = int(np.argmax(mai)) + 1
    return int(min(ROTATION_MAX, max(ROTATION_MIN, age)))


def convert_and_score(
    frame: pd.DataFrame,
    catalog: Mapping[str, Curve],
    basis: BasisTable,
) -> pd.DataFrame:
    """Apply the selected 12.5 cm basis conversion and bounded stand factor."""
    work = frame.copy()
    rotations = {uid: rotation_age(curve) for uid, curve in catalog.items()}
    ages = np.arange(1, CURVE_POINTS + 1, dtype=float)

    vri_net_m3ha: list[float] = []
    ratio_vri: list[float] = []
    curve_total_at_age: list[float] = []
    curve_net_at_age: list[float] = []
    ratio_curve: list[float] = []
    factor: list[float] = []
    factor_status: list[str] = []
    scaled_curve_net_at_age: list[float] = []
    curve_total_at_rotation: list[float] = []
    curve_net_at_rotation: list[float] = []
    scaled_curve_net_at_rotation: list[float] = []

    for row in work.itertuples(index=False):
        uid = str(row.assigned_qc_uid)
        if not uid:
            vri_net_m3ha.append(0.0)
            ratio_vri.append(0.0)
            curve_total_at_age.append(0.0)
            curve_net_at_age.append(0.0)
            ratio_curve.append(0.0)
            factor.append(0.0)
            factor_status.append("no_curve")
            scaled_curve_net_at_age.append(0.0)
            curve_total_at_rotation.append(0.0)
            curve_net_at_rotation.append(0.0)
            scaled_curve_net_at_rotation.append(0.0)
            continue

        curve = catalog[uid]
        gross = float(row.vmb_ha)
        age = float(row.age_vri_years)
        if age < 1.0 or age > CURVE_POINTS:
            vri_net_m3ha.append(0.0)
            ratio_vri.append(0.0)
            curve_total_at_age.append(0.0)
            curve_net_at_age.append(0.0)
            ratio_curve.append(0.0)
            factor.append(0.0)
            factor_status.append("age_out_of_range")
            scaled_curve_net_at_age.append(0.0)
            curve_total_at_rotation.append(0.0)
            curve_net_at_rotation.append(0.0)
            scaled_curve_net_at_rotation.append(0.0)
            continue

        basis_observed, ratio_observed = basis.vri_basis_volume(
            gross, curve.ratio_group
        )
        total_at_age = float(np.interp(age, ages, curve.chosen_volume))
        basis_at_age, ratio_curve_value = basis.curve_basis_volume(
            total_at_age, curve.ratio_group
        )

        if basis_at_age <= 0.0 or basis_observed <= 0.0:
            factor_value = 0.0
            status = "vri_zero" if basis_observed <= 0.0 else "curve_zero"
        else:
            factor_value = float(
                np.clip(basis_observed / basis_at_age, 0.0, FACTOR_CAP)
            )
            status = "ok" if factor_value < FACTOR_CAP else "capped_at_10"

        rotation = rotations[uid]
        total_at_rotation = float(np.interp(rotation, ages, curve.chosen_volume))
        basis_at_rotation, _ = basis.curve_basis_volume(
            total_at_rotation, curve.ratio_group
        )

        vri_net_m3ha.append(basis_observed)
        ratio_vri.append(ratio_observed)
        curve_total_at_age.append(total_at_age)
        curve_net_at_age.append(basis_at_age)
        ratio_curve.append(ratio_curve_value)
        factor.append(factor_value)
        factor_status.append(status)
        scaled_curve_net_at_age.append(basis_at_age * factor_value)
        curve_total_at_rotation.append(total_at_rotation)
        curve_net_at_rotation.append(basis_at_rotation)
        scaled_curve_net_at_rotation.append(basis_at_rotation * factor_value)

    work["ratio_vri"] = ratio_vri
    work["vri_basis_m3ha"] = vri_net_m3ha
    work["curve_total_m3ha_at_age"] = curve_total_at_age
    work["ratio_curve"] = ratio_curve
    work["curve_basis_m3ha_at_age"] = curve_net_at_age
    work["factor"] = factor
    work["factor_status"] = factor_status
    work["scaled_curve_basis_m3ha_at_age"] = scaled_curve_net_at_age
    work["rotation_age_years"] = work["assigned_qc_uid"].map(rotations).fillna(0).astype(int)
    work["curve_total_m3ha_at_rotation"] = curve_total_at_rotation
    work["curve_basis_m3ha_at_rotation"] = curve_net_at_rotation
    work["scaled_curve_basis_m3ha_at_rotation"] = scaled_curve_net_at_rotation
    return work


def finalize_output(
    frame: pd.DataFrame,
    catalog: Mapping[str, Curve],
    raw_curve_hash_before: str,
    raw_curve_hash_after: str,
) -> pd.DataFrame:
    """Add flags, m3 volumes, and a NaN-free numeric surface."""
    work = frame.copy()
    work["area_ha"] = work["superficie"].astype(float)
    work["vmb_gross_9_1_m3ha"] = work["vmb_ha"].fillna(0.0).astype(float)
    work["has_volume"] = work["vmb_gross_9_1_m3ha"] > 0.0
    work["eligible"] = work["assigned_qc_uid"].astype(str).ne("") & (work["factor"] > 0.0)
    work["vri_basis_m3"] = work["vri_basis_m3ha"] * work["area_ha"]
    work["curve_basis_m3_at_age"] = (
        work["curve_basis_m3ha_at_age"] * work["area_ha"]
    )
    work["scaled_curve_basis_m3_at_age"] = (
        work["scaled_curve_basis_m3ha_at_age"] * work["area_ha"]
    )
    work["curve_basis_m3_at_rotation"] = (
        work["curve_basis_m3ha_at_rotation"] * work["area_ha"]
    )
    work["scaled_curve_basis_m3_at_rotation"] = (
        work["scaled_curve_basis_m3ha_at_rotation"] * work["area_ha"]
    )

    for column in NUMERIC_OUTPUT_COLUMNS:
        work[column] = pd.to_numeric(work[column], errors="coerce").fillna(0.0)
    for column in ("dhp_total_m3ha", "dhp_above_12_5_m3ha"):
        work[column] = pd.to_numeric(work[column], errors="coerce").fillna(0.0)
    for column in ("type_eco", "cl_age", "an_origine", "origine"):
        work[column] = work[column].fillna("").astype(str)

    work["curve_species"] = work["assigned_qc_uid"].map(
        lambda uid: catalog[str(uid)].species if str(uid) in catalog else ""
    )
    work["ratio_group"] = work["assigned_qc_uid"].map(
        lambda uid: catalog[str(uid)].ratio_group if str(uid) in catalog else ""
    )
    work["ratio_group_source"] = work["assigned_qc_uid"].map(
        lambda uid: catalog[str(uid)].ratio_group_source if str(uid) in catalog else ""
    )
    work["curve_cmai_age_years"] = work["assigned_qc_uid"].map(
        lambda uid: catalog[str(uid)].cmai_age if str(uid) in catalog else 0.0
    )
    work["curve_group"] = work["assigned_qc_uid"].map(
        lambda uid: catalog[str(uid)].group if str(uid) in catalog else ""
    )
    work["factor"] = work["factor"].clip(lower=0.0, upper=FACTOR_CAP)
    work["factor_status"] = work["factor_status"].fillna("no_curve")
    work["match_level"] = work["match_level"].fillna("no_curve")

    keep = [
        "geocode",
        "area_ha",
        "group",
        "bec",
        "type_eco",
        "cl_age",
        "an_origine",
        "origine",
        "dhp_total_m3ha",
        "dhp_above_12_5_m3ha",
        "age_source",
        "age_vri_years",
        "has_volume",
        "eligible",
        "vmb_gross_9_1_m3ha",
        "vri_basis_m3ha",
        "vri_basis_m3",
        "assigned_qc_uid",
        "match_level",
        "match_candidate_count",
        "ambiguity_count",
        "curve_group",
        "curve_species",
        "ratio_group",
        "ratio_group_source",
        "target_cmai_age_years",
        "curve_cmai_age_years",
        "ratio_vri",
        "curve_total_m3ha_at_age",
        "ratio_curve",
        "curve_basis_m3ha_at_age",
        "factor",
        "factor_status",
        "scaled_curve_basis_m3ha_at_age",
        "rotation_age_years",
        "curve_total_m3ha_at_rotation",
        "curve_basis_m3ha_at_rotation",
        "scaled_curve_basis_m3ha_at_rotation",
        "curve_basis_m3_at_age",
        "scaled_curve_basis_m3_at_age",
        "curve_basis_m3_at_rotation",
        "scaled_curve_basis_m3_at_rotation",
        "raw_curve_hash_before",
        "raw_curve_hash_after",
    ]
    work["raw_curve_hash_before"] = raw_curve_hash_before
    work["raw_curve_hash_after"] = raw_curve_hash_after
    return work[keep]


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Area-weighted quantile on finite non-negative weights."""
    finite = np.isfinite(values) & np.isfinite(weights) & (weights > 0.0)
    if not finite.any():
        return 0.0
    values = values[finite]
    weights = weights[finite]
    order = np.argsort(values)
    values = values[order]
    weights = weights[order]
    cumulative = np.cumsum(weights) / weights.sum()
    return float(np.interp(q, cumulative, values))


def _factor_stats(values: np.ndarray, weights: np.ndarray) -> dict[str, float | int]:
    finite = np.isfinite(values)
    values = values[finite]
    weights = weights[finite]
    if values.size == 0:
        return {
            "n": 0,
            "area_ha": 0.0,
            "min": 0.0,
            "p10": 0.0,
            "median": 0.0,
            "mean": 0.0,
            "p90": 0.0,
            "max": 0.0,
            "share_gt_2": 0.0,
            "share_gt_3": 0.0,
            "share_at_cap": 0.0,
        }
    return {
        "n": int(values.size),
        "area_ha": float(weights.sum()),
        "min": float(values.min()),
        "p10": weighted_quantile(values, weights, 0.10),
        "median": weighted_quantile(values, weights, 0.50),
        "mean": float(np.average(values, weights=weights)),
        "p90": weighted_quantile(values, weights, 0.90),
        "max": float(values.max()),
        "share_gt_2": float(weights[values > 2.0].sum() / weights.sum()),
        "share_gt_3": float(weights[values > 3.0].sum() / weights.sum()),
        "share_at_cap": float(
            weights[values >= FACTOR_CAP - 1e-12].sum() / weights.sum()
        ),
    }


def _group_table(
    frame: pd.DataFrame, group_column: str, order: Sequence[str] | None = None
) -> list[dict[str, Any]]:
    eligible = frame.loc[frame["eligible"]].copy()
    rows: list[dict[str, Any]] = []
    groups = list(order) if order is not None else sorted(eligible[group_column].unique())
    for group in groups:
        part = eligible.loc[eligible[group_column] == group]
        if part.empty:
            continue
        stats = _factor_stats(
            part["factor"].to_numpy(float), part["area_ha"].to_numpy(float)
        )
        stats["group"] = str(group)
        stats["gross_m3ha_median"] = float(part["vmb_gross_9_1_m3ha"].median())
        stats["vri_basis_m3ha_median"] = float(part["vri_basis_m3ha"].median())
        stats["curve_basis_m3ha_median"] = float(
            part["curve_basis_m3ha_at_age"].median()
        )
        rows.append(stats)
    return rows


def _volume_summary(frame: pd.DataFrame) -> dict[str, float]:
    eligible = frame.loc[frame["eligible"]]
    area = float(eligible["area_ha"].sum())
    vri = float(eligible["vri_basis_m3"].sum())
    curve_age = float(eligible["curve_basis_m3_at_age"].sum())
    scaled_age = float(eligible["scaled_curve_basis_m3_at_age"].sum())
    curve_rotation = float(eligible["curve_basis_m3_at_rotation"].sum())
    scaled_rotation = float(eligible["scaled_curve_basis_m3_at_rotation"].sum())
    return {
        "eligible_area_ha": area,
        "vri_basis_m3": vri,
        "curve_basis_m3_at_age": curve_age,
        "scaled_curve_basis_m3_at_age": scaled_age,
        "curve_basis_m3_at_rotation": curve_rotation,
        "scaled_curve_basis_m3_at_rotation": scaled_rotation,
        "change_m3_at_age": scaled_age - curve_age,
        "change_m3_at_rotation": scaled_rotation - curve_rotation,
        "scaled_over_vri_at_age": scaled_age / vri if vri > 0.0 else 0.0,
        "scaled_over_vri_at_rotation": scaled_rotation / vri if vri > 0.0 else 0.0,
        "unscaled_over_vri_at_age": curve_age / vri if vri > 0.0 else 0.0,
        "unscaled_over_vri_at_rotation": curve_rotation / vri if vri > 0.0 else 0.0,
        "scaled_over_unscaled_at_age": scaled_age / curve_age if curve_age > 0.0 else 0.0,
        "scaled_over_unscaled_at_rotation": (
            scaled_rotation / curve_rotation if curve_rotation > 0.0 else 0.0
        ),
    }


def _decorate_ratio_table(basis: BasisTable) -> pd.DataFrame:
    """Add the active basis metadata to a copy of the source table."""
    table = basis.table.copy()
    table["volume_mid_m3ha"] = 0.5 * (
        table["volume_min_m3ha"] + table["volume_max_m3ha"]
    )
    table["basis_source"] = basis.source
    table["proxy"] = basis.source == BASIS_SOURCE_BC
    return table


def _ratio_table_output(table: pd.DataFrame, catalog_frame: pd.DataFrame) -> pd.DataFrame:
    mapped = (
        catalog_frame.groupby("ratio_group")
        .agg(
            mapped_curve_count=("uid", "size"),
            mapped_curve_groups=("group", lambda values: ";".join(sorted(set(values)))),
        )
        .reset_index()
        .rename(columns={"ratio_group": "species_group"})
    )
    output = table.merge(mapped, on="species_group", how="left")
    output["mapped_curve_count"] = output["mapped_curve_count"].fillna(0).astype(int)
    output["mapped_curve_groups"] = output["mapped_curve_groups"].fillna("")
    return output


def _dbh_threshold_check(frame: pd.DataFrame) -> dict[str, Any]:
    valid = frame.loc[
        frame["dhp_total_m3ha"].notna()
        & (frame["dhp_total_m3ha"] > 0.0)
        & frame["dhp_above_12_5_m3ha"].notna()
    ]
    if valid.empty:
        return {"n": 0, "median": 0.0, "p10": 0.0, "p90": 0.0}
    ratio = valid["dhp_above_12_5_m3ha"] / valid["dhp_total_m3ha"]
    return {
        "n": len(valid),
        "median": float(ratio.median()),
        "p10": float(ratio.quantile(0.10)),
        "p90": float(ratio.quantile(0.90)),
        "purpose": (
            "Gross DBH class 012+ (approximately 12.5 cm) / all classes from "
            "the IEQM DBH-class table. This is not a net 12.5 cm top "
            "conversion and is not used in the factor."
        ),
    }


def build_summary(
    frame: pd.DataFrame,
    catalog_frame: pd.DataFrame,
    lookup: Lookup,
    ratio_summary: dict[str, Any],
    dbh_check: dict[str, Any],
    curve_hash_before: str,
    curve_hash_after: str,
) -> dict[str, Any]:
    total_polygons = len(frame)
    total_area = float(frame["area_ha"].sum())
    volume = frame.loc[frame["has_volume"]]
    eligible = frame.loc[frame["eligible"]]
    no_factor = frame.loc[~frame["eligible"]]

    level_counts = (
        frame.loc[frame["eligible"]]
        .groupby("match_level")
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
        .to_dict("records")
    )
    reason_counts = (
        no_factor.groupby("match_level")
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
        .to_dict("records")
    )
    age_source_counts = (
        frame.groupby("age_source")
        .agg(polygons=("geocode", "size"), area_ha=("area_ha", "sum"))
        .reset_index()
        .to_dict("records")
    )
    factor_stats = _factor_stats(
        eligible["factor"].to_numpy(float), eligible["area_ha"].to_numpy(float)
    )
    factor_stats_unweighted = {
        key: value
        for key, value in _factor_stats(
            eligible["factor"].to_numpy(float), np.ones(len(eligible))
        ).items()
    }
    volume_summary = _volume_summary(frame)

    verification = {
        "curve_count": len(catalog_frame),
        "curve_arrays_sha256_before": curve_hash_before,
        "curve_arrays_sha256_after": curve_hash_after,
        "curve_arrays_unchanged": curve_hash_before == curve_hash_after,
        "row_count": total_polygons,
        "eligible_polygons": len(eligible),
        "factor_min": float(eligible["factor"].min()) if len(eligible) else 0.0,
        "factor_max": float(eligible["factor"].max()) if len(eligible) else 0.0,
        "factor_within_0_10": bool(
            len(eligible) == 0
            or (
                eligible["factor"].between(0.0, FACTOR_CAP).all()
                and np.isfinite(eligible["factor"]).all()
            )
        ),
        "no_nan_factor": bool(np.isfinite(eligible["factor"]).all()),
        "no_nan_numeric_output": bool(
            frame.loc[:, NUMERIC_OUTPUT_COLUMNS].notna().all().all()
        ),
        "no_nan_output": bool(frame.notna().all().all()),
        "area_input_ha": total_area,
        "area_output_ha": float(frame["area_ha"].sum()),
        "area_delta_ha": float(frame["area_ha"].sum() - total_area),
        "gross_volume_input_m3": float(
            (volume["vmb_gross_9_1_m3ha"] * volume["area_ha"]).sum()
        ),
        "gross_volume_output_m3": float(
            (frame["vmb_gross_9_1_m3ha"] * frame["area_ha"]).sum()
        ),
        "vri_basis_volume_m3": float(frame["vri_basis_m3"].sum()),
        "assigned_uids_in_catalog": bool(
            frame.loc[frame["assigned_qc_uid"].astype(str).ne(""), "assigned_qc_uid"]
            .astype(str)
            .isin(catalog_frame["uid"])
            .all()
        ),
        "scaled_le_cap_at_age": bool(
            (
                frame["scaled_curve_basis_m3ha_at_age"]
                <= FACTOR_CAP * frame["curve_basis_m3ha_at_age"] + 1e-9
            ).all()
        ),
        "scaled_le_cap_at_rotation": bool(
            (
                frame["scaled_curve_basis_m3ha_at_rotation"]
                <= FACTOR_CAP * frame["curve_basis_m3ha_at_rotation"] + 1e-9
            ).all()
        ),
        "all_674_curves_in_catalog": len(catalog_frame) == EXPECTED_CURVES,
    }
    _require(verification["curve_arrays_unchanged"], "raw curve arrays changed")
    _require(verification["factor_within_0_10"], "factor is outside 0-10")
    _require(verification["no_nan_numeric_output"], "numeric output contains NaN")
    _require(verification["no_nan_output"], "output contains NaN")
    _require(abs(verification["area_delta_ha"]) < 1e-6, "area does not reconcile")
    _require(
        abs(
            verification["gross_volume_input_m3"]
            - verification["gross_volume_output_m3"]
        )
        < 1e-6,
        "gross VRI volume does not reconcile",
    )

    basis_source = str(ratio_summary["basis_source"])
    basis_limitation = str(ratio_summary["limitation"])
    contract = (
        "factor = clip(VRI_basis / curve_basis_at_vri_age, 0, 10); "
        "scaled_volume = curve_volume * factor"
    )
    basis_fields: dict[str, Any] = {
        "vri_gross_field": "dendro_pee_tiges_ori.vmb_ha (cat_co_cmp='TOT')",
        "vri_gross_top_diameter_cm": 9.1,
        "vri_gross_before_defect": True,
        "bc_12_5_ratio_applied": False,
    }
    if basis_source == BASIS_SOURCE_BFEC:
        contract += (
            "; VRI_net = vmb_ha / 1.06383; the curve is treated as BFEC net "
            "merchantable and used as-is"
        )
        basis_fields.update(
            {
                "vri_net_conversion": "vmb_ha / 1.06383",
                "net_gross_ratio": BFEC_NET_GROSS_RATIO,
                "grossup_factor": BFEC_GROSSUP_FACTOR,
                "grossup_derivation": (
                    "4% decay + 2% non-use; gross = net / 0.94"
                ),
                "curve_basis": "BFEC net merchantable managed/AAC (used as-is)",
                "curve_top_diameter_cm": None,
                "curve_top_diameter_status": "undocumented",
                "top_diameter_conversion_applied": False,
                "claimed_net_12_5_cm": False,
                "curve_payload_flag": (
                    "The 674-curve payload is PEP total volume for the local "
                    "curves and BFEC merchantable prior for 156 curves; the "
                    "46 curves selected by this sample are all local PEP "
                    "total-volume curves (bfec_merchantable_prior=false)."
                ),
            }
        )
    elif basis_source == BASIS_SOURCE_QC:
        contract += (
            "; the 12.5 cm basis is the QC-derived gross DBH-threshold share"
        )
        basis_fields.update(
            {
                "vri_basis_conversion": "gross 12.5 cm DBH-threshold share",
                "curve_basis": "curve total volume x same gross DBH-threshold share",
                "curve_top_diameter_cm": None,
                "curve_top_diameter_status": "gross DBH threshold only",
                "top_diameter_conversion_applied": False,
                "claimed_net_12_5_cm": False,
            }
        )
    else:
        contract += (
            "; the 12.5 cm basis is the BC PSP 12.5/7.5 proxy ratio"
        )
        basis_fields.update(
            {
                "vri_basis_conversion": "BC PSP 12.5/7.5 proxy ratio",
                "curve_basis": "curve total volume x same BC PSP proxy ratio",
                "curve_top_diameter_cm": 12.5,
                "curve_top_diameter_status": "BC PSP proxy basis",
                "top_diameter_conversion_applied": True,
                "claimed_net_12_5_cm": True,
            }
        )
    return {
        "artifact": "p9_2_qc_pilot_v2",
        "generated_utc": datetime.now(UTC).isoformat(),
        "basis_source": basis_source,
        "basis_limitation": basis_limitation,
        "basis": basis_fields,
        "contract": contract,
        "age_basis": (
            "cl_age 20-year class midpoint; otherwise 2023 - an_origine when "
            "the origin year is valid. Both are recorded in age_source."
        ),
        "sample": {
            "polygons": total_polygons,
            "area_ha": total_area,
            "volume_polygons": len(volume),
            "volume_area_ha": float(volume["area_ha"].sum()),
            "eligible_polygons": len(eligible),
            "eligible_area_ha": float(eligible["area_ha"].sum()),
            "zero_area_polygons": int((frame["area_ha"] <= 0.0).sum()),
            "zero_area_ha": float(frame.loc[frame["area_ha"] <= 0.0, "area_ha"].sum()),
            "eligible_area_share_of_total": float(eligible["area_ha"].sum() / total_area),
            "eligible_area_share_of_volume_area": float(
                eligible["area_ha"].sum() / volume["area_ha"].sum()
            ),
            "no_factor_polygons": len(no_factor),
            "no_factor_area_ha": float(no_factor["area_ha"].sum()),
            "gross_volume_all_m3": float(
                (volume["vmb_gross_9_1_m3ha"] * volume["area_ha"]).sum()
            ),
            "gross_volume_eligible_m3": float(
                (eligible["vmb_gross_9_1_m3ha"] * eligible["area_ha"]).sum()
            ),
        },
        "join": {
            "hierarchy": [
                "exact_bec_group_type",
                "bec_group",
                "group",
                "group_province",
                "no_curve_candidate",
            ],
            "levels": level_counts,
            "no_source_reasons": reason_counts,
            "candidate_summary": _candidate_count_summary(lookup),
            "selected_curve_count": int(
                frame.loc[frame["eligible"], "assigned_qc_uid"].nunique()
            ),
            "age_sources": age_source_counts,
            "candidate_count_median": float(
                eligible["match_candidate_count"].median()
            )
            if len(eligible)
            else 0.0,
            "ambiguity_count_median": float(eligible["ambiguity_count"].median())
            if len(eligible)
            else 0.0,
        },
        "ratio": ratio_summary,
        "ratio_validation": {
            "active": {
                "source": ratio_summary["source"],
                "basis_source": basis_source,
                "proxy": bool(ratio_summary["proxy"]),
                "unit_label": ratio_summary["unit_label"],
                "n_units_total": ratio_summary["n_units_total"],
                "groups": ratio_summary["groups"],
            },
            "qc_derived": ratio_summary.get("validation"),
            "qc_dbh_threshold_check": dbh_check,
            "bfec_net_gross": (
                {
                    "constant_ratio": ratio_summary.get("constant_ratio"),
                    "grossup_factor": ratio_summary.get("grossup_factor"),
                    "derivation": ratio_summary.get("derivation"),
                    "curve_basis": ratio_summary.get("curve_basis"),
                    "top_diameter_basis": ratio_summary.get(
                        "top_diameter_basis"
                    ),
                    "bc_12_5_ratio_applied": False,
                }
                if basis_source == BASIS_SOURCE_BFEC
                else None
            ),
        },
        "factor": {
            "area_weighted": factor_stats,
            "unweighted": factor_stats_unweighted,
            "status_counts": (
                eligible["factor_status"].value_counts().sort_index().to_dict()
            ),
            "by_group": _group_table(frame, "group", CURVE_GROUP_ORDER),
            "by_bec": _group_table(frame, "bec"),
            "by_age_source": _group_table(frame, "age_source"),
            "by_ratio_group": _group_table(frame, "ratio_group", RATIO_GROUP_ORDER),
        },
        "volume_m3": volume_summary,
        "verification": verification,
    }


def write_panels(
    frame: pd.DataFrame, output_path: Path, basis_source: str
) -> None:
    """Write the four-panel pilot diagnostic figure."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    eligible = frame.loc[frame["eligible"]].copy()
    ink = "#1f2933"
    muted = "#6b7280"
    grid = "#d9d4cc"
    background = "#fbfaf7"
    accent = "#c8553d"
    blue = "#1d3557"
    teal = "#2a9d8f"

    figure, axes = plt.subplots(2, 2, figsize=(13.5, 9.0), facecolor=background)
    figure.subplots_adjust(hspace=0.32, wspace=0.24, left=0.08, right=0.97, top=0.92)

    ax = axes[0, 0]
    values = eligible["factor"].to_numpy(float)
    weights = eligible["area_ha"].to_numpy(float)
    bins = np.linspace(0.0, FACTOR_CAP, 41)
    ax.hist(values, bins=bins, weights=weights, color=blue, alpha=0.85, edgecolor="white")
    median = weighted_quantile(values, weights, 0.50)
    ax.axvline(median, color=accent, linewidth=2, label=f"area median {median:.2f}")
    ax.axvline(2.0, color=muted, linewidth=1, linestyle="--", label="factor 2")
    ax.axvline(3.0, color=muted, linewidth=1, linestyle=":", label="factor 3")
    ax.set_xlabel("stand factor")
    ax.set_ylabel("area (ha)")
    ax.set_title("A. Factor distribution", loc="left", color=ink, fontweight="bold")
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="y", color=grid, linewidth=0.7, alpha=0.6)
    ax.set_axisbelow(True)

    ax = axes[0, 1]
    sample = eligible.sample(min(len(eligible), 25_000), random_state=20261206)
    ax.scatter(
        sample["age_vri_years"],
        sample["factor"],
        s=3,
        alpha=0.18,
        color=blue,
        linewidths=0,
    )
    age_bins = np.arange(0, 141, 10)
    medians = []
    centers = []
    for low in age_bins:
        part = eligible.loc[
            (eligible["age_vri_years"] >= low)
            & (eligible["age_vri_years"] < low + 10)
        ]
        if len(part) >= 30:
            centers.append(low + 5)
            medians.append(weighted_quantile(
                part["factor"].to_numpy(float), part["area_ha"].to_numpy(float), 0.50
            ))
    ax.plot(centers, medians, color=accent, linewidth=2, marker="o", markersize=3)
    ax.set_xlabel("VRI age (years)")
    ax.set_ylabel("stand factor")
    ax.set_title("B. Factor by VRI age", loc="left", color=ink, fontweight="bold")
    ax.grid(color=grid, linewidth=0.7, alpha=0.6)
    ax.set_axisbelow(True)

    ax = axes[1, 0]
    groups = [
        group
        for group in CURVE_GROUP_ORDER
        if group in set(eligible["group"]) and group != "unmapped"
    ]
    p50 = []
    p90 = []
    areas = []
    for group in groups:
        part = eligible.loc[eligible["group"] == group]
        weights = part["area_ha"].to_numpy(float)
        p50.append(weighted_quantile(part["factor"].to_numpy(float), weights, 0.50))
        p90.append(weighted_quantile(part["factor"].to_numpy(float), weights, 0.90))
        areas.append(float(weights.sum()))
    x = np.arange(len(groups))
    ax.bar(x, p50, color=teal, alpha=0.85, label="area median")
    ax.plot(x, p90, color=accent, linestyle="none", marker="D", markersize=5, label="area p90")
    ax.set_xticks(x, [group.replace("_", "\n") for group in groups])
    ax.set_ylabel("stand factor")
    ax.set_title("C. Factor by species group", loc="left", color=ink, fontweight="bold")
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis="y", color=grid, linewidth=0.7, alpha=0.6)
    ax.set_axisbelow(True)

    ax = axes[1, 1]
    vri = eligible["vri_basis_m3"].sum() / 1e6
    unscaled_age = eligible["curve_basis_m3_at_age"].sum() / 1e6
    scaled_age = eligible["scaled_curve_basis_m3_at_age"].sum() / 1e6
    unscaled_rot = eligible["curve_basis_m3_at_rotation"].sum() / 1e6
    scaled_rot = eligible["scaled_curve_basis_m3_at_rotation"].sum() / 1e6
    labels = ["VRI\nbasis", "curve @VRI\nunscaled", "curve @VRI\nscaled",
              "curve @rot.\nunscaled", "curve @rot.\nscaled"]
    values = [vri, unscaled_age, scaled_age, unscaled_rot, scaled_rot]
    colors = [muted, blue, teal, blue, teal]
    ax.bar(labels, values, color=colors, alpha=0.9)
    for index, value in enumerate(values):
        ax.text(index, value, f"{value:,.1f}", ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("volume (Mm³)")
    ax.set_title("D. Merchantable volume comparison", loc="left", color=ink, fontweight="bold")
    ax.tick_params(axis="x", labelsize=8)
    ax.grid(axis="y", color=grid, linewidth=0.7, alpha=0.6)
    ax.set_axisbelow(True)

    if basis_source == BASIS_SOURCE_BFEC:
        basis_label = "BFEC net/gross constant (top diameter undocumented)"
    elif basis_source == BASIS_SOURCE_QC:
        basis_label = "QC-derived gross 12.5 cm DBH threshold"
    else:
        basis_label = "BC PSP 12.5/7.5 proxy"
    figure.suptitle(
        f"P9.2 QC basis-conversion pilot | gross 9.1 cm to {basis_label}",
        x=0.08,
        ha="left",
        fontsize=14,
        color=ink,
        fontweight="bold",
    )
    figure.text(
        0.08,
        0.945,
        "QC 21M IEQM sample | final 674 QC curves | "
        f"basis_source={basis_source}",
        ha="left",
        fontsize=9,
        color=muted,
    )
    figure.savefig(output_path, dpi=170, facecolor=background)
    plt.close(figure)


def _fmt(value: float, digits: int = 2) -> str:
    return f"{value:,.{digits}f}"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def write_report(summary: dict[str, Any], output_path: Path) -> None:
    sample = summary["sample"]
    factor = summary["factor"]["area_weighted"]
    volume = summary["volume_m3"]
    ratio = summary["ratio"]
    verification = summary["verification"]
    basis_source = summary["basis_source"]
    is_bfec = basis_source == BASIS_SOURCE_BFEC
    is_qc = basis_source == BASIS_SOURCE_QC
    qc_validation = summary["ratio_validation"].get("qc_derived") or {}
    comparisons = summary.get("comparisons") or []
    unit_label = str(ratio.get("unit_label", "units"))
    n_units_total = int(ratio.get("n_units_total", 0))
    dbh_check = summary["ratio_validation"]["qc_dbh_threshold_check"]

    group_rows = [
        [
            row["group"],
            f"{row['n']:,}",
            _fmt(row["area_ha"], 1),
            _fmt(row["median"]),
            _fmt(row["p90"]),
            f"{100 * row['share_gt_2']:.1f}%",
            f"{100 * row['share_gt_3']:.1f}%",
            f"{100 * row['share_at_cap']:.1f}%",
        ]
        for row in summary["factor"]["by_group"]
    ]
    bec_rows = [
        [
            row["group"],
            f"{row['n']:,}",
            _fmt(row["area_ha"], 1),
            _fmt(row["median"]),
            _fmt(row["p90"]),
            f"{100 * row['share_gt_2']:.1f}%",
        ]
        for row in summary["factor"]["by_bec"]
    ]
    ratio_rows = [
        [
            group,
            f"{values['cells']}",
            f"{values['n_units']:,}",
            _fmt(values["ratio_median"], 3),
            f"{_fmt(values['ratio_min'], 3)}-{_fmt(values['ratio_max'], 3)}",
        ]
        for group, values in ratio["groups"].items()
    ]
    level_rows = [
        [
            row["match_level"],
            f"{row['polygons']:,}",
            _fmt(row["area_ha"], 1),
        ]
        for row in summary["join"]["levels"]
    ]
    reason_rows = [
        [
            row["match_level"],
            f"{row['polygons']:,}",
            _fmt(row["area_ha"], 1),
        ]
        for row in summary["join"]["no_source_reasons"]
    ]

    if is_bfec:
        basis_scope = (
            "The pilot uses the BFEC net/gross conversion. `vmb_ha` is gross "
            "merchantable 9.1 cm; BFEC `.con` files fix "
            "`FCT_RED_* = 1.06383` (4% decay + 2% non-use; "
            "`gross = net / 0.94`), so `VRI_net = vmb_ha / 1.06383`. The "
            "curve is treated as BFEC net merchantable managed/AAC and used "
            "as-is. No BC 12.5/7.5 ratio is applied on this path."
        )
        basis_search = (
            "**Basis flags.**\n\n"
            "- **Top diameter is undocumented.** The BFEC net top diameter "
            "is not documented in the repository evidence; the VRI gross is "
            "9.1 cm. The 6% is a net/gross constant, not a top-diameter "
            "conversion. This basis must not be described as net 12.5 cm.\n"
            "- **Curve payload mismatch.** The 674-curve payload is "
            "documented as PEP total volume for the local curves and BFEC "
            "merchantable prior for 156 curves. The 46 curves selected by "
            "this 21M sample are all local PEP total-volume curves "
            "(`bfec_merchantable_prior=false`), so the factor compares VRI "
            "net merchantable with curve total volume. Treat this run as a "
            "basis diagnostic, not an accepted calibration.\n"
            "- **BC ratio dropped.** The BC PSP "
            "`VHA_DWB_LIV(12.5)/VHA_WSV_LIV(7.5)` ratio is not applicable to "
            "QC and is not used on this path; it is retained only as the BC "
            "comparison run."
        )
        conversion_text = (
            "`VRI_net = vmb_ha / 1.06383`; the curve `chosen_volume` at the "
            "VRI age is treated as BFEC net merchantable, so no curve "
            "conversion is applied. The factor is "
            "`clip(VRI_net / curve_net_at_age, 0, 10)`."
        )
        ratio_caption = "BFEC net/gross constant (`FCT_RED_* = 1.06383`)"
        volume_basis_text = (
            "All volumes use the BFEC net/gross basis: the VRI side is gross "
            "9.1 cm divided by 1.06383; the curve side is BFEC net "
            "merchantable used as-is."
        )
        caveats = """1. **Top-diameter basis is unknown.** The BFEC net top
   diameter is not documented. The VRI gross is 9.1 cm and the 6% is a
   net/gross constant, not a top conversion. This run must not be called a
   net 12.5 cm basis.
2. **Curve payload is PEP total volume for this sample.** The 674-curve
   payload is PEP total volume for the local curves and BFEC merchantable
   prior for 156 curves; all 46 curves selected here are local PEP
   total-volume curves. The factor therefore compares VRI net merchantable
   with curve total volume and is a basis-mismatch diagnostic.
3. **One feuillet only.** The 21M sample is ~1.75 Mha, not the ~63 Mha
   provincial product. Counts and volumes are pilot evidence, not a QC total.
4. **Age is a class midpoint or origin year.** `cl_age` is a 20-year class;
   irregular stands without a numeric class or origin year are excluded.
5. **Partial-cut and residual stands.** `origine` values such as `CPR` may
   describe a treatment year while `vmb_ha` includes residual volume; the VRI
   age and the volume may not describe the same cohort. This is reported, not
   corrected.
6. **Curve assignment is an attribute join.** It uses BEC, species group,
   type_ecologique, and age; it does not use a polygon-level BFEC crosswalk or
   a spatial join.
7. **`conifer_mixed` ratio mapping.** The 15 `conifer_mixed` curves use the
   `other_conifer` ratio group; this is a mapping assumption."""
        blocker = (
            "**Blocker for P9.3:** the BFEC net/gross run is a basis "
            "diagnostic. The BFEC top diameter is undocumented, and the "
            "selected QC curve payload is PEP total volume, not BFEC net "
            "merchantable. Review both basis gaps before any province-wide "
            "scaling. No BC P4 payload, WS4, chain v5.1, OSeCAN, or `data` "
            "submodule change was made."
        )
    elif is_qc:
        basis_scope = (
            "The pilot uses a QC-derived gross 12.5 cm DBH-threshold ratio from "
            "the IEQM tree table. The tree table supplies exact DBH (`dhpq`), "
            "species (`co_cmp`), stems per hectare (`tige_ha`), and gross "
            "merchantable volume (`vmb_tige` / `vmb_ha`). The "
            "`cat_co_cmp = 'ESS'` rows decompose the `TOT` volume by species "
            "without double counting. `vmb_ha = vmb_tige * tige_ha / 1000`; "
            "the cell ratio sums `vmb_ha * superficie`, equivalent to summing "
            "`vmb_tige * tige_ha * superficie / 1000` by DBH threshold."
        )
        basis_search = (
            "**Basis search.** A QC tree-level ratio is available, but it is "
            "gross, not net:\n\n"
            "- `dendro_pee_tiges_ori.vmb_ha` is documented as gross "
            "merchantable volume (live commercial stems, DBH >= 9.1 cm, bark "
            "included, before defect); the tree table has no defect/net volume "
            "field.\n"
            "- The derived ratio is the share of gross 9.1+ volume held by "
            "trees with DBH >= 12.5 cm, by species group and volume class. It "
            "removes stems below 12.5 cm DBH but does not remove tops, bark, "
            "decay, waste, or breakage.\n"
            "- The BC PSP VHA_DWB_LIV(12.5)/VHA_WSV_LIV(7.5) table is retained "
            "as the comparison run; it is a net 7.5->12.5 basis conversion and "
            "is not the same physical quantity as the QC DBH-threshold share."
        )
        conversion_text = (
            "`vmb_ha` gross 9.1 cm is converted to the QC gross 12.5 cm "
            "DBH-threshold basis with the derived species-group/volume-class "
            "ratio. The curve `chosen_volume` at the VRI age is converted with "
            "the same QC table at the curve volume class. The factor is "
            "`clip(VRI_basis / curve_basis_at_age, 0, 10)`."
        )
        ratio_caption = "QC-derived gross 12.5 cm DBH-threshold ratio"
        volume_basis_text = (
            "All volumes use the QC-derived gross 12.5 cm DBH-threshold basis."
        )
        caveats = """1. **Gross threshold, not a net 12.5 cm conversion.**
   `vmb_ha` is gross merchantable volume. The derived ratio removes stems
   below 12.5 cm DBH but does not deduct tops, bark, decay, waste, or
   breakage. It must not be described as a net merchantable 12.5 cm basis.
   A true net conversion still needs a defect/net field or a documented
   top-diameter/defect model.
2. **Low-support cells are carried forward.** A cell with fewer than
   `30` polygons carries forward the nearest lower supported volume class;
   empty high-volume classes carry forward the last supported class. The
   `support` column in the QC ratio table records every case.
3. **One feuillet only.** The 21M sample is ~1.75 Mha, not the ~63 Mha
   provincial product. Counts and volumes are pilot evidence, not a QC total.
4. **Age is a class midpoint or origin year.** `cl_age` is a 20-year class;
   irregular stands without a numeric class or origin year are excluded.
5. **Partial-cut and residual stands.** `origine` values such as `CPR` may
   describe a treatment year while `vmb_ha` includes residual volume; the VRI
   age and the volume may not describe the same cohort. This is reported, not
   corrected.
6. **Curve assignment is an attribute join.** It uses BEC, species group,
   type_ecologique, and age; it does not use a polygon-level BFEC crosswalk or
   a spatial join.
7. **`conifer_mixed` ratio mapping.** The 15 `conifer_mixed` curves use the
   `other_conifer` QC group; this is a mapping assumption, not a measured
   mixed-conifer ratio."""
        blocker = (
            "**Blocker for P9.3:** the method pilot can continue, but the "
            "QC-derived ratio is gross and must be reviewed before any "
            "province-wide scaling. A net 12.5 cm basis still requires a "
            "defect/net field or a documented top-diameter/defect conversion. "
            "No BC P4 payload, WS4, chain v5.1, OSeCAN, or `data` submodule "
            "change was made."
        )
    else:
        basis_scope = (
            "The pilot uses the BC PSP VHA_DWB_LIV(12.5)/VHA_WSV_LIV(7.5) "
            "observed ratio as a flagged proxy because `vmb_ha` is gross 9.1 "
            "cm and the QC tree table has no net 12.5 cm field."
        )
        basis_search = (
            "**Basis search.** The repository evidence was checked for a "
            "QC-derived net 12.5 cm basis:\n\n"
            "- IEQM `dendro_pee_tiges_ori.vmb_ha` is documented as gross "
            "merchantable volume; the archived schema and readme do not define "
            "a net 12.5 cm field.\n"
            "- PEP `dendro_arbres.vmb_tige` and `vmb_ha` are present but null "
            "for all tree rows; PEP has no populated net or 12.5 cm volume "
            "field.\n"
            "- BFEC `.yld` curves are net but the archived evidence does not "
            "document a 12.5 cm top-diameter basis.\n"
            "- The BC PSP table is therefore used as `bc_psp_proxy` in this "
            "comparison run."
        )
        conversion_text = (
            "`vmb_ha` gross 9.1 cm is converted with the BC PSP ratio "
            "interpolated by ratio group and volume class. The curve "
            "`chosen_volume` at the VRI age is converted with the same ratio "
            "table at the curve volume class. The factor is "
            "`clip(VRI_basis / curve_basis_at_age, 0, 10)`."
        )
        ratio_caption = "BC PSP proxy (not QC-derived)"
        volume_basis_text = "All volumes use the BC PSP proxy conversion."
        caveats = """1. **Basis proxy, not a QC observation.** `vmb_ha` is gross
   9.1 cm; the conversion uses the BC PSP 12.5/7.5 ratio table. The proxy
   must be replaced by a reviewed basis before any province-wide claim.
2. **One feuillet only.** The 21M sample is ~1.75 Mha, not the ~63 Mha
   provincial product. Counts and volumes are pilot evidence, not a QC total.
3. **Age is a class midpoint or origin year.** `cl_age` is a 20-year class;
   irregular stands without a numeric class or origin year are excluded.
4. **Partial-cut and residual stands.** `origine` values such as `CPR` may
   describe a treatment year while `vmb_ha` includes residual volume; the VRI
   age and the volume may not describe the same cohort. This is reported, not
   corrected.
5. **Curve assignment is an attribute join.** It uses BEC, species group,
   type_ecologique, and age; it does not use a polygon-level BFEC crosswalk or
   a spatial join.
6. **`conifer_mixed` ratio mapping.** The 15 `conifer_mixed` curves use the
   `other_conifer` BC PSP group as a proxy; this is a mapping assumption, not
   a measured mixed-conifer ratio."""
        blocker = (
            "**Blocker for P9.3:** none for continuing the method pilot, but "
            "the QC basis proxy must be reviewed and either accepted as a "
            "national conversion rule or replaced with a QC-derived ratio "
            "before scaling. No BC P4 payload, WS4, chain v5.1, OSeCAN, or "
            "`data` submodule change was made."
        )

    qc_group_rows: list[list[Any]] = []
    if qc_validation:
        for group, values in qc_validation["groups"].items():
            qc_group_rows.append(
                [
                    group,
                    f"{values['cells_observed']}/{values['cells']}",
                    f"{values['n_polygon_group_rows']:,}",
                    f"{values['n_tree_records']:,}",
                    _fmt(values["pooled_ratio"], 4),
                    _fmt(values["bc_proxy_converted_ratio"], 4),
                    f"{values['ratio_delta_vs_bc']:+.4f}",
                ]
            )

    qc_distribution_rows: list[list[Any]] = []
    if qc_validation:
        for group, values in qc_validation["groups"].items():
            distribution = values["polygon_ratio_area_weighted"]
            cells = values["cell_ratio_observed"]
            qc_distribution_rows.append(
                [
                    group,
                    f"{cells['min']:.3f}/{cells['median']:.3f}/{cells['max']:.3f}",
                    f"{distribution['p10']:.3f}/{distribution['median']:.3f}/{distribution['p90']:.3f}",
                ]
            )

    qc_summary_text = ""
    if qc_validation:
        cells = qc_validation["cells"]
        comparison_values = qc_validation["comparison_to_bc_proxy"]
        qc_summary_text = f"""The QC table is `{ratio['source']}`:
**{cells['total']}** group/volume cells
(**{cells['observed']}** observed, **{cells['low_support']}** low-support
carried forward, **{cells['empty']}** empty carried forward), covering
**{cells['n_polygon_group_rows']:,}** polygon-group observations and
**{cells['n_tree_records']:,}** ESS tree records. The all-species pooled QC
ratio is **{comparison_values['all_species_pooled_ratio']:.4f}**; a BC proxy
conversion applied at the same group-specific volumes would be
**{comparison_values['all_species_bc_proxy_converted_ratio']:.4f}**
(delta **{comparison_values['all_species_ratio_delta_vs_bc']:+.4f}**). The
difference is expected because the QC ratio is a gross DBH-threshold share,
while the BC proxy is a net 7.5->12.5 basis conversion. These pooled ratios
are table-level checks at group-specific volumes; the pilot applies the ratio
at total stand volume, so the applied VRI volume difference is smaller (see
section 4A).

**QC ratio by group and BC proxy comparison:**

{_table(
    ["group", "cells observed/total", "polygon-group rows", "trees",
     "pooled QC ratio", "BC proxy expected", "delta"],
    qc_group_rows,
)}

**QC ratio distribution:**

{_table(
    ["group", "observed cell min/median/max", "polygon area-weighted p10/median/p90"],
    qc_distribution_rows,
)}

The full table with cell counts, volumes, support flags, and the BC proxy
comparison is `qc_derived_12_5_ratio.csv`."""
    elif is_bfec:
        qc_summary_text = (
            "The BFEC conversion is a single net/gross constant, not a "
            "volume-class table: **1.06383** gross-up (net/gross "
            f"**{BFEC_NET_GROSS_RATIO:.4f}**) applied to every ratio group, "
            "with **no** curve-side conversion. The 6% is 4% decay plus 2% "
            "non-use; it is not a top-diameter conversion."
        )
    else:
        qc_summary_text = (
            f"The BC PSP validation sample is **{n_units_total:,}** visits "
            f"across **{ratio['rows']}** group/volume cells."
        )

    comparison_blocks: list[str] = []
    for index, comparison in enumerate(comparisons):
        ref_factor = comparison["factor"]["reference"]
        act_factor = comparison["factor"]["active"]
        ref_volume = comparison["volume"]["reference"]
        act_volume = comparison["volume"]["active"]
        section = chr(ord("A") + index)
        ref_label = comparison["reference_label"]
        act_label = comparison["active_label"]
        note = comparison["note"]
        comparison_blocks.append(
            f"""## 4{section}. Comparison to the {ref_label} run

Reference run: `{comparison['reference_summary']}`. The sample, curve
assignment, and coverage are identical; only the basis conversion changes.

| metric | {ref_label} | {act_label} | delta |
| --- | ---: | ---: | ---: |
| factor median | {_fmt(ref_factor['median'], 3)} | {_fmt(act_factor['median'], 3)} | {act_factor['median'] - ref_factor['median']:+.3f} |
| factor mean | {_fmt(ref_factor['mean'], 3)} | {_fmt(act_factor['mean'], 3)} | {act_factor['mean'] - ref_factor['mean']:+.3f} |
| factor p90 | {_fmt(ref_factor['p90'], 3)} | {_fmt(act_factor['p90'], 3)} | {act_factor['p90'] - ref_factor['p90']:+.3f} |
| share > 2 | {100 * ref_factor['share_gt_2']:.1f}% | {100 * act_factor['share_gt_2']:.1f}% | {100 * (act_factor['share_gt_2'] - ref_factor['share_gt_2']):+.1f} pp |
| share > 3 | {100 * ref_factor['share_gt_3']:.1f}% | {100 * act_factor['share_gt_3']:.1f}% | {100 * (act_factor['share_gt_3'] - ref_factor['share_gt_3']):+.1f} pp |
| share at 10 cap | {100 * ref_factor['share_at_cap']:.1f}% | {100 * act_factor['share_at_cap']:.1f}% | {100 * (act_factor['share_at_cap'] - ref_factor['share_at_cap']):+.1f} pp |

| volume (Mm3) | {ref_label} | {act_label} | delta |
| --- | ---: | ---: | ---: |
| VRI basis | {_fmt(ref_volume['vri_basis_m3'] / 1e6, 3)} | {_fmt(act_volume['vri_basis_m3'] / 1e6, 3)} | {_fmt((act_volume['vri_basis_m3'] - ref_volume['vri_basis_m3']) / 1e6, 3)} |
| curve @VRI age, unscaled | {_fmt(ref_volume['curve_basis_m3_at_age'] / 1e6, 3)} | {_fmt(act_volume['curve_basis_m3_at_age'] / 1e6, 3)} | {_fmt((act_volume['curve_basis_m3_at_age'] - ref_volume['curve_basis_m3_at_age']) / 1e6, 3)} |
| curve @VRI age, scaled | {_fmt(ref_volume['scaled_curve_basis_m3_at_age'] / 1e6, 3)} | {_fmt(act_volume['scaled_curve_basis_m3_at_age'] / 1e6, 3)} | {_fmt((act_volume['scaled_curve_basis_m3_at_age'] - ref_volume['scaled_curve_basis_m3_at_age']) / 1e6, 3)} |
| curve @rotation, unscaled | {_fmt(ref_volume['curve_basis_m3_at_rotation'] / 1e6, 3)} | {_fmt(act_volume['curve_basis_m3_at_rotation'] / 1e6, 3)} | {_fmt((act_volume['curve_basis_m3_at_rotation'] - ref_volume['curve_basis_m3_at_rotation']) / 1e6, 3)} |
| curve @rotation, scaled | {_fmt(ref_volume['scaled_curve_basis_m3_at_rotation'] / 1e6, 3)} | {_fmt(act_volume['scaled_curve_basis_m3_at_rotation'] / 1e6, 3)} | {_fmt((act_volume['scaled_curve_basis_m3_at_rotation'] - ref_volume['scaled_curve_basis_m3_at_rotation']) / 1e6, 3)} |
| scaled/VRI at age | {ref_volume['scaled_over_vri_at_age']:.3f} | {act_volume['scaled_over_vri_at_age']:.3f} | {act_volume['scaled_over_vri_at_age'] - ref_volume['scaled_over_vri_at_age']:+.3f} |
| scaled/VRI at rotation | {ref_volume['scaled_over_vri_at_rotation']:.3f} | {act_volume['scaled_over_vri_at_rotation']:.3f} | {act_volume['scaled_over_vri_at_rotation'] - ref_volume['scaled_over_vri_at_rotation']:+.3f} |

{note}"""
        )
    comparison_text = "\n\n".join(comparison_blocks)

    output_dir = _display_path(output_path.parent)
    artifacts = [
        f"- `{output_dir}/qc_pilot_join.parquet` - one row per 21M polygon.",
        f"- `{output_dir}/qc_pilot_summary.json` - counts, factor tables,",
        "  volume table, verification.",
        f"- `{output_dir}/qc_ratio_table.csv` - active basis conversion by",
        "  species group and the mapping to QC curve groups.",
        f"- `{output_dir}/qc_pilot_panels.png` - factor and volume",
        "  diagnostics.",
        "- `notes/reports/p9.2-qc-pilot.md` - committed summary copy.",
        "- `workflows/national/vri_calibration/qc_pilot.py` - implementation.",
    ]
    if is_bfec:
        artifacts.extend(
            [
                "- `notes/reports/p9.2-qc-ratio-table.csv` - committed BFEC",
                "  net/gross constant table with the top-diameter flag.",
                "- `tmp/qc_yield/p9_qc_pilot/qc_pilot_summary.json` - gross-QC",
                "  comparison run.",
                "- `tmp/qc_yield/p9_qc_pilot_proxy/qc_pilot_summary.json` -",
                "  BC PSP proxy comparison run.",
            ]
        )
    elif is_qc:
        artifacts.extend(
            [
                f"- `{output_dir}/qc_derived_12_5_ratio.csv` -",
                "  QC-derived ratio table with cell counts, volumes, support",
                "  flags, and BC proxy comparison.",
                f"- `{output_dir}/qc_derived_12_5_validation.json` -",
                "  derivation validation and ratio distribution.",
                "- `notes/reports/p9.2-qc-ratio-table.csv` - committed QC ratio",
                "  table.",
                "- `notes/reports/p9.2-qc-ratio-validation.json` - committed",
                "  derivation validation.",
                "- `workflows/national/vri_calibration/qc_tree_ratio.py` -",
                "  derivation implementation.",
            ]
        )

    basis_fields = summary["basis"]
    if is_bfec:
        vri_volume_label = "VRI net (gross / 1.06383)"
        curve_volume_label = "curve BFEC net"
    elif is_qc:
        vri_volume_label = "VRI gross 12.5 cm DBH threshold"
        curve_volume_label = "curve gross 12.5 cm DBH threshold"
    else:
        vri_volume_label = "VRI net 12.5 proxy"
        curve_volume_label = "curve net 12.5 proxy"

    basis_rows: list[list[Any]] = [
        ["VRI gross field", basis_fields["vri_gross_field"]],
        ["VRI gross top diameter (cm)", basis_fields["vri_gross_top_diameter_cm"]],
        ["VRI gross before defect", basis_fields["vri_gross_before_defect"]],
    ]
    if is_bfec:
        basis_rows.extend(
            [
                ["VRI net conversion", basis_fields["vri_net_conversion"]],
                ["Net/gross ratio", f"{basis_fields['net_gross_ratio']:.6f}"],
                ["Gross-up factor", f"{basis_fields['grossup_factor']:.5f}"],
                ["Gross-up derivation", basis_fields["grossup_derivation"]],
                ["Curve basis", basis_fields["curve_basis"]],
                [
                    "Curve top diameter (cm)",
                    "undocumented"
                    if basis_fields["curve_top_diameter_cm"] is None
                    else basis_fields["curve_top_diameter_cm"],
                ],
                ["Top-diameter conversion applied", "no"],
                ["BC 12.5/7.5 ratio applied", "no"],
                ["Claimed net 12.5 cm", "no"],
                ["Curve payload flag", basis_fields["curve_payload_flag"]],
            ]
        )
    else:
        basis_rows.extend(
            [
                ["VRI basis conversion", basis_fields["vri_basis_conversion"]],
                ["Curve basis", basis_fields["curve_basis"]],
                [
                    "Curve top diameter (cm)",
                    basis_fields["curve_top_diameter_cm"]
                    if basis_fields["curve_top_diameter_cm"] is not None
                    else "not established",
                ],
                ["Top-diameter conversion applied",
                 "yes" if basis_fields["top_diameter_conversion_applied"] else "no"],
                ["BC 12.5/7.5 ratio applied",
                 "yes" if basis_fields["bc_12_5_ratio_applied"] else "no"],
                ["Claimed net 12.5 cm",
                 "yes" if basis_fields["claimed_net_12_5_cm"] else "no"],
            ]
        )

    report = f"""# P9.2 QC basis-conversion pilot (Option 1)

**Status.** Local review only. This is a one-feuillet IEQM sample pilot, not a
province-wide QC product, not a public claim, and not a replacement for the P4
BC layer. Raw QC curve arrays are unchanged.

**Decision.** P9.1 was reviewed and accepted on 2026-12-06. Option 1
(documented, non-province-specific basis conversion) was approved with QC as
the first pilot jurisdiction.

**Basis source.** `{basis_source}`. {summary['basis_limitation']}

## 1. Inputs and scope

- QC 21M IEQM sample:
  `data/raw/qc_inventory/2023-ieqm-eighth/per_feuillet_sample/PRODUITS_IEQM_21M_GPKG.zip`.
  The pilot reads the attribute tables; geometry is not used.
- `dendro_pee_tiges_ori.vmb_ha` (`cat_co_cmp = 'TOT'`): gross merchantable
  volume, live commercial stems DBH >= 9.1 cm, bark included, before defect.
- `pee_ori.cl_age`: 20-year age-class midpoint (10, 30, 50, 70, 90, 110, 120,
  130); `an_origine` to 2023 is used only when no numeric class exists.
- `classi_eco_pee_ori.dom_bio` mapped to the curve BEC names.
- `pee_ori.gr_ess` classified with the accepted QC stratum classifier, with a
  cover-type fallback (`F`/`M`/`R`).
- Final 674 QC curves: `tmp/qc_yield/qc_tail_closure/curves.json` and
  `metrics.csv`; targets/type support:
  `tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv` and
  `tmp/qc_yield/manual_decode/type_eco_domain_distribution.csv`.
- Active basis conversion: `{ratio['source']}`.

{basis_scope}

{basis_search}

## 2. Join

One curve is assigned per polygon in this order:

1. exact BEC + species group + `type_ecologique` (type supported at
   `PEP share >= {MIN_PEP_SHARE:.2f}`);
2. BEC + species group (no type-specific candidate);
3. species group;
4. group-province fallback.

Within a level, the curve whose `target_cmai_age_years` is closest to the VRI
age is selected; ties use the closest chosen CMAI age, then the lowest UID.
The 21M sample joined to the curve catalogue without the BFEC estate join.

{_table(
    ["match level", "polygons", "area (ha)"],
    level_rows,
)}

Distinct curves selected: **{summary['join']['selected_curve_count']}** of
674. The remaining catalogue curves are valid but are not the closest-target
match for this feuillet's BEC/group/type/age combinations; this is a sample
coverage limitation, not a curve failure.

No-factor rows by reason:

{_table(
    ["reason", "polygons", "area (ha)"],
    reason_rows,
)}

Age source counts:

{_table(
    ["age source", "polygons", "area (ha)"],
    [[
        row["age_source"],
        f"{row['polygons']:,}",
        _fmt(row["area_ha"], 1),
    ] for row in summary["join"]["age_sources"]],
)}

## 3. Basis conversion and factor

{conversion_text}

**Basis fields:**

{_table(["field", "value"], basis_rows)}

**Ratio by group ({ratio_caption}):**

{_table(
    ["ratio group", "cells", f"n {unit_label}", "median applied ratio", "range"],
    ratio_rows,
)}

{qc_summary_text}

An independent QC check of the IEQM DBH-class table gives a median gross
`DBH class 012+ (approximately 12.5 cm) / all classes` volume share of
`{dbh_check['median']:.3f}` (p10 `{dbh_check['p10']:.3f}`,
p90 `{dbh_check['p90']:.3f}`, n `{dbh_check['n']:,}`). This is a gross
DBH-threshold check only; it is not a net 12.5 cm top conversion and is not
used in the BFEC factor.

**Factor distribution (area-weighted):**

| metric | value |
| --- | --- |
| eligible polygons | {factor['n']:,} |
| eligible area | {_fmt(factor['area_ha'], 1)} ha |
| min | {_fmt(factor['min'], 3)} |
| p10 | {_fmt(factor['p10'], 3)} |
| median | {_fmt(factor['median'], 3)} |
| mean | {_fmt(factor['mean'], 3)} |
| p90 | {_fmt(factor['p90'], 3)} |
| max | {_fmt(factor['max'], 3)} |
| share > 2 | {100 * factor['share_gt_2']:.1f}% |
| share > 3 | {100 * factor['share_gt_3']:.1f}% |
| share at 10 cap | {100 * factor['share_at_cap']:.1f}% |

**By species group:**

{_table(
    ["group", "polygons", "area (ha)", "median", "p90", ">2", ">3", "cap"],
    group_rows,
)}

**By BEC:**

{_table(
    ["BEC", "polygons", "area (ha)", "median", "p90", ">2"],
    bec_rows,
)}

## 4. Volume

{volume_basis_text}

| volume | m3 | Mm3 |
| --- | --- | --- |
| {vri_volume_label} | {_fmt(volume['vri_basis_m3'], 1)} | {_fmt(volume['vri_basis_m3'] / 1e6, 3)} |
| {curve_volume_label} @VRI age, unscaled | {_fmt(volume['curve_basis_m3_at_age'], 1)} | {_fmt(volume['curve_basis_m3_at_age'] / 1e6, 3)} |
| {curve_volume_label} @VRI age, scaled | {_fmt(volume['scaled_curve_basis_m3_at_age'], 1)} | {_fmt(volume['scaled_curve_basis_m3_at_age'] / 1e6, 3)} |
| {curve_volume_label} @rotation, unscaled | {_fmt(volume['curve_basis_m3_at_rotation'], 1)} | {_fmt(volume['curve_basis_m3_at_rotation'] / 1e6, 3)} |
| {curve_volume_label} @rotation, scaled | {_fmt(volume['scaled_curve_basis_m3_at_rotation'], 1)} | {_fmt(volume['scaled_curve_basis_m3_at_rotation'] / 1e6, 3)} |

| comparison | at VRI age | at rotation |
| --- | --- | --- |
| scaled / unscaled | {volume['scaled_over_unscaled_at_age']:.3f} | {volume['scaled_over_unscaled_at_rotation']:.3f} |
| unscaled / VRI | {volume['unscaled_over_vri_at_age']:.3f} | {volume['unscaled_over_vri_at_rotation']:.3f} |
| scaled / VRI | {volume['scaled_over_vri_at_age']:.3f} | {volume['scaled_over_vri_at_rotation']:.3f} |

Rotation is the integer age of maximum MAI on the chosen total curve, capped
40-200 years.

{comparison_text}

## 5. Coverage

- Sample polygons: **{sample['polygons']:,}** / **{_fmt(sample['area_ha'], 1)} ha**.
- Polygons with a TOT volume: **{sample['volume_polygons']:,}** /
  **{_fmt(sample['volume_area_ha'], 1)} ha**.
- Eligible (volume + age + curve + positive factor):
  **{sample['eligible_polygons']:,}** / **{_fmt(sample['eligible_area_ha'], 1)} ha**.
- Coverage: **{100 * sample['eligible_area_share_of_volume_area']:.1f}%** of
  the volume-bearing area and **{100 * sample['eligible_area_share_of_total']:.1f}%**
  of the full 21M sample area.
- No-factor polygons: **{sample['no_factor_polygons']:,}** /
  **{_fmt(sample['no_factor_area_ha'], 1)} ha**.

The main no-source class is irregular/uneven-aged stands whose `cl_age` is
`JIN`, `VIN`, `JIR`, or `VIR` and whose `an_origine` is empty. Those stands do
not carry a defensible single stand age for this pilot and are not assigned a
factor.

## 6. Verification

- `curves.json` SHA-256 before/after:
  `{verification['curve_arrays_sha256_before'][:16]}...` /
  `{verification['curve_arrays_sha256_after'][:16]}...`;
  unchanged: **{verification['curve_arrays_unchanged']}**.
- Curve count: **{verification['curve_count']}**; all selected UIDs are in the
  catalogue.
- Factor range: **{verification['factor_min']:.3f}-{verification['factor_max']:.3f}**;
  within 0-10: **{verification['factor_within_0_10']}**; no NaN:
  **{verification['no_nan_factor']}**.
- Area reconciliation: delta **{verification['area_delta_ha']:.9f} ha**.
- Gross VRI volume reconciliation: input **{_fmt(verification['gross_volume_input_m3'], 1)} m3**,
  output **{_fmt(verification['gross_volume_output_m3'], 1)} m3**.
- VRI basis volume: **{_fmt(verification['vri_basis_volume_m3'], 1)} m3**.
- Scaled volumes respect the 10 cap at the VRI age and rotation:
  **{verification['scaled_le_cap_at_age']}** /
  **{verification['scaled_le_cap_at_rotation']}**.
- Basis table: **{ratio['rows']}** cells across **{len(ratio['groups'])}**
  groups; unit label `{unit_label}`.

## 7. Caveats and blocker

{caveats}

{blocker}

## 8. Artifacts

{chr(10).join(artifacts)}
"""
    output_path.write_text(report, encoding="utf-8")


def _display_path(path: Path) -> str:
    """Return a repository-relative path when possible."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


BASIS_LABELS = {
    BASIS_SOURCE_BFEC: "QC BFEC net/gross",
    BASIS_SOURCE_QC: "QC gross 12.5 cm DBH threshold",
    BASIS_SOURCE_BC: "BC PSP proxy",
}

BASIS_NOTES = {
    BASIS_SOURCE_BC: (
        "The BC proxy applies a net 7.5->12.5 basis conversion; it is not a "
        "QC observation."
    ),
    BASIS_SOURCE_QC: (
        "The gross-QC run applies a gross DBH-threshold share; it is not a net "
        "conversion."
    ),
    BASIS_SOURCE_BFEC: (
        "The BFEC run divides VRI gross 9.1 cm by 1.06383 and treats the curve "
        "as BFEC net; the BFEC top diameter is undocumented and the selected "
        "curve payload is PEP total volume."
    ),
}

_FACTOR_KEYS = (
    "n",
    "area_ha",
    "min",
    "p10",
    "median",
    "mean",
    "p90",
    "max",
    "share_gt_2",
    "share_gt_3",
    "share_at_cap",
)


def _load_comparison(
    reference_path: Path, active_summary: Mapping[str, Any]
) -> dict[str, Any]:
    """Build one aggregate reference-vs-active comparison for the report."""
    _require(reference_path.is_file(), f"missing comparison summary: {reference_path}")
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    reference_source = reference.get("basis_source")
    active_source = active_summary.get("basis_source")
    _require(
        reference_source in BASIS_CHOICES,
        f"{reference_path} has unknown basis source {reference_source!r}",
    )
    _require(
        active_source in BASIS_CHOICES,
        "comparison requires a valid active basis source",
    )
    _require(
        reference_source != active_source,
        "comparison requires different reference and active basis sources",
    )
    _require(
        reference["sample"]["polygons"] == active_summary["sample"]["polygons"],
        "reference and active samples have different polygon counts",
    )
    _require(
        abs(
            reference["sample"]["area_ha"]
            - active_summary["sample"]["area_ha"]
        )
        < 1e-6,
        "reference and active samples have different areas",
    )

    reference_groups = {
        row["group"]: row for row in reference["factor"]["by_group"]
    }
    active_groups = {
        row["group"]: row for row in active_summary["factor"]["by_group"]
    }
    by_group = []
    for group in CURVE_GROUP_ORDER:
        if group not in reference_groups or group not in active_groups:
            continue
        by_group.append(
            {
                "group": group,
                "reference_median": float(reference_groups[group]["median"]),
                "active_median": float(active_groups[group]["median"]),
                "delta_median": float(
                    active_groups[group]["median"]
                    - reference_groups[group]["median"]
                ),
            }
        )
    note = (
        f"{BASIS_NOTES[reference_source]} "
        f"{BASIS_NOTES[active_source]} "
        "The scaled/VRI ratio remains near 1 at the VRI age by construction; "
        "the rotation volume differs because the factor is applied to a "
        "different point on the curve."
    )
    return {
        "reference_summary": _display_path(reference_path),
        "reference_generated_utc": reference.get("generated_utc"),
        "reference_basis_source": reference_source,
        "reference_label": BASIS_LABELS[reference_source],
        "active_basis_source": active_source,
        "active_label": BASIS_LABELS[active_source],
        "factor": {
            "reference": {
                key: reference["factor"]["area_weighted"][key]
                for key in _FACTOR_KEYS
            },
            "active": {
                key: active_summary["factor"]["area_weighted"][key]
                for key in _FACTOR_KEYS
            },
        },
        "volume": {
            "reference": reference["volume_m3"],
            "active": active_summary["volume_m3"],
        },
        "coverage": {
            "reference": reference["sample"],
            "active": active_summary["sample"],
        },
        "by_group": by_group,
        "note": note,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gpkg",
        type=Path,
        default=DEFAULT_GPKG_PATH,
        help="extracted 21M GeoPackage (default: output/work/PRODUITS_IEQM_21M.gpkg)",
    )
    parser.add_argument(
        "--zip",
        type=Path,
        default=IEQM_ZIP_PATH,
        help="archived 21M GeoPackage ZIP",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="output directory",
    )
    parser.add_argument(
        "--basis-source",
        choices=BASIS_CHOICES,
        default=BASIS_SOURCE_BFEC,
        help=(
            "basis conversion source (default: qc_bfec_net_gross; the BC and "
            "gross-QC sources are comparison runs)"
        ),
    )
    parser.add_argument(
        "--ratio-table",
        type=Path,
        default=None,
        help=(
            "override the basis ratio CSV for qc_derived_12_5 or bc_psp_proxy; "
            "not used by qc_bfec_net_gross"
        ),
    )
    parser.add_argument(
        "--comparison-summary",
        dest="comparison_summaries",
        type=Path,
        action="append",
        default=None,
        help=(
            "qc_pilot_summary.json of a reference run to compare (repeatable; "
            "for example the BC proxy and gross-QC summaries)"
        ),
    )
    parser.add_argument(
        "--skip-panels",
        action="store_true",
        help="skip the PNG panel render",
    )
    return parser


def run(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    gpkg = _ensure_gpkg(Path(args.gpkg), Path(args.zip))

    curve_hash_before = _sha256(CURVES_PATH)
    curves = load_curves()
    catalog, catalog_frame = load_catalog(curves)
    lookup = build_lookup(catalog)
    classifier = _load_stratum_classifier()
    basis = load_basis(str(args.basis_source), args.ratio_table)
    ratio_output = _ratio_table_output(_decorate_ratio_table(basis), catalog_frame)

    frame = load_ieqm(gpkg)
    frame = assign_curves(frame, catalog, lookup, classifier)
    frame = convert_and_score(frame, catalog, basis)
    curve_hash_after = _sha256(CURVES_PATH)
    frame = finalize_output(frame, catalog, curve_hash_before, curve_hash_after)

    dbh_check = _dbh_threshold_check(frame)
    summary = build_summary(
        frame,
        catalog_frame,
        lookup,
        basis.summary,
        dbh_check,
        curve_hash_before,
        curve_hash_after,
    )
    if args.comparison_summaries:
        summary["comparisons"] = [
            _load_comparison(Path(path), summary)
            for path in args.comparison_summaries
        ]

    join_path = output_dir / "qc_pilot_join.parquet"
    frame.to_parquet(join_path, index=False)
    ratio_output.to_csv(output_dir / "qc_ratio_table.csv", index=False)
    (output_dir / "qc_pilot_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    write_report(summary, output_dir / "REPORT_qc_pilot.md")
    if not args.skip_panels:
        write_panels(frame, output_dir / "qc_pilot_panels.png", basis.source)

    summary["artifacts"] = {
        "join": _display_path(join_path),
        "summary": _display_path(output_dir / "qc_pilot_summary.json"),
        "ratio_table": _display_path(output_dir / "qc_ratio_table.csv"),
        "report": _display_path(output_dir / "REPORT_qc_pilot.md"),
        "panels": _display_path(output_dir / "qc_pilot_panels.png"),
    }
    (output_dir / "qc_pilot_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        summary = run(args)
    except PilotError as error:
        print(f"qc_pilot: {error}", file=sys.stderr)
        return 2
    sample = summary["sample"]
    factor = summary["factor"]["area_weighted"]
    print(
        "qc_pilot: "
        f"{summary['basis_source']}; "
        f"{sample['polygons']:,} polygons / {sample['area_ha']:,.1f} ha; "
        f"eligible {sample['eligible_polygons']:,} / "
        f"{sample['eligible_area_ha']:,.1f} ha; "
        f"factor median {factor['median']:.3f}, p90 {factor['p90']:.3f}, "
        f"cap {100 * factor['share_at_cap']:.2f}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
