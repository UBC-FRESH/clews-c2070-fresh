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


def test_targets_are_the_corrected_61_row_form(seed) -> None:
    rows = rollup.build_target_rows(seed)
    rollup.validate_target_rows(rows, seed.reference_balance)
    assert len(rows) == 61
    assert all(row["priority"] == 1 for row in rows)
    assert [row for row in rows if row["flow"] == "even"] == [], (
        "a per-account band cannot constrain the total's shape, so no band row is written"
    )
    assert sum(1 for row in rows if row["flow"] == "") == rollup.PERIODS * len(rollup.CC_ACCOUNTS)
    assert sum(1 for row in rows if row["flow"] == "ndy") == 1


def test_reference_balance_is_each_accounts_own_period1(seed) -> None:
    """The reference balance is the account's own period-1 value, never the estate total."""
    for account in rollup.CC_ACCOUNTS:
        assert seed.reference_balance[account] == seed.per_account_realized[account][0]
    assert seed.reference_balance[rollup.UNMANAGED_CC] != seed.totals[0], (
        "period 1 of the flat-total seed is entirely unmanaged, so its total is not the "
        "account's own value"
    )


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


# --------------------------------------------------------------------- acceptance gate


def write_run_dir(
    run_dir: Path,
    per_period_total: list[float],
    *,
    exact_match: bool = True,
    objective: float | None = 1.0,
) -> Path:
    """Write the three files ``read_run_metrics`` reads, with the total on the unmanaged account."""
    run_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, value in enumerate(per_period_total):
        offset = index * rollup.PERIOD_YEARS
        rows.append({"offset": offset, "account": rollup.UNMANAGED_CC, "value": value})
        for account in (rollup.MANAGED_CC, rollup.THINNED_CC):
            rows.append({"offset": offset, "account": account, "value": 0.0})
    for period in range(rollup.NDY_START_PERIOD - 1, rollup.NDY_END_PERIOD + 1):
        rows.append(
            {
                "offset": period * rollup.PERIOD_YEARS - 1,
                "account": rollup.STOCK_ACCOUNT,
                "value": 1000.0,
            }
        )
    pd.DataFrame(rows).to_csv(run_dir / "account_values.csv", index=False)
    pd.DataFrame([{"block_id": 1, "treatment": "CC", "offset": 0}]).to_csv(
        run_dir / "schedule.csv", index=False
    )
    (run_dir / "state-watch.json").write_text(
        json.dumps(
            {
                "exact_match": exact_match,
                "objective": objective,
                "verified_objective": objective,
                "seed_blocks": 1,
                "seed_dropped": 0,
                "elapsed": 1.0,
            }
        ),
        encoding="utf-8",
    )
    return run_dir


def _metrics(**overrides) -> dict:
    metrics = {
        "exact_match": True,
        "target_account_non_finite": 0,
        "objective_finite": True,
        "max_abs_deviation_from_period1_pct": 0.0,
        "band_limit_pct": rollup.BAND_PCT,
    }
    metrics.update(overrides)
    return metrics


def test_off_band_run_is_never_reported_valid(seed, tmp_path: Path) -> None:
    """A 94.26% deviation from period 1 is ``valid_off_band``, exactly as L11-SK-S22 realized."""
    per_period = [1000.0] * rollup.PERIODS
    per_period[5] = 1942.6
    metrics = rollup.read_run_metrics(
        write_run_dir(tmp_path / "run", per_period), seed=seed, target_rows=61
    )
    assert metrics["max_abs_deviation_from_period1_pct"] == pytest.approx(94.26)
    assert rollup.classify_run(metrics) == rollup.RUN_STATUS_OFF_BAND
    assert rollup.classify_run(metrics) != rollup.RUN_STATUS_VALID


def test_in_band_run_is_valid(seed, tmp_path: Path) -> None:
    per_period = [1000.0] * rollup.PERIODS
    per_period[5] = 1022.37
    metrics = rollup.read_run_metrics(
        write_run_dir(tmp_path / "run", per_period), seed=seed, target_rows=61
    )
    assert metrics["max_abs_deviation_from_period1_pct"] == pytest.approx(2.237)
    assert rollup.classify_run(metrics) == rollup.RUN_STATUS_VALID


def test_configured_band_limit_is_recorded_and_honoured(seed, tmp_path: Path) -> None:
    per_period = [1000.0] * rollup.PERIODS
    per_period[5] = 1075.0
    run_dir = write_run_dir(tmp_path / "run", per_period)
    metrics = rollup.read_run_metrics(run_dir, seed=seed, target_rows=61)
    assert metrics["band_limit_pct"] == rollup.BAND_PCT == 5.0
    assert rollup.classify_run(metrics) == rollup.RUN_STATUS_OFF_BAND

    wider = rollup.read_run_metrics(run_dir, seed=seed, target_rows=61, band_pct=7.5)
    assert wider["band_limit_pct"] == 7.5
    assert rollup.classify_run(wider) == rollup.RUN_STATUS_VALID


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"exact_match": False}, "the replay does not match"),
        ({"objective_finite": False}, "the objective is not finite"),
        ({"target_account_non_finite": 1}, "a target account is not finite"),
    ],
)
def test_broken_replay_or_finiteness_is_invalid(overrides, reason) -> None:
    assert rollup.classify_run(_metrics(**overrides)) == rollup.RUN_STATUS_INVALID, reason


