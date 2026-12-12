"""Per-block land-base filter invariants (P10.2, backbone G2)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "scripts/national/build_block_landbase_filter.py"


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "build_block_landbase_filter", MODULE_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


landbase = _load_module()

PROVINCE_INDEX = {"AA": 1, "BB": 2}
ECOPROVINCE_INDEX = {"E1": 1, "E2": 2}
COVERED = {"AA"}


def _weight_tables() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    size = (max(PROVINCE_INDEX.values()) + 1) * 1000
    share = np.full(size, np.nan, dtype=np.float64)
    slope = np.full(size, np.nan, dtype=np.float64)
    available = np.zeros(size, dtype=bool)
    share[1 * 1000 + 1] = 0.5
    share[1 * 1000 + 2] = 0.0
    slope[1 * 1000 + 1] = 0.1
    slope[1 * 1000 + 2] = 0.0
    slope[2 * 1000 + 1] = 0.2
    available[[1001, 1002, 2001]] = True
    return share, slope, available


def _cells() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "block_id": [1, 1, 2, 3, 4],
            "cell_row": [0, 1, 0, 2, 3],
            "cell_col": [0, 0, 1, 0, 0],
            "province": ["AA", "AA", "BB", "AA", "BB"],
            "ecoprovince": ["E1", "E2", "E1", "UNASSIGNED", "UNASSIGNED"],
            "ecoprovince_id": [1.0, 2.0, 1.0, np.nan, np.nan],
            "area_ha": [100.0, 100.0, 100.0, 100.0, 100.0],
            "forest_pixels": [1000, 1000, 1000, 1000, 1000],
            "weight_source": ["species_area"] * 5,
            "weight_fallback": [False] * 5,
            "ecodistrict_status": ["assigned"] * 5,
            "tile_id": ["T1"] * 5,
            "screened_merchantable_ha": [80.0, 80.0, 80.0, 80.0, 80.0],
        }
    )


def _resolved() -> pd.DataFrame:
    share, slope, available = _weight_tables()
    return landbase.resolve_weights(
        _cells(),
        share,
        slope,
        available,
        PROVINCE_INDEX,
        ECOPROVINCE_INDEX,
        COVERED,
    )


def test_screened_core30_block_area_is_age_minus_burn_times_road() -> None:
    counts = np.zeros((len(landbase.v2.V2_CASES), 1, 3), dtype=np.int32)
    counts[landbase.v2.V2_CASE_INDEX["age_ge_30"]] = [[100, 100, 100]]
    counts[landbase.v2.V2_CASE_INDEX["burn_age30"]] = [[10, 0, 10]]
    road = np.array([[5_000.0, 10_000.0, 10_001.0]])

    screened = landbase.screened_core30_block_ha(counts, road)

    pixel_ha = landbase.v1.PIXEL_HA
    assert screened[0, 0] == pytest.approx((100 - 10) * pixel_ha)
    assert screened[0, 1] == pytest.approx(100 * pixel_ha)
    assert screened[0, 2] == 0.0


def test_resolve_weights_labels_every_coverage_state() -> None:
    resolved = _resolved()

    assert list(resolved["coverage_status"]) == [
        landbase.STATUS_TENURE_COVERED,
        landbase.STATUS_TENURE_ZERO_SHARE,
        landbase.STATUS_NO_TENURE_COVERAGE,
        landbase.STATUS_OUTSIDE_ECOPROVINCE,
        landbase.STATUS_NO_TENURE_COVERAGE,
    ]
    assert resolved.loc[0, "managed_share"] == pytest.approx(0.5)
    assert resolved.loc[0, "slope_share_gt30"] == pytest.approx(0.1)
    assert resolved.loc[1, "managed_share"] == 0.0


def test_uncovered_and_outside_ecoprovince_are_blank_never_zero() -> None:
    resolved = _resolved()

    blank = resolved["coverage_status"].isin(
        [landbase.STATUS_NO_TENURE_COVERAGE, landbase.STATUS_OUTSIDE_ECOPROVINCE]
    )
    assert blank.sum() == 3
    assert resolved.loc[blank, "managed_share"].isna().all()
    assert resolved.loc[blank, "slope_share_gt30"].isna().all()


def test_outside_ecoprovince_is_flagged_even_when_the_province_is_uncovered() -> None:
    resolved = _resolved()

    assert bool(resolved.loc[4, "outside_ecoprovince"])
    assert bool(resolved.loc[4, "no_tenure_coverage"])
    assert resolved.loc[4, "coverage_status"] == landbase.STATUS_NO_TENURE_COVERAGE


def test_resolve_weights_fails_when_a_covered_pair_has_no_share() -> None:
    share, slope, available = _weight_tables()
    share[1 * 1000 + 2] = np.nan

    with pytest.raises(landbase.LandbaseError, match="no managed share of record"):
        landbase.resolve_weights(
            _cells(),
            share,
            slope,
            available,
            PROVINCE_INDEX,
            ECOPROVINCE_INDEX,
            COVERED,
        )


def test_resolve_weights_fails_on_an_unknown_province() -> None:
    share, slope, available = _weight_tables()
    cells = _cells()
    cells.loc[0, "province"] = "ZZ"

    with pytest.raises(landbase.LandbaseError, match="absent from the v2 attribution"):
        landbase.resolve_weights(
            cells,
            share,
            slope,
            available,
            PROVINCE_INDEX,
            ECOPROVINCE_INDEX,
            COVERED,
        )


def test_cell_artifact_never_claims_a_legal_thlb() -> None:
    artifact = landbase.build_cell_artifact(_resolved())

    assert not artifact["legal_thlb"].any()
    assert artifact["legal_thlb"].dtype == bool
    assert not artifact["national_claim"].any()
    assert not artifact["policy_grade"].any()
    assert not artifact["supply_total_published"].any()
    assert artifact["model_estimate"].all()
    assert artifact["sensitivity_only"].all()


def test_cell_artifact_applies_the_case_arithmetic() -> None:
    artifact = landbase.build_cell_artifact(_resolved())

    v3 = artifact[artifact["screen_case"] == landbase.DEFAULT_CASE].set_index(
        ["cell_row", "cell_col"]
    )
    v2 = artifact[artifact["screen_case"] == landbase.ALTERNATIVE_CASE].set_index(
        ["cell_row", "cell_col"]
    )
    permanent = artifact[
        artifact["screen_case"] == landbase.PERMANENT_EXCLUSION_CASE
    ].set_index(["cell_row", "cell_col"])

    assert v3.loc[(0, 0), "eligible_area_ha"] == pytest.approx(80.0 * 0.5 * (1.0 - 0.1))
    assert v2.loc[(0, 0), "eligible_area_ha"] == pytest.approx(80.0 * 0.5)
    assert v3.loc[(1, 0), "eligible_area_ha"] == 0.0
    assert v2["slope_share_gt30"].isna().all()
    assert v3.loc[(0, 0), "slope_share_gt30"] == pytest.approx(0.1)

    # The permanent-exclusion case applies the managed share to the frame's own
    # treed area and nothing else.
    assert permanent.loc[(0, 0), "eligible_area_ha"] == pytest.approx(100.0 * 0.5)
    assert permanent.loc[(0, 0), "screened_merchantable_ha"] == pytest.approx(100.0)
    assert permanent.loc[(0, 0), "base_area_basis"] == "block_frame_scanfi_treed_area"
    assert permanent["slope_share_gt30"].isna().all()


def test_cell_artifact_keeps_blank_rows_blank() -> None:
    artifact = landbase.build_cell_artifact(_resolved())

    blank = artifact["coverage_status"].isin(
        [landbase.STATUS_NO_TENURE_COVERAGE, landbase.STATUS_OUTSIDE_ECOPROVINCE]
    )
    assert artifact.loc[blank, "eligible_area_ha"].isna().all()
    assert (artifact.loc[blank, "eligible_area_ha"] != 0).all()


def test_cell_artifact_weight_source_names_the_applied_weights() -> None:
    artifact = landbase.build_cell_artifact(_resolved())

    v3 = artifact[artifact["screen_case"] == landbase.DEFAULT_CASE]
    assert set(v3.loc[v3["coverage_status"] == landbase.STATUS_TENURE_COVERED, "weight_source"]) == {
        "tenure_2016_ecoprovince_managed_share+slope_gt30_ecoprovince_overlay"
    }
    assert set(
        v3.loc[
            v3["coverage_status"] == landbase.STATUS_NO_TENURE_COVERAGE, "weight_source"
        ]
    ) == {landbase.WEIGHT_SOURCE_NOT_APPLIED_TENURE}
    assert set(
        v3.loc[
            v3["coverage_status"] == landbase.STATUS_OUTSIDE_ECOPROVINCE, "weight_source"
        ]
    ) == {landbase.WEIGHT_SOURCE_NOT_APPLIED_ECOPROVINCE}


def test_cell_artifact_has_one_row_per_cell_and_case() -> None:
    resolved = _resolved()
    artifact = landbase.build_cell_artifact(resolved)

    assert len(artifact) == len(resolved) * len(landbase.LAND_BASE_CASES)
    assert artifact.duplicated(["cell_row", "cell_col", "screen_case"]).sum() == 0


def test_attach_block_screen_rejects_a_foreign_grid() -> None:
    grid = {"block_rows": 2, "block_cols": 2}
    screened = np.ones((2, 2), dtype=np.float64)
    cells = _cells()

    with pytest.raises(landbase.LandbaseError, match="not the same 990 m block grid"):
        landbase.attach_block_screen(cells, screened, grid)


def test_load_frame_cells_rejects_duplicate_grid_positions(tmp_path: Path) -> None:
    path = tmp_path / "cells.parquet"
    frame = _cells().drop(columns=["screened_merchantable_ha"])
    pd.concat([frame, frame.head(1)], ignore_index=True).to_parquet(path, index=False)

    with pytest.raises(landbase.LandbaseError, match="not unique"):
        landbase.load_frame_cells(path)


def _decomposition_fixture():
    grid = {"shape": (2, 3)}
    attribution = {
        "province_ids": np.array([[1, 1, 2], [1, 1, 2]], dtype=np.int32),
        "ecoprovince_ids": np.array([[1, 2, 1], [1, 1, 1]], dtype=np.int16),
        "province_names": {1: "AA", 2: "BB"},
    }
    screened = np.ones((2, 3), dtype=np.float64)
    treed = np.full((2, 3), 2.0, dtype=np.float64)
    share, slope, _available = _weight_tables()
    cells = pd.DataFrame(
        {
            "cell_row": [0, 0, 1],
            "cell_col": [0, 1, 0],
            "outside_ecoprovince": [False, False, True],
            "screened_merchantable_ha": [1.0, 1.0, 1.0],
            "area_ha": [1.0, 1.0, 1.0],
        }
    )
    block_base_ha = {
        landbase.SCREENED_BASE_COLUMN: screened,
        landbase.FRAME_TREED_BASE_COLUMN: treed,
    }
    return cells, block_base_ha, attribution, share, slope, grid


def test_decomposition_separates_the_two_delta_causes() -> None:
    cells, block_base_ha, attribution, share, slope, grid = _decomposition_fixture()

    decomposition = landbase.build_decomposition(
        cells, block_base_ha, attribution, share, slope, grid
    )
    parts = decomposition[landbase.ALTERNATIVE_CASE]

    assert parts["AA"]["outside_block_frame_ha"] == pytest.approx(0.5)
    assert parts["AA"]["outside_ecoprovince_ha"] == pytest.approx(0.5)
    assert parts["AA"]["base_area_basis_ha"] == pytest.approx(0.0)
    assert parts["AA"]["screened_outside_frame_ha"] == pytest.approx(1.0)
    assert np.isnan(parts["BB"]["outside_block_frame_ha"])
    assert np.isnan(parts["BB"]["base_area_basis_ha"])
    assert parts["BB"]["screened_outside_frame_ha"] == pytest.approx(2.0)


def test_decomposition_applies_the_slope_share_to_the_default_case() -> None:
    cells, block_base_ha, attribution, share, slope, grid = _decomposition_fixture()

    decomposition = landbase.build_decomposition(
        cells, block_base_ha, attribution, share, slope, grid
    )
    parts = decomposition[landbase.DEFAULT_CASE]

    assert parts["AA"]["outside_block_frame_ha"] == pytest.approx(0.5 * 0.9)
    assert parts["AA"]["outside_ecoprovince_ha"] == pytest.approx(0.5 * 0.9)


def test_decomposition_names_the_frame_treed_basis_of_the_permanent_case() -> None:
    cells, block_base_ha, attribution, share, slope, grid = _decomposition_fixture()

    decomposition = landbase.build_decomposition(
        cells, block_base_ha, attribution, share, slope, grid
    )
    parts = decomposition[landbase.PERMANENT_EXCLUSION_CASE]

    # The screen grid's treed area is 2.0 per block and the frame's own treed
    # area is 1.0 per cell, so the basis cause is exactly the difference on the
    # two assigned cells, weighted by the managed share.
    assert parts["AA"]["outside_block_frame_ha"] == pytest.approx(1.0)
    assert parts["AA"]["outside_ecoprovince_ha"] == pytest.approx(1.0)
    assert parts["AA"]["base_area_basis_ha"] == pytest.approx(0.5)
    assert parts["AA"]["screened_outside_frame_ha"] == pytest.approx(2.0)


def test_decomposition_ignores_empty_blocks_with_no_share_of_record() -> None:
    cells, block_base_ha, attribution, share, slope, grid = _decomposition_fixture()
    block_base_ha = {
        key: value.copy() for key, value in block_base_ha.items()
    }
    for value in block_base_ha.values():
        value[1, 2] = 0.0
    share = share.copy()
    share[2 * 1000 + 1] = np.nan

    decomposition = landbase.build_decomposition(
        cells, block_base_ha, attribution, share, slope, grid
    )
    parts = decomposition[landbase.ALTERNATIVE_CASE]

    assert np.isnan(parts["BB"]["outside_block_frame_ha"])
    assert parts["BB"]["screened_outside_frame_ha"] == pytest.approx(1.0)
    assert parts["AA"]["outside_block_frame_ha"] == pytest.approx(0.5)


def test_province_table_flags_uncovered_jurisdictions() -> None:
    resolved = _resolved()
    artifact = landbase.build_cell_artifact(resolved)
    cases = [definition["screen_case"] for definition in landbase.LAND_BASE_CASES]
    published = {case: pd.Series({"AA": 200.0, "BB": np.nan}) for case in cases}
    decomposition = {
        case: {
            province: {
                "outside_block_frame_ha": 0.0,
                "outside_ecoprovince_ha": 0.0,
                "base_area_basis_ha": 0.0,
                "screened_outside_frame_ha": 0.0,
            }
            for province in ("AA", "BB")
        }
        for case in cases
    }

    table = landbase.build_province_table(artifact, published, decomposition)
    uncovered = table[table["province"] == "BB"]

    assert (uncovered["coverage_status"] == landbase.STATUS_NO_TENURE_COVERAGE).all()
    assert uncovered["eligible_area_ha"].isna().all()
    assert uncovered["delta_vs_published_ha"].isna().all()
    assert (table["legal_thlb"] == False).all()
    assert set(table["screen_case"]) == set(cases)


def test_ecoprovince_table_carries_the_evidence_labels() -> None:
    artifact = landbase.build_cell_artifact(_resolved())

    table = landbase.build_ecoprovince_table(artifact)

    assert not table.empty
    assert table["model_estimate"].all()
    assert table["sensitivity_only"].all()
    assert not table["national_claim"].any()
    assert not table["policy_grade"].any()
    assert not table["supply_total_published"].any()
    assert not table["legal_thlb"].any()
    assert table["eligible_area_ha"].notna().any()


def _reproduced_v2() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "province": ["AA", "BB"],
            "ecoprovince": ["E1", "E2"],
            "ecoprovince_id": [1.0, 2.0],
            "screen_case": ["screen_core30", "screen_core30"],
            "operable_proxy_ha": [10.0, np.nan],
            "coverage_available": [True, False],
            "scanfi_forest_ha": [20.0, 30.0],
        }
    )


def test_emitted_reproduction_carries_the_evidence_labels() -> None:
    reproduced = _reproduced_v2()
    columns = list(reproduced.columns)

    labelled = landbase.label_reproduced_v2(reproduced)

    assert list(reproduced.columns) == columns
    assert list(labelled.columns)[: len(columns)] == columns
    assert labelled["model_estimate"].all()
    assert labelled["sensitivity_only"].all()
    assert not labelled["national_claim"].any()
    assert not labelled["policy_grade"].any()
    assert not labelled["supply_total_published"].any()
    assert labelled["operable_proxy_ha"].equals(reproduced["operable_proxy_ha"])


def test_emitted_reproduction_still_loads_through_the_published_v3_loader() -> None:
    """The labels ride on the emitted table and the v3 loader still reads it."""
    reproduced = _reproduced_v2()

    payload, frame = landbase.stage_reproduced_v2(reproduced)

    header = payload.decode("utf-8").splitlines()[0].split(",")
    for label in (
        "model_estimate",
        "sensitivity_only",
        "national_claim",
        "policy_grade",
        "supply_total_published",
    ):
        assert label in header
    assert list(frame.columns) == [
        "province",
        "ecoprovince",
        "ecoprovince_id",
        "v2_case",
        "operable_proxy_ha",
        "coverage_available",
    ]
    assert frame["v2_case"].tolist() == ["core30", "core30"]
    assert frame["operable_proxy_ha"].tolist()[0] == pytest.approx(10.0)
    assert np.isnan(frame["operable_proxy_ha"].tolist()[1])
    assert frame["coverage_available"].tolist() == [True, False]
