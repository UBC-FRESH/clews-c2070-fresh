"""Regression tests for the national ecodistrict composition front end."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from workflows.national.rsyc_ecodistrict_front_end import cli
from workflows.national.rsyc_ecodistrict_front_end.artifacts import (
    _input_records,
    _verification_failures,
)
from workflows.national.rsyc_ecodistrict_front_end.build import (
    DEFAULT_AREA_FRAME,
    DEFAULT_DURABLE_REPORT,
    DEFAULT_ECOPROVINCE_FRAME,
    DEFAULT_ECOSTRAT,
    DEFAULT_MODELS,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TILE_METADATA,
    BuildConfig,
    BuildError,
    path_is_inside,
    require_safe_limited_run,
)
from workflows.national.rsyc_ecodistrict_front_end.inputs import AreaCell
from workflows.national.rsyc_ecodistrict_front_end.resolve import (
    REVERSAL_PREDICATE,
    resolve_model,
)

INPUTS_PRESENT = all(
    path.exists()
    for path in (
        DEFAULT_AREA_FRAME,
        DEFAULT_ECOPROVINCE_FRAME,
        DEFAULT_ECOSTRAT,
        DEFAULT_MODELS,
        DEFAULT_TILE_METADATA,
    )
)


def _cell(target_species: str = "PINU.BAN") -> AreaCell:
    return AreaCell(
        cell_key=f"ecodistrict:4.1:193:NT|{target_species}",
        curve_key=f"ecodistrict:193|{target_species}",
        unit_id="4.1:193:NT",
        province="NT",
        ecodistrict_id=193,
        ecodistrict="North Treeline",
        ecoregion="Mackenzie Foothills North",
        ecoprovince="Mackenzie Foothills",
        ecozone="Taiga Plains",
        ecodistrict_key=(
            "Taiga Plains/Mackenzie Foothills/Mackenzie Foothills North/North Treeline"
        ),
        ecoregion_key="Taiga Plains/Mackenzie Foothills/Mackenzie Foothills North",
        ecoprovince_key="Taiga Plains/Mackenzie Foothills",
        ecozone_key="Taiga Plains",
        scanfi_class="jackPine",
        target_species=target_species,
        species_kind="species",
        species_group="pine",
        area_ha=100.0,
        crown_closure_area_ha=50.0,
        forest_area_ha=1000.0,
        area_fraction_of_forest=0.1,
        basis="scanfi_jackPine_crown_closure_normalised",
        allocation_fraction=1.0,
        confidence="high",
    )


def _model(model_id: str, strata_id: str, species: str) -> dict[str, Any]:
    return {
        "model_id": model_id,
        "strata_id": strata_id,
        "species": species,
        "b1": 166.0,
        "b2": 0.029,
        "b3": 1.03,
        "b4": 0.0006,
        "n_obs": 1000.0,
        "n_units": 100.0,
    }


def _sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(paths: list[Path]) -> dict[str, str | None]:
    return {str(path): _sha256(path) for path in paths}


PRODUCTION_ARTIFACTS = [
    DEFAULT_OUTPUT_DIR / name
    for name in ("curves.json", "curve_metadata.csv", "summary.json", "REPORT.md")
]
WATCHED_PRODUCTION_PATHS = [*PRODUCTION_ARTIFACTS, DEFAULT_DURABLE_REPORT]


@pytest.fixture(scope="module")
def limited_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, str | None]]:
    """Run one real limited build into a scratch directory, once per module."""
    if not INPUTS_PRESENT:
        pytest.skip("national RSYC/SCANFI inputs are not materialised")
    output_dir = tmp_path_factory.mktemp("limited")
    before = _snapshot(WATCHED_PRODUCTION_PATHS)
    assert cli.main(["--limit", "1", "--output-dir", str(output_dir)]) == 0
    return output_dir, before


# --- limit guard -----------------------------------------------------------


def test_path_is_inside_matches_the_production_tree() -> None:
    assert path_is_inside(DEFAULT_OUTPUT_DIR, DEFAULT_OUTPUT_DIR)
    assert path_is_inside(DEFAULT_OUTPUT_DIR / "scratch", DEFAULT_OUTPUT_DIR)
    assert path_is_inside(
        Path("data/derived/national/rsyc_ecodistrict_front_end_v1"),
        DEFAULT_OUTPUT_DIR,
    )
    assert not path_is_inside(Path("/tmp/scratch"), DEFAULT_OUTPUT_DIR)


def test_limited_run_refuses_the_production_output_dir() -> None:
    with pytest.raises(BuildError, match="production output directory"):
        require_safe_limited_run(BuildConfig(limit=1))


def test_limited_run_refuses_a_relative_production_output_dir() -> None:
    """A relative path must not smuggle a limited run into production."""
    config = BuildConfig(
        limit=1,
        output_dir=Path("data/derived/national/rsyc_ecodistrict_front_end_v1"),
        durable_report_path=None,
    )
    with pytest.raises(BuildError, match="production output directory"):
        require_safe_limited_run(config)


def test_limited_run_refuses_a_directory_inside_production() -> None:
    config = BuildConfig(
        limit=1,
        output_dir=DEFAULT_OUTPUT_DIR / "scratch",
        durable_report_path=None,
    )
    with pytest.raises(BuildError, match="production output directory"):
        require_safe_limited_run(config)


def test_limited_run_refuses_any_durable_report() -> None:
    config = BuildConfig(
        limit=1,
        output_dir=Path("/tmp/opencode/does-not-matter"),
        durable_report_path=DEFAULT_DURABLE_REPORT,
    )
    with pytest.raises(BuildError, match="durable report"):
        require_safe_limited_run(config)


def test_limited_run_allows_a_scratch_directory(tmp_path: Path) -> None:
    require_safe_limited_run(
        BuildConfig(limit=1, output_dir=tmp_path, durable_report_path=None)
    )


def test_unlimited_run_may_use_production_paths() -> None:
    require_safe_limited_run(BuildConfig())


def test_cli_limit_requires_an_explicit_output_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[BuildConfig] = []
    monkeypatch.setattr(cli, "build_dataset", lambda config: calls.append(config))
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--limit", "5"])
    assert exit_info.value.code == 2
    assert calls == []


def test_cli_limit_refuses_the_production_output_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[BuildConfig] = []
    monkeypatch.setattr(cli, "build_dataset", lambda config: calls.append(config))
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--limit", "5", "--output-dir", str(DEFAULT_OUTPUT_DIR)])
    assert exit_info.value.code == 2
    assert calls == []


def test_cli_limit_forces_no_durable_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: list[BuildConfig] = []
    monkeypatch.setattr(
        cli, "build_dataset", lambda config: captured.append(config) or _summary()
    )
    assert cli.main(["--limit", "5", "--output-dir", str(tmp_path)]) == 0
    assert len(captured) == 1
    config = captured[0]
    assert config.limit == 5
    assert config.output_dir == tmp_path
    assert config.durable_report_path is None


def test_limited_build_cannot_touch_production_artifacts(
    limited_run: tuple[Path, dict[str, str | None]],
) -> None:
    """A limited run writes only its scratch directory."""
    output_dir, before = limited_run
    assert _snapshot(WATCHED_PRODUCTION_PATHS) == before
    assert (output_dir / "curves.json").exists()
    assert (output_dir / "curve_metadata.csv").exists()
    assert (output_dir / "summary.json").exists()
    assert (output_dir / "REPORT.md").exists()


# --- substitute predicate --------------------------------------------------


def test_direct_ecodistrict_key_has_no_substitute() -> None:
    cell = _cell()
    index = {
        ("ecodistrict", cell.ecodistrict_key, "PINU.BAN"): _model(
            "ecodistrict_exact", cell.ecodistrict_key, "PINU.BAN"
        ),
        ("ecodistrict", cell.ecodistrict_key, "coniferous"): _model(
            "ecodistrict_group", cell.ecodistrict_key, "coniferous"
        ),
    }
    choice = resolve_model(cell, index)
    assert choice.evidence_tier == "ecodistrict_direct"
    assert choice.ecodistrict_substitute is None
    assert choice.prefers_coarser_own_label is False


def test_label_substitution_key_has_no_substitute() -> None:
    cell = _cell()
    index = {
        ("ecodistrict", cell.ecodistrict_key, "coniferous"): _model(
            "ecodistrict_group", cell.ecodistrict_key, "coniferous"
        ),
    }
    choice = resolve_model(cell, index)
    assert choice.evidence_tier == "ecodistrict_label_substitution"
    assert choice.ecodistrict_substitute is None
    assert choice.prefers_coarser_own_label is False


def test_hierarchy_fallback_records_the_passed_over_model() -> None:
    cell = _cell()
    index = {
        ("ecoregion", cell.ecoregion_key, "PINU.BAN"): _model(
            "ecoregion_exact", cell.ecoregion_key, "PINU.BAN"
        ),
        ("ecodistrict", cell.ecodistrict_key, "coniferous"): _model(
            "ecodistrict_group", cell.ecodistrict_key, "coniferous"
        ),
    }
    choice = resolve_model(cell, index)
    assert choice.evidence_tier == "hierarchy_fallback_own_label"
    assert choice.prefers_coarser_own_label is True
    assert choice.ecodistrict_substitute is not None
    assert choice.ecodistrict_substitute.model_id == "ecodistrict_group"
    assert choice.ecodistrict_substitute.label == "coniferous"


def test_hierarchy_fallback_without_a_substitute_stays_empty() -> None:
    """The field means "passed over"; nothing passed over means no value."""
    cell = _cell()
    index = {
        ("ecozone", cell.ecozone_key, "PINU.BAN"): _model(
            "ecozone_exact", cell.ecozone_key, "PINU.BAN"
        ),
    }
    choice = resolve_model(cell, index)
    assert choice.evidence_tier == "hierarchy_fallback_own_label"
    assert choice.prefers_coarser_own_label is True
    assert choice.ecodistrict_substitute is None


def test_reversal_predicate_matches_the_evidence_tier() -> None:
    cell = _cell()
    cases = [
        {
            ("ecodistrict", cell.ecodistrict_key, "PINU.BAN"): _model(
                "a", cell.ecodistrict_key, "PINU.BAN"
            )
        },
        {
            ("ecodistrict", cell.ecodistrict_key, "coniferous"): _model(
                "b", cell.ecodistrict_key, "coniferous"
            )
        },
        {
            ("ecoregion", cell.ecoregion_key, "PINU.BAN"): _model(
                "c", cell.ecoregion_key, "PINU.BAN"
            ),
            ("ecodistrict", cell.ecodistrict_key, "coniferous"): _model(
                "d", cell.ecodistrict_key, "coniferous"
            ),
        },
    ]
    assert REVERSAL_PREDICATE == 'evidence_tier == "hierarchy_fallback_own_label"'
    for index in cases:
        choice = resolve_model(cell, index)
        assert choice.prefers_coarser_own_label == (
            choice.evidence_tier == "hierarchy_fallback_own_label"
        )


# --- input hashes ----------------------------------------------------------


def test_input_records_hash_and_size(tmp_path: Path) -> None:
    paths = {
        "area_frame": tmp_path / "area.csv",
        "ecoprovince_frame": tmp_path / "province.csv",
        "ecostrat": tmp_path / "ecostrat.gpkg",
        "models": tmp_path / "models.zip",
        "tile_metadata": tmp_path / "tile.csv",
    }
    for index, path in enumerate(paths.values()):
        path.write_bytes(b"input-%d" % index)
    config = BuildConfig(
        area_frame_path=paths["area_frame"],
        ecoprovince_frame_path=paths["ecoprovince_frame"],
        ecostrat_path=paths["ecostrat"],
        models_path=paths["models"],
        tile_metadata_path=paths["tile_metadata"],
        output_dir=tmp_path / "out",
        durable_report_path=None,
    )
    records = _input_records(config)
    assert set(records) == set(paths)
    for name, path in paths.items():
        payload = path.read_bytes()
        assert records[name]["path"] == str(path)
        assert records[name]["bytes"] == len(payload)
        assert records[name]["sha256"] == hashlib.sha256(payload).hexdigest()


def test_limited_summary_records_input_hashes(
    limited_run: tuple[Path, dict[str, str | None]],
) -> None:
    output_dir, _before = limited_run
    summary = json.loads((output_dir / "summary.json").read_text())
    assert set(summary["inputs"]) == {
        "area_frame",
        "ecoprovince_frame",
        "ecostrat",
        "models",
        "tile_metadata",
    }
    for record in summary["inputs"].values():
        path = Path(record["path"])
        assert record["bytes"] == path.stat().st_size
        assert record["sha256"] == _sha256(path)


# --- fail-loud gate --------------------------------------------------------


def _summary(*, passed: bool = True, failures: list[dict[str, Any]] | None = None):
    return {
        "counts": {"attempted": 1, "built": 1, "unreachable": 0, "failed": 0},
        "models": {"by_selected_level": {"ecodistrict": {"attempted": 1}}},
        "target_sources": {"ecodistrict_target_from_tile_prior": 1},
        "target_error": {"all_retained": {"n": 1}},
        "verification": {
            "passed": passed,
            "failures": failures if failures is not None else [],
        },
    }


def test_verification_failures_list_both_gates() -> None:
    failures = _verification_failures(
        ["ecodistrict:1:1:AB|PICE.MAR"],
        {"hard_check_failures": [{"cell_key": "ecodistrict:2:2:AB|PICE.GLA"}]},
    )
    assert [row["check"] for row in failures] == [
        "every_needed_key_has_a_model",
        "all_retained_curves_pass_hard_checks",
    ]
    assert failures[0]["keys"] == 1
    assert failures[1]["examples"] == ["ecodistrict:2:2:AB|PICE.GLA"]


def test_verification_failures_are_empty_for_a_clean_build() -> None:
    assert _verification_failures([], {"hard_check_failures": []}) == []


def test_cli_exits_non_zero_when_verification_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failures = [
        {"check": "every_needed_key_has_a_model", "keys": 2, "examples": ["a", "b"]}
    ]
    monkeypatch.setattr(
        cli, "build_dataset", lambda config: _summary(passed=False, failures=failures)
    )
    assert cli.main(["--output-dir", str(tmp_path)]) == 1


def test_cli_allows_failures_with_the_explicit_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failures = [
        {"check": "every_needed_key_has_a_model", "keys": 2, "examples": ["a", "b"]}
    ]
    monkeypatch.setattr(
        cli, "build_dataset", lambda config: _summary(passed=False, failures=failures)
    )
    assert (
        cli.main(["--output-dir", str(tmp_path), "--allow-failures"]) == 0
    )


def test_cli_returns_zero_for_a_clean_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "build_dataset", lambda config: _summary())
    assert cli.main(["--output-dir", str(tmp_path)]) == 0


def test_limited_summary_records_verification_passed(
    limited_run: tuple[Path, dict[str, str | None]],
) -> None:
    output_dir, _before = limited_run
    summary = json.loads((output_dir / "summary.json").read_text())
    assert summary["verification"]["passed"] is True
    assert summary["verification"]["failures"] == []
