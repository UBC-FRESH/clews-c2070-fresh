"""Tests for the additional open plot-point adapters."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from workflows.national.transform import open_plot_points as opp


def _tiles(path: Path, crs: str = "EPSG:3005") -> Path:
    frame = gpd.GeoDataFrame(
        {"TileID": ["E5"]},
        geometry=[box(500_000.0, 500_000.0, 900_000.0, 900_000.0)],
        crs=crs,
    )
    frame.to_file(path, layer="RSYC_tiles", driver="GPKG")
    return path


def _write_gzip(path: Path, frame: pd.DataFrame) -> None:
    frame.to_csv(path, index=False, compression="gzip")


def _non_psp_fixture(tmp_path: Path) -> Path:
    base = tmp_path / "non_psp"
    base.mkdir()
    _write_gzip(
        base / "faib_header.csv.gz",
        pd.DataFrame(
            {
                "SITE_IDENTIFIER": [1, 2, 3],
                "BEC_ZONE": ["SBS", "SBS", "SBS"],
                "BC_ALBERS_X": [700_000.0, 2_000_000.0, 710_000.0],
                "BC_ALBERS_Y": [700_000.0, 2_000_000.0, 710_000.0],
                "UTM_SOURCE": ["GENERALIZED", "GENERALIZED", "GENERALIZED"],
            }
        ),
    )
    _write_gzip(
        base / "faib_sample_byvisit.csv.gz",
        pd.DataFrame(
            {
                "CLSTR_ID": ["1-M1", "1-M2", "2-M1", "3-M1"],
                "SITE_IDENTIFIER": [1, 1, 2, 3],
                "VISIT_NUMBER": [1, 2, 1, 1],
                "MEAS_YR": [2000, 2010, 2001, 2002],
            }
        ),
    )
    _write_gzip(
        base / "faib_compiled_smries.csv.gz",
        pd.DataFrame(
            {
                "CLSTR_ID": ["1-M1", "1-M2", "2-M1", "3-M1", "1-M1", "1-M2", "2-M1", "3-M1"],
                "UTIL": [7.5, 7.5, 7.5, 7.5, 4.0, 4.0, 4.0, 4.0],
                "VHA_WSV_LS": [120.0, 160.0, 90.0, 50.0, 999.0, 999.0, 999.0, 999.0],
            }
        ),
    )
    _write_gzip(
        base / "faib_compiled_spcsmries.csv.gz",
        pd.DataFrame(
            {
                "CLSTR_ID": ["1-M1", "1-M1", "1-M2", "1-M2", "2-M1", "3-M1"],
                "UTIL": [7.5, 7.5, 7.5, 7.5, 7.5, 7.5],
                "SPECIES": ["SW", "PL", "SW", "PL", "PL", "SW"],
                "BA_HA_LS": [10.0, 20.0, 12.0, 18.0, 15.0, 9.0],
                "VHA_WSV_LS": [120.0, 0.0, 160.0, 0.0, 90.0, 50.0],
            }
        ),
    )
    _write_gzip(
        base / "faib_compiled_spcsmries_siteage.csv.gz",
        pd.DataFrame(
            {
                "CLSTR_ID": ["1-M1", "1-M1", "1-M2", "2-M1", "3-M1"],
                "SPECIES": ["SW", "PL", "SW", "PL", "SW"],
                "AGET_TLSO": [95.0, 80.0, 105.0, 70.0, None],
            }
        ),
    )
    return base


def test_bc_non_psp_adapter_uses_total_volume_age_and_leading_species(
    tmp_path: Path,
) -> None:
    base = _non_psp_fixture(tmp_path)
    points, summary = opp.load_bc_non_psp_points(
        raw_dir=base, tiles_path=_tiles(tmp_path / "tiles.gpkg")
    )

    assert summary.rows_in == 4
    assert summary.rows_out == 2  # site 2 is outside the tile; site 3 has no age
    assert summary.dropped["outside_rsyc_tiles"] == 1
    assert points["plot_id"].tolist() == ["NONPSP:1-M1", "NONPSP:1-M2"]
    assert points["value"].tolist() == [120.0, 160.0]
    assert points["age"].tolist() == [95.0, 105.0]
    assert points["species"].tolist() == ["PL", "PL"]  # higher BA wins
    assert points["group"].tolist() == ["pine", "pine"]
    assert points["tile_id"].tolist() == ["E5", "E5"]
    assert points["bec_key"].tolist() == ["SBS", "SBS"]
    assert set(points["source"]) == {"bc_faib_non_psp"}


def test_qc_pep_adapter_pads_plot_id_and_joins_the_tile(tmp_path: Path) -> None:
    pep = tmp_path / "pep.csv"
    pd.DataFrame(
        {
            "plot_id": [99100101, 99100102],
            "visit_no": [1, 1],
            "year": [2000, 2001],
            "latitude": [52.0, 52.0],
            "longitude": [-73.0, -73.0],
            "dom_bio_name": ["Pessière à mousses", "Pessière à mousses"],
            "leading_group": ["spruce_fir", "spruce_fir"],
            "age": [80.0, 90.0],
            "volume_total_m3ha": [150.0, 170.0],
            "n_trees_live": [20.0, 22.0],
        }
    ).to_csv(pep, index=False)
    tiles = _tiles(tmp_path / "qc_tiles.gpkg", crs="EPSG:4326")
    # The synthetic tile is in BC Albers; rebuild it around lon/lat for this test.
    gpd.GeoDataFrame(
        {"TileID": ["E5"]}, geometry=[box(-74.0, 51.0, -72.0, 53.0)], crs="EPSG:4326"
    ).to_file(tiles, layer="RSYC_tiles", driver="GPKG")

    points, summary = opp.load_qc_pep_full_points(pep_csv=pep, tiles_path=tiles)

    assert summary.rows_in == 2
    assert points["plot_id"].tolist() == ["0099100101", "0099100102"]
    assert points["tile_id"].tolist() == ["E5", "E5"]
    assert points["value"].tolist() == [150.0, 170.0]
    assert points["age"].tolist() == [80.0, 90.0]
    assert set(points["source"]) == {"qc_pep_full"}


def test_merge_point_sources_is_deduplicated_and_fails_on_conflict() -> None:
    base = pd.DataFrame(
        {
            "plot_id": ["p1"],
            "visit": [1],
            "tile_id": ["E5"],
            "bec_key": ["SBS"],
            "species": ["PL"],
            "group": ["pine"],
            "age": [80.0],
            "value": [150.0],
        }
    )
    extra = pd.DataFrame(
        {
            "plot_id": ["p1", "p2"],
            "visit": [1, 1],
            "tile_id": ["E5", "E5"],
            "bec_key": ["SBS", "SBS"],
            "species": ["PL", "SW"],
            "group": ["pine", "spruce"],
            "age": [80.0, 90.0],
            "value": [150.0, 170.0],
            "source": ["extra", "extra"],
        }
    )
    merged, counts = opp.merge_point_sources(base, extra, base_source="base")
    assert len(merged) == 2
    assert counts == {"base": 1, "extra": 1, "total": 2}
    assert merged.loc[merged["plot_id"] == "p1", "source"].item() == "base"

    conflicting = extra.copy()
    conflicting.loc[0, "value"] = 151.0
    with pytest.raises(opp.OpenPlotPointError, match="conflicting volume"):
        opp.merge_point_sources(base, conflicting, base_source="base")


def test_merge_point_sources_requires_the_point_contract() -> None:
    base = pd.DataFrame({"plot_id": ["p1"], "visit": [1]})
    with pytest.raises(opp.OpenPlotPointError, match="base points missing columns"):
        opp.merge_point_sources(base, None, base_source="base")