def test_broken_run_is_invalid_whatever_the_band_says(seed, tmp_path: Path) -> None:
    per_period = [1000.0] * rollup.PERIODS
    mismatch = rollup.read_run_metrics(
        write_run_dir(tmp_path / "mismatch", per_period, exact_match=False),
        seed=seed,
        target_rows=61,
    )
    assert rollup.classify_run(mismatch) == rollup.RUN_STATUS_INVALID

    no_objective = rollup.read_run_metrics(
        write_run_dir(tmp_path / "no-objective", per_period, objective=None),
        seed=seed,
        target_rows=61,
    )
    assert rollup.classify_run(no_objective) == rollup.RUN_STATUS_INVALID


def test_run_without_band_evidence_is_never_valid() -> None:
    assert rollup.classify_run(_metrics(band_limit_pct=None)) == rollup.RUN_STATUS_OFF_BAND
    assert (
        rollup.classify_run(_metrics(max_abs_deviation_from_period1_pct=None))
        == rollup.RUN_STATUS_OFF_BAND
    )


def test_off_band_record_carries_the_band_limit_and_the_deviation(
    tile_dataset: Path, seed, tmp_path: Path, monkeypatch
) -> None:
    """The per-tile record for an off-band run reports it, and says so in its own status."""
    per_period = [1000.0] * rollup.PERIODS
    per_period[5] = 1942.6

    def fake_run(command: list[str], log_path: Path) -> tuple[int, float, int]:
        write_run_dir(Path(command[command.index("--out") + 1]), per_period)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("", encoding="utf-8")
        return 0, 1.0, 1024

    monkeypatch.setattr(rollup, "run_with_rusage", fake_run)
    outcome = rollup.process_tile(
        tile_dataset.parent.name,
        tiles_root=tile_dataset.parent.parent,
        out=tmp_path / "out",
        ws4=Path("/nonexistent/ws4"),
        force=False,
        tile_peak_gib=0.0,
    )
    record = outcome.record
    assert record["run_status"] == rollup.RUN_STATUS_OFF_BAND
    assert record["band_limit_pct"] == rollup.BAND_PCT
    assert record["max_abs_deviation_from_period1_pct"] == pytest.approx(94.26)
    assert record["seed_reference_balance"] == {
        account: seed.per_account_realized[account][0] for account in rollup.CC_ACCOUNTS
    }
    assert not rollup.record_is_valid(record)


def test_every_record_carries_the_band_limit_even_without_a_run(tmp_path: Path) -> None:
    """A tile the memory guard refuses still records the band limit its run would be judged on."""
    outcome = rollup.process_tile(
        "T1",
        tiles_root=tmp_path / "tiles",
        out=tmp_path / "out",
        ws4=Path("/nonexistent/ws4"),
        force=False,
        tile_peak_gib=1e9,
    )
    assert outcome.record["run_status"] == rollup.RUN_STATUS_REFUSED
    assert outcome.record["band_limit_pct"] == rollup.BAND_PCT
    assert "max_abs_deviation_from_period1_pct" in outcome.record


# ------------------------------------------------------------------------- memory guard


def test_default_tile_peak_covers_the_measured_i18_peak() -> None:
    """The assumed peak must stay above the largest tile peak anyone has measured.

    ``I18-MB-S12`` (520,116 blocks) peaked at 35.795 GiB, which the previous 35.5 GiB default was
    already under.  Raise this deliberately, with a new measurement — never to make a refusal go
    away.
    """
    measured_i18_mb_s12_peak_gib = 35.795
    assert rollup.DEFAULT_TILE_PEAK_GIB == 40.0
    assert rollup.DEFAULT_TILE_PEAK_GIB > measured_i18_mb_s12_peak_gib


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
        "band_limit_pct": rollup.BAND_PCT,
        "max_abs_deviation_from_period1_pct": 2.237,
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

    path.write_text(json.dumps(_record(run_status=rollup.RUN_STATUS_OFF_BAND)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text("{not json", encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps(_record(exact_match=False)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps({k: v for k, v in _record().items() if k != "policy_grade"}), "utf-8")
    assert not rollup.should_skip(path, force=False)


def test_a_record_outside_the_band_is_not_kept_even_when_it_says_valid(tmp_path: Path) -> None:
    """L11-SK-S22's record says ``valid`` with a 94.26% deviation; a resumed campaign re-runs it."""
    path = tmp_path / "T1.json"
    path.write_text(json.dumps(_record(max_abs_deviation_from_period1_pct=94.26)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(json.dumps(_record(band_limit_pct=None)), encoding="utf-8")
    assert not rollup.should_skip(path, force=False)

    path.write_text(
        json.dumps({k: v for k, v in _record().items() if k != "band_limit_pct"}), encoding="utf-8"
    )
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


def test_off_band_tile_does_not_reach_the_rollup() -> None:
    records = [
        _tile_record("A", 100.0, 10.0, rollup.RUN_STATUS_VALID),
        _tile_record("B", 250.0, 40.0, rollup.RUN_STATUS_OFF_BAND),
    ]
    frame = rollup.rollup_frame(records)
    unmanaged = frame[frame["account"] == rollup.UNMANAGED_CC]
    assert unmanaged["value_m3"].tolist() == [100.0] * rollup.PERIODS
    assert (unmanaged["tile_count"] == 1).all()
    assert rollup.rollup_summary(records)["tiles_valid"] == 1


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
