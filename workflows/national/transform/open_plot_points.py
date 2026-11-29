"""Additional open ground-plot points for the v2 local calibration.

Two adapters are provided:

``load_bc_non_psp_points``
    BC FAIB non-PSP compilation (Open Government Licence - BC).  The corpus is
    disjoint from the BC FAIB PSP sites.  Whole-stem live-standing volume is
    taken from the authoritative compiled table at ``UTIL=7.5`` cm, total age
    from the compiled T/L/S/O site-age table, and the leading species from the
    compiled species table.  ``BC_ALBERS_X/Y`` locate each site; CMI/YSM/NFI
    coordinates are generalized to the nearest 1 km, which is well inside the
    150 km RSYC tiles.

``load_qc_pep_full_points``
    The complete QC PEP observation table already archived under
    ``tmp/qc_pep``.  The committed UI bundle carries only a 12-per-stratum
    sample; this adapter exposes all age/volume-eligible visits.  Plot ids are
    zero-padded to ten characters so they join the bundle sample exactly.

Both adapters return the narrow point contract consumed by
``local_calibration``.  Volume is always whole-stem total; merchantable
columns are never selected.  No model-derived (SCANFI / kNN) value enters this
module.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from workflows.national.plot_harmonization.species import species_group

REPO_ROOT = Path(__file__).resolve().parents[3]
BC_NON_PSP_DIR = (
    REPO_ROOT / "data" / "raw" / "bc_faib_ground_plots" / "non_psp" / "publish_province"
)
QC_PEP_FULL_CSV = REPO_ROOT / "tmp" / "qc_pep" / "qc_plot_observations.csv"
RSYC_TILES = REPO_ROOT / "data" / "raw" / "national" / "rsyc" / "RSYC_tiles.gpkg"

NON_PSP_UTIL_CM = 7.5
AGE_MIN = 1.0
AGE_MAX = 250.0
POINT_COLUMNS = (
    "plot_id",
    "visit",
    "tile_id",
    "bec",
    "bec_key",
    "species",
    "group",
    "age",
    "value",
    "province",
    "source",
    "year",
    "n_trees",
)

#: BC FAIB species group used by the committed PSP point payload.  The mapping
#: is deliberately identical to ``psp_bc.json`` so a non-PSP point and a PSP
#: point with the same leading species match the same curve group.
_BC_POINT_GROUP: dict[str, str] = {
    "AC": "deciduous",
    "AT": "deciduous",
    "DR": "deciduous",
    "EP": "deciduous",
    "MB": "deciduous",
    "W": "deciduous",
    "YC": "deciduous",
    "BA": "fir",
    "BL": "fir",
    "BG": "conifer_mixed",
    "CW": "conifer_mixed",
    "FD": "conifer_mixed",
    "HW": "conifer_mixed",
    "SB": "conifer_mixed",
    "LW": "larch",
    "PJ": "pine",
    "PL": "pine",
    "PW": "pine",
    "PY": "pine",
    "SE": "spruce",
    "SS": "spruce",
    "SW": "spruce",
}


class OpenPlotPointError(RuntimeError):
    """Raised when an open plot source cannot be parsed safely."""


@dataclass(frozen=True)
class PointSourceSummary:
    """Counts and coverage for one additional point source."""

    source: str
    rows_in: int
    rows_out: int
    plots: int
    tiles: int
    dropped: dict[str, int]

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "plots": self.plots,
            "tiles": self.tiles,
            "dropped": dict(sorted(self.dropped.items())),
        }


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise OpenPlotPointError("open plot points: " + message)


def _read_csv(path: Path, columns: Iterable[str], *, context: str) -> pd.DataFrame:
    if not path.is_file():
        raise OpenPlotPointError(f"missing {context}: {path}")
    frame = pd.read_csv(path, low_memory=False)
    missing = set(columns) - set(frame.columns)
    if missing:
        raise OpenPlotPointError(f"{context} missing columns: {sorted(missing)}")
    return frame


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _drop(frame: pd.DataFrame, mask: pd.Series, dropped: dict[str, int], reason: str) -> pd.DataFrame:
    removed = int(np.asarray(mask.fillna(False), dtype=bool).sum())
    if removed:
        dropped[reason] = dropped.get(reason, 0) + removed
    return frame.loc[~mask.fillna(False)].copy()


def bc_point_group(code: object) -> str:
    """Return the committed PSP point group for a BC FAIB species code."""
    text = str(code or "").strip().upper()
    if not text:
        return "unknown"
    if text in _BC_POINT_GROUP:
        return _BC_POINT_GROUP[text]
    coarse = species_group("faib_non_psp", text)
    if coarse == "conifer":
        return "conifer_mixed"
    if coarse == "deciduous":
        return "deciduous"
    return "unknown"


def _join_tiles(
    frame: pd.DataFrame,
    *,
    x: pd.Series,
    y: pd.Series,
    crs: str,
    tiles_path: Path,
    key: str,
) -> pd.DataFrame:
    """Attach the RSYC tile that contains each point."""
    if not tiles_path.is_file():
        raise OpenPlotPointError(f"missing RSYC tile layer: {tiles_path}")
    tiles = gpd.read_file(tiles_path)
    _require("TileID" in tiles.columns, f"{tiles_path} has no TileID column")
    tiles = tiles[["TileID", "geometry"]].copy()
    points = gpd.GeoDataFrame(
        frame[[key]].copy(),
        geometry=gpd.points_from_xy(x, y),
        crs=crs,
    )
    points = points[points.geometry.notna() & ~points.geometry.is_empty]
    if tiles.crs is not None and points.crs is not None and tiles.crs != points.crs:
        tiles = tiles.to_crs(points.crs)
    joined = gpd.sjoin(points, tiles, how="left", predicate="within")
    joined = joined.drop_duplicates(key, keep="first")
    joined["tile_id"] = joined["TileID"].astype("string")
    joined = joined.drop(columns=["TileID", "geometry", "index_right"], errors="ignore")
    return frame.merge(joined, on=key, how="left")


def load_bc_non_psp_points(
    *,
    raw_dir: Path = BC_NON_PSP_DIR,
    tiles_path: Path = RSYC_TILES,
) -> tuple[pd.DataFrame, PointSourceSummary]:
    """Load BC FAIB non-PSP visits as calibration points.

    Volume: compiled ``VHA_WSV_LS`` at ``UTIL=7.5`` cm (whole-stem live
    standing, gross, stump to tip).  Age: maximum compiled ``AGET_TLSO``
    (total age) for the visit, matching the PSP total-age convention.  Leading
    species: largest live-standing basal area in the compiled species table.
    """
    header = _read_csv(
        raw_dir / "faib_header.csv.gz",
        ["SITE_IDENTIFIER", "BEC_ZONE", "BC_ALBERS_X", "BC_ALBERS_Y", "UTM_SOURCE"],
        context="BC non-PSP header",
    )
    visits = _read_csv(
        raw_dir / "faib_sample_byvisit.csv.gz",
        ["CLSTR_ID", "SITE_IDENTIFIER", "VISIT_NUMBER", "MEAS_YR"],
        context="BC non-PSP visits",
    )
    stand = _read_csv(
        raw_dir / "faib_compiled_smries.csv.gz",
        ["CLSTR_ID", "UTIL", "VHA_WSV_LS"],
        context="BC non-PSP stand summary",
    )
    species = _read_csv(
        raw_dir / "faib_compiled_spcsmries.csv.gz",
        ["CLSTR_ID", "UTIL", "SPECIES", "BA_HA_LS", "VHA_WSV_LS"],
        context="BC non-PSP species summary",
    )
    siteage = _read_csv(
        raw_dir / "faib_compiled_spcsmries_siteage.csv.gz",
        ["CLSTR_ID", "SPECIES", "AGET_TLSO"],
        context="BC non-PSP site age",
    )

    rows_in = len(visits)
    dropped: dict[str, int] = {}

    stand = stand[_numeric(stand["UTIL"]).eq(NON_PSP_UTIL_CM)].copy()
    _require(not stand.empty, "BC non-PSP stand summary has no UTIL=7.5 rows")
    stand = stand.drop_duplicates("CLSTR_ID", keep="first")
    stand["value"] = _numeric(stand["VHA_WSV_LS"])
    stand = _drop(stand, stand["value"].le(0) | stand["value"].isna(), dropped, "nonpositive_volume")
    stand = stand.rename(columns={"CLSTR_ID": "visit_id"})[["visit_id", "value"]]

    species = species[_numeric(species["UTIL"]).eq(NON_PSP_UTIL_CM)].copy()
    species["BA_HA_LS"] = _numeric(species["BA_HA_LS"])
    species["species"] = species["SPECIES"].astype("string").str.strip().str.upper()
    species = species[species["BA_HA_LS"].gt(0) & species["species"].notna()].copy()
    _require(not species.empty, "BC non-PSP species summary has no positive live BA rows")
    species["group"] = species["species"].map(bc_point_group)
    species = species.sort_values(
        ["CLSTR_ID", "BA_HA_LS", "species"], ascending=[True, False, True]
    )
    leading = species.drop_duplicates("CLSTR_ID", keep="first")[
        ["CLSTR_ID", "species", "group"]
    ].rename(columns={"CLSTR_ID": "visit_id"})

    siteage["age"] = _numeric(siteage["AGET_TLSO"])
    siteage = siteage[siteage["age"].notna()]
    age = (
        siteage.groupby("CLSTR_ID", as_index=False)["age"].max()
        if not siteage.empty
        else pd.DataFrame(columns=["CLSTR_ID", "age"])
    )
    age = age.rename(columns={"CLSTR_ID": "visit_id"})

    header["site_id"] = header["SITE_IDENTIFIER"].astype("string")
    header["bec"] = header["BEC_ZONE"].astype("string").str.strip().str.upper()
    header = header.drop_duplicates("site_id", keep="first")

    frame = visits.copy()
    frame["visit_id"] = frame["CLSTR_ID"].astype("string")
    frame["site_id"] = frame["SITE_IDENTIFIER"].astype("string")
    frame = frame.merge(stand, on="visit_id", how="inner")
    frame = frame.merge(leading, on="visit_id", how="inner")
    frame = frame.merge(age, on="visit_id", how="left")
    frame = frame.merge(header[["site_id", "bec", "BC_ALBERS_X", "BC_ALBERS_Y"]], on="site_id", how="left")

    frame["plot_id"] = "NONPSP:" + frame["visit_id"].astype(str)
    frame["visit"] = _numeric(frame["VISIT_NUMBER"]).fillna(0).astype(int)
    frame["year"] = _numeric(frame["MEAS_YR"])
    frame["age"] = _numeric(frame["age"])
    frame["value"] = _numeric(frame["value"])
    frame["province"] = "BC"
    frame["source"] = "bc_faib_non_psp"
    frame["n_trees"] = pd.NA
    frame["bec_key"] = frame["bec"]

    frame = _drop(frame, frame["bec"].isna() | frame["bec"].eq(""), dropped, "missing_bec")
    frame = _drop(frame, frame["age"].isna() | frame["age"].lt(AGE_MIN) | frame["age"].gt(AGE_MAX), dropped, "age_out_of_range")
    frame = _drop(frame, frame["value"].isna() | frame["value"].le(0), dropped, "nonpositive_volume")
    frame = _drop(frame, frame["species"].isna() | frame["species"].eq(""), dropped, "missing_leading_species")

    x = _numeric(frame["BC_ALBERS_X"])
    y = _numeric(frame["BC_ALBERS_Y"])
    frame = _drop(frame, x.isna() | y.isna() | x.eq(0) | y.eq(0), dropped, "missing_coordinates")
    frame = _join_tiles(
        frame,
        x=x.loc[frame.index],
        y=y.loc[frame.index],
        crs="EPSG:3005",
        tiles_path=tiles_path,
        key="plot_id",
    )
    frame = _drop(frame, frame["tile_id"].isna(), dropped, "outside_rsyc_tiles")

    frame = frame.drop_duplicates(["plot_id", "visit"], keep="first")
    frame = frame.loc[:, POINT_COLUMNS].reset_index(drop=True)
    summary = PointSourceSummary(
        source="bc_faib_non_psp",
        rows_in=rows_in,
        rows_out=len(frame),
        plots=int(frame["plot_id"].nunique()),
        tiles=int(frame["tile_id"].nunique()),
        dropped=dropped,
    )
    return frame, summary


def load_qc_pep_full_points(
    *,
    pep_csv: Path = QC_PEP_FULL_CSV,
    tiles_path: Path = RSYC_TILES,
) -> tuple[pd.DataFrame, PointSourceSummary]:
    """Load the complete QC PEP observation table as calibration points.

    The full table is the same open source already used by the committed UI
    bundle; the bundle is a 12-per-stratum display sample.  Plot ids are
    zero-padded to ten characters to join the bundle exactly and avoid
    double-counting.
    """
    frame = _read_csv(
        pep_csv,
        [
            "plot_id",
            "visit_no",
            "year",
            "latitude",
            "longitude",
            "dom_bio_name",
            "leading_group",
            "age",
            "volume_total_m3ha",
            "n_trees_live",
        ],
        context="QC PEP full observation table",
    )
    rows_in = len(frame)
    dropped: dict[str, int] = {}

    frame["plot_id"] = frame["plot_id"].astype("string").str.zfill(10)
    frame["visit"] = _numeric(frame["visit_no"]).fillna(0).astype(int)
    frame["year"] = _numeric(frame["year"])
    frame["age"] = _numeric(frame["age"])
    frame["value"] = _numeric(frame["volume_total_m3ha"])
    frame["bec"] = frame["dom_bio_name"].astype("string").str.strip()
    frame["bec_key"] = frame["bec"]
    frame["species"] = frame["leading_group"].astype("string").str.strip()
    frame["group"] = frame["species"]
    frame["province"] = "QC"
    frame["source"] = "qc_pep_full"
    frame["n_trees"] = _numeric(frame["n_trees_live"])

    frame = _drop(frame, frame["bec"].isna() | frame["bec"].eq(""), dropped, "missing_dom_bio")
    frame = _drop(frame, frame["species"].isna() | frame["species"].eq(""), dropped, "missing_leading_group")
    frame = _drop(frame, frame["age"].isna() | frame["age"].lt(AGE_MIN) | frame["age"].gt(AGE_MAX), dropped, "age_out_of_range")
    frame = _drop(frame, frame["value"].isna() | frame["value"].le(0), dropped, "nonpositive_volume")

    x = _numeric(frame["longitude"])
    y = _numeric(frame["latitude"])
    frame = _drop(frame, x.isna() | y.isna(), dropped, "missing_coordinates")
    frame["_point_key"] = (
        frame["plot_id"].astype(str) + "|" + frame["visit"].astype(str)
    )
    frame = _join_tiles(
        frame,
        x=x.loc[frame.index],
        y=y.loc[frame.index],
        crs="EPSG:4326",
        tiles_path=tiles_path,
        key="_point_key",
    )
    frame = _drop(frame, frame["tile_id"].isna(), dropped, "outside_rsyc_tiles")

    frame = frame.drop_duplicates(["plot_id", "visit"], keep="first")
    frame = frame.loc[:, POINT_COLUMNS].reset_index(drop=True)
    summary = PointSourceSummary(
        source="qc_pep_full",
        rows_in=rows_in,
        rows_out=len(frame),
        plots=int(frame["plot_id"].nunique()),
        tiles=int(frame["tile_id"].nunique()),
        dropped=dropped,
    )
    return frame, summary


def merge_point_sources(
    base: pd.DataFrame,
    extra: pd.DataFrame | None,
    *,
    base_source: str,
    duplicate_tolerance: float = 0.1,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Merge one province's base points with an additional source.

    Duplicate ``(plot_id, visit)`` rows are not counted twice.  The base row
    wins, and a conflicting duplicate raises immediately instead of silently
    mixing two versions of the same observation.
    """
    required = {"plot_id", "visit", "tile_id", "bec_key", "species", "group", "age", "value"}
    missing_base = required - set(base.columns)
    if missing_base:
        raise OpenPlotPointError(f"base points missing columns: {sorted(missing_base)}")
    base = base.copy()
    base["source"] = base.get("source", base_source)
    if extra is None or extra.empty:
        return base.reset_index(drop=True), {base_source: len(base)}

    missing_extra = required - set(extra.columns)
    if missing_extra:
        raise OpenPlotPointError(f"additional points missing columns: {sorted(missing_extra)}")
    extra = extra.copy()
    extra["source"] = extra.get("source", "additional")

    combined = pd.concat([base, extra], ignore_index=True, sort=False)
    keys = ["plot_id", "visit"]
    duplicates = combined[combined.duplicated(keys, keep=False)]
    if not duplicates.empty:
        for key, chunk in duplicates.groupby(keys, sort=False):
            if len(chunk) < 2:
                continue
            ages = _numeric(chunk["age"])
            values = _numeric(chunk["value"])
            if ages.max() - ages.min() > duplicate_tolerance:
                raise OpenPlotPointError(f"conflicting age for duplicate visit {key}")
            if values.max() - values.min() > duplicate_tolerance:
                raise OpenPlotPointError(f"conflicting volume for duplicate visit {key}")
    combined["_source_priority"] = np.where(combined["source"].eq(base_source), 0, 1)
    combined = combined.sort_values(["_source_priority"], kind="mergesort")
    combined = combined.drop_duplicates(keys, keep="first").drop(columns=["_source_priority"])
    counts = {str(source): int(count) for source, count in combined["source"].value_counts().items()}
    counts["total"] = len(combined)
    return combined.reset_index(drop=True), counts
