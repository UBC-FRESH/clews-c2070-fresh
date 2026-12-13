"""Per-tile WS4 rollup driver invariants (P10).

The synthetic tile below carries the same topology the real tiles carry: CC successors
that are fixed points of their own transition at reset age 0, one HarvestedVolume CC
product per track, and one feature row per track.  It is small enough that the whole
seed construction runs in milliseconds, and large enough that a positive sustainable
flat level exists.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "scripts/national/build_ws4_tile_rollup.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("build_ws4_tile_rollup", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rollup = _load_module()

ACCOUNTS = [
    "feature.Yield.managed.Total",
    "feature.Yield.thinned.Total",
    "feature.Yield.unmanaged.Total",
    "product.HarvestedVolume.managed.CC",
    "product.HarvestedVolume.managed.THIN",
    "product.HarvestedVolume.thinned.CC",
    "product.HarvestedVolume.thinned.THIN",
    "product.HarvestedVolume.unmanaged.CC",
    "product.HarvestedVolume.unmanaged.THIN",
    "product.Treated.managed.CC",
    "product.Treated.managed.THIN",
    "product.Treated.thinned.CC",
    "product.Treated.thinned.THIN",
    "product.Treated.unmanaged.CC",
    "product.Treated.unmanaged.THIN",
]

# (track, CC successor); every successor is a fixed point of its own transition.
TRANSITIONS = {1: 2, 2: 2, 3: 4, 4: 4}
HARVEST_ACCOUNT = {1: "unmanaged", 2: "managed", 3: "unmanaged", 4: "managed"}
FEATURE_ACCOUNT = {1: "unmanaged", 2: "managed", 3: "unmanaged", 4: "managed"}

TREATED_CURVE = 1
HARVEST_CURVE = 2
FEATURE_CURVE = 3


def _curves() -> pd.DataFrame:
    ages = np.arange(0.0, 601.0, 10.0)
    rows = []
    for curve_id, slope in ((TREATED_CURVE, 0.0), (HARVEST_CURVE, 1.0), (FEATURE_CURVE, 3.0)):
        for age in ages:
            rows.append({"curve_id": curve_id, "x": float(age), "y": float(1.0 + slope * age)})
    return pd.DataFrame(rows)


def write_tile(dataset: Path, *, blocks: int = 40) -> Path:
    """Write a synthetic compiled tile and return its dataset directory."""
    dataset.mkdir(parents=True, exist_ok=True)
    tracks = pd.DataFrame(
        [{"track_id": track, "name": f"track-{track}"} for track in sorted(TRANSITIONS)]
    )
    treatments = pd.DataFrame(
        [
            {
                "track_id": track,
                "begin": 40,
                "end": 1000,
                "treatment": "CC",
                "new_track": successor,
                "offset": 0,
                "retain": 0,
            }
            for track, successor in sorted(TRANSITIONS.items())
        ]
    )
    products = pd.DataFrame(
        [
            row
            for track in sorted(TRANSITIONS)
            for row in (
                {
                    "track_id": track,
                    "treatment": "CC",
                    "label": f"product.HarvestedVolume.{HARVEST_ACCOUNT[track]}.CC",
                    "curve_id": HARVEST_CURVE,
                },
                {
                    "track_id": track,
                    "treatment": "CC",
                    "label": f"product.Treated.{HARVEST_ACCOUNT[track]}.CC",
                    "curve_id": TREATED_CURVE,
                },
            )
        ]
    )
    features = pd.DataFrame(
        [
            {
                "track_id": track,
                "label": f"feature.Yield.{FEATURE_ACCOUNT[track]}.Total",
                "curve_id": FEATURE_CURVE,
            }
            for track in sorted(TRANSITIONS)
        ]
    )
    accounts = pd.DataFrame(
        [
            {"group": "_ALL_", "attribute": account, "account": account, "sum": 1.0}
            for account in ACCOUNTS
        ]
    )

    fragments = []
    block_rows = []
    for block in range(1, blocks + 1):
        track = 1 if block % 2 else 3
        age = 40 + 4 * block
        for fragment in range(2):
            fragments.append(
                {
                    "fragment_id": len(fragments) + 1,
                    "block_id": block,
                    "area_ha": 5.0,
                    "age": age,
                    "track_id": track,
                }
            )
        block_rows.append({"block_id": block, "track_id": track, "offset": age, "area_ha": 10.0})

    pd.DataFrame(fragments).to_parquet(dataset / "fragments.parquet", index=False)
    pd.DataFrame(block_rows).to_parquet(dataset / "blocks.parquet", index=False)
    tracks.to_parquet(dataset / "tracks.parquet", index=False)
    treatments.to_parquet(dataset / "treatments.parquet", index=False)
    features.to_parquet(dataset / "features.parquet", index=False)
    products.to_parquet(dataset / "products.parquet", index=False)
    accounts.to_parquet(dataset / "accounts.parquet", index=False)
    _curves().to_parquet(dataset / "curves.parquet", index=False)
    return dataset


@pytest.fixture(scope="module")
def tile_dataset(tmp_path_factory) -> Path:
    return write_tile(tmp_path_factory.mktemp("tile") / "dataset")


@pytest.fixture(scope="module")
def model(tile_dataset: Path):
    return rollup.RotationModel(rollup.read_tile_tables(tile_dataset))


@pytest.fixture(scope="module")
def seed(model):
    return rollup.build_seed(model)


# ------------------------------------------------------------------ dataset verification


def test_expected_accounts_are_required(tile_dataset: Path, tmp_path: Path) -> None:
    tables = rollup.read_tile_tables(tile_dataset)
    dropped = tables.accounts[tables.accounts["account"] != rollup.THINNED_CC]
    with pytest.raises(rollup.TileError, match="missing the expected accounts"):
        rollup.RotationModel(
            rollup.TileTables(**{**tables.__dict__, "accounts": dropped.reset_index(drop=True)})
        )


def test_non_fixed_point_successor_is_rejected(tile_dataset: Path) -> None:
    tables = rollup.read_tile_tables(tile_dataset)
    treatments = tables.treatments.copy()
    treatments.loc[treatments["track_id"] == 1, "new_track"] = 3
    with pytest.raises(rollup.TileError, match="not a fixed point"):
        rollup.RotationModel(
            rollup.TileTables(**{**tables.__dict__, "treatments": treatments})
        )


def test_seed_is_deterministic(model, seed) -> None:
    again = rollup.build_seed(model)
    assert list(seed.schedule.itertuples(index=False, name=None)) == list(
        again.schedule.itertuples(index=False, name=None)
    )
    assert seed.max_sustainable_flat_total == again.max_sustainable_flat_total


def test_seed_allows_repeated_harvests(seed) -> None:
    counts = seed.schedule.groupby("block_id").size()
    assert counts.max() > 1, "a rotation-aware seed must schedule more than one entry per block"
    assert seed.entries_per_block > 1.0


# ------------------------------------------------------------------------ target writing


def test_targets_are_the_corrected_62_row_form(seed) -> None:
    rows = rollup.build_target_rows(seed)
    rollup.validate_target_rows(rows, seed.reference_balance)
    assert len(rows) == 62
    assert all(row["priority"] == 1 for row in rows)
    assert [row for row in rows if row["flow"] == "even"] == [
        row for row in rows if row["flow"] == "even" and row["account"] == rollup.UNMANAGED_CC
    ]
    assert sum(1 for row in rows if row["flow"] == "ndy") == 1


def test_written_targets_round_trip_as_yaml(seed, tmp_path: Path) -> None:
    yaml = pytest.importorskip("yaml")
    rows = rollup.build_target_rows(seed)
    path = tmp_path / "targets.yaml"
    rollup.write_targets_file(path, rows, seed.reference_balance)

    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))["targets"]
    assert len(parsed) == len(rows)
    assert [row["account"] for row in parsed] == [row["account"] for row in rows]
    assert [row["period"] for row in parsed] == [row["period"] for row in rows]
    assert [row["flow"] for row in parsed] == [row["flow"] for row in rows]
    assert [row["minimum"] for row in parsed] == [row["minimum"] for row in rows]
    assert all(row["maximum"] is None for row in parsed if row["flow"] == "")
    assert parsed[0]["priority"] == 1
    assert parsed[0]["active"] is True
    ndy = parsed[-1]
    assert ndy["account"] == rollup.STOCK_ACCOUNT
    assert ndy["flow_start_period"] == 16 and ndy["flow_end_period"] == 20


def test_band_row_on_zero_reference_account_is_rejected(seed) -> None:
    rows = rollup.build_target_rows(seed)
    rows.append(rollup.band_row(rollup.MANAGED_CC, "an illegal band on a zero balance"))
    with pytest.raises(rollup.TargetsError, match="makes the objective infinite"):
        rollup.validate_target_rows(rows, seed.reference_balance)


def test_targets_writer_rejects_band_on_zero_reference_account(seed, tmp_path: Path) -> None:
    rows = rollup.build_target_rows(seed)
    rows.append(rollup.band_row(rollup.THINNED_CC, "an illegal band on a zero balance"))
    path = tmp_path / "targets.yaml"
    with pytest.raises(rollup.TargetsError, match="makes the objective infinite"):
        rollup.write_targets_file(path, rows, seed.reference_balance)
    assert not path.exists()


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda row: row.update(maximum=100.0), "caps harvest entries"),
        (lambda row: row.update(max_entries=2), "constraint key"),
        (lambda row: row.update(account="product.Treated.unmanaged.CC"), "not a harvest"),
        (lambda row: row.update(flow="even", minimum=-100.0, maximum=0.0), "symmetric shape band"),
        (lambda row: row.update(priority=2), "priority 1"),
    ],
)
def test_targets_writer_rejects_rotation_constraining_target(seed, mutate, message) -> None:
    rows = rollup.build_target_rows(seed)
    mutate(rows[0])
    with pytest.raises(rollup.TargetsError, match=message):
        rollup.validate_target_rows(rows, seed.reference_balance)


def test_writable_window_pull_rule(model, seed) -> None:
    window = seed.per_account_window[rollup.MANAGED_CC]
    assert window[0] == 5, "no block can reach a managed successor before offset 40"
    assert window[-1] == rollup.PERIODS

    literal = rollup.bisect_max_sustainable(
        model,
        model.initial_standing(),
        seed.one_shot_envelope * 4.0,
        focus=rollup.CC_ACCOUNTS.index(rollup.MANAGED_CC),
        setup_target=seed.max_sustainable_flat_total,
    )
    assert literal == 0.0, "the literal all-20-period rule is structurally zero for this account"

    level = seed.per_account_level[rollup.MANAGED_CC]
    assert level > 0.0
    pull = round(level * rollup.PULL_FACTOR, 1)
    rows = [
        row
        for row in rollup.build_target_rows(seed)
        if row["account"] == rollup.MANAGED_CC and row["flow"] == ""
    ]
    assert len(rows) == rollup.PERIODS
    assert {row["minimum"] for row in rows} == {pull}


def test_unwritable_account_pulls_zero(seed) -> None:
    assert seed.per_account_window[rollup.THINNED_CC] == []
    assert seed.per_account_level[rollup.THINNED_CC] == 0.0


# ---------------------------------------------------------------------------- optimize


def test_optimize_command_uses_the_state_lane(tmp_path: Path) -> None:
    command = rollup.optimize_command(
        ws4=Path("/usr/bin/ws4"),
        dataset=tmp_path / "dataset",
        targets=tmp_path / "targets.yaml",
        seed=tmp_path / "seed.csv",
        out=tmp_path / "run",
    )
    assert command[1] == "optimize"
    for flag, value in (
        ("--years", "200"),
        ("--iterations", "200"),
        ("--seed", "1"),
        ("--threads", "1"),
        ("--time-limit", "01:00:00"),
        ("--lns-weight", "0.2"),
        ("--lns-destroy", "0.1"),
        ("--lns-max-destroy", "64"),
    ):
        assert command[command.index(flag) + 1] == value
    assert "--initial-schedule" in command
    for forbidden in rollup.FORBIDDEN_OPTIMIZE_FLAGS:
        assert forbidden not in command


def test_forbidden_flag_is_refused() -> None:
    with pytest.raises(rollup.TileError, match="state engine refuses"):
        rollup.validate_optimize_command(["ws4", "optimize", "--warm-cache", "true"])


# ------------------------------------------------------------------------- memory guard


def test_memory_guard_refuses_below_the_multiple() -> None:
    required = rollup.DEFAULT_MEMORY_GUARD_FACTOR * rollup.DEFAULT_TILE_PEAK_GIB * rollup.GIB
    assert not rollup.memory_guard_allows(int(required) - 1)
    assert rollup.memory_guard_allows(int(required))


# --------------------------------------------------------------------------- resumable


def _record(**overrides) -> dict:
    record = {
        "tile": "T1",
        "run_status": rollup.RUN_STATUS_VALID,
        "exact_match": True,
        "target_account_non_finite": 0,
        **rollup.LABELS,
        "source_tile": "T1",
    }
    record.update(overrides)
    return record


def test_resumability_skips_only_a_valid_record(tmp_path: Path) -> None:
    path = tmp_path / "T1.json"
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps(_record()), encoding="utf-8")
    assert rollup.should_skip(path, force=False)
    assert not rollup.should_skip(path, force=True)

    path.write_text(json.dumps(_record(run_status=rollup.RUN_STATUS_INVALID)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text("{not json", encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps(_record(exact_match=False)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps({k: v for k, v in _record().items() if k != "policy_grade"}), "utf-8")
    assert not rollup.should_skip(path, force=False)


# ------------------------------------------------------------------------------ rollup


def _tile_record(tile: str, unmanaged: float, managed: float, status: str) -> dict:
    per_account = {
        rollup.UNMANAGED_CC: [unmanaged] * rollup.PERIODS,
        rollup.MANAGED_CC: [managed] * rollup.PERIODS,
        rollup.THINNED_CC: [0.0] * rollup.PERIODS,
    }
    totals = [unmanaged + managed] * rollup.PERIODS
    return rollup.labelled(
        {
            "tile": tile,
            "per_period_account_values": per_account,
            "per_period_total_m3": totals,
            "blocks": 10,
            "fragments": 20,
            "area_ha": 100.0,
            "entries_per_block": 2.0,
        },
        source_tile=tile,
        run_status=status,
    )


def test_rollup_sums_per_period_per_account() -> None:
    records = [
        _tile_record("A", 100.0, 10.0, rollup.RUN_STATUS_VALID),
        _tile_record("B", 250.0, 40.0, rollup.RUN_STATUS_VALID),
        _tile_record("C", 999.0, 999.0, rollup.RUN_STATUS_FAILED),
    ]
    frame = rollup.rollup_frame(records)
    assert len(frame) == rollup.PERIODS * len(rollup.CC_ACCOUNTS)

    unmanaged = frame[frame["account"] == rollup.UNMANAGED_CC].sort_values("period")
    assert unmanaged["value_m3"].tolist() == [350.0] * rollup.PERIODS
    managed = frame[frame["account"] == rollup.MANAGED_CC].sort_values("period")
    assert managed["value_m3"].tolist() == [50.0] * rollup.PERIODS
    assert (unmanaged["tile_count"] == 2).all(), "an invalid tile must not contribute"

    summary = rollup.rollup_summary(records)
    assert summary["tiles_valid"] == 2
    assert summary["total_blocks"] == 20
    assert summary["total_fragments"] == 40
    assert summary["total_area_ha"] == 200.0
    assert summary["per_period_total_m3"] == [400.0] * rollup.PERIODS


def test_every_emitted_row_carries_the_labels() -> None:
    records = [_tile_record("A", 100.0, 10.0, rollup.RUN_STATUS_VALID)]
    frame = rollup.rollup_frame(records)
    for column in (*rollup.LABEL_COLUMNS, "source_tile", "run_status"):
        assert column in frame.columns
    for row in frame.to_dict("records"):
        assert row["evidence_label"] == "model_estimate"
        assert row["model_estimate"] is True
        assert row["sensitivity_only"] is True
        assert row["national_claim"] is False
        assert row["policy_grade"] is False
        assert row["supply_total_published"] is False
        assert row["source_tile"] == rollup.ROLLUP_SOURCE_TILE
        assert row["run_status"] == "complete"

    summary = rollup.rollup_summary(records)
    for column in (*rollup.LABEL_COLUMNS, "source_tile", "run_status"):
        assert column in summary
    assert summary["national_claim"] is False
    assert summary["supply_total_published"] is False
