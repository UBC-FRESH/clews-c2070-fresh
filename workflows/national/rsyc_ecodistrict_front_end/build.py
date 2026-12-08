"""Build the national ecodistrict composition front-end dataset.

Every needed SCANFI area-frame key gets one curve record.  Curves are built once
per distinct ``ecodistrict_id x species`` identity because the published RSYC
ecodistrict models and the tile-prior target carry no province dimension; each
province-split area cell still receives its own record.
"""

from __future__ import annotations

import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..rsyc_front_end.front_end import (
    BAD_CMAI_AGES,
    C2_TOL,
    FrontEndError,
    curve_metrics,
    raw_volume,
    search_curve,
)
from .inputs import (
    AreaCell,
    TilePrior,
    check_ecoprovince_residual,
    load_area_frame,
    load_hierarchy,
    load_model_index,
    load_tile_prior,
)
from .resolve import (
    ModelChoice,
    TargetChoice,
    TargetPools,
    build_target_pools,
    resolve_model,
    resolve_target,
)

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_AREA_FRAME = (
    ROOT
    / "data/derived/national/assortments/national_area_weights"
    / "national_area_weights_ecodistrict.csv"
)
DEFAULT_ECOPROVINCE_FRAME = (
    ROOT
    / "data/derived/national/assortments/national_area_weights"
    / "national_area_weights.csv"
)
DEFAULT_ECOSTRAT = ROOT / "data/raw/national/rsyc/RSYC_ecostrat.gpkg"
DEFAULT_MODELS = ROOT / "data/raw/national/rsyc/RSYC_models.zip"
DEFAULT_TILE_METADATA = (
    ROOT / "data/derived/national/rsyc_front_end_v1/curve_metadata.csv"
)
DEFAULT_OUTPUT_DIR = (
    ROOT / "data/derived/national/rsyc_ecodistrict_front_end_v1"
)
DEFAULT_DURABLE_REPORT = (
    ROOT / "notes/reports/national-rsyc-ecodistrict-composition-v1.md"
)

ARTIFACT = "national_rsyc_ecodistrict_front_end_v1"
SCHEMA_VERSION = "national-rsyc-ecodistrict-front-end/1"
STATUSES = ("built", "cmai_target_unreachable", "failed")
CONSTRUCTION = "national_two_param_taper"


@dataclass(frozen=True)
class BuildConfig:
    """All paths for one reproducible ecodistrict composition build."""

    area_frame_path: Path = DEFAULT_AREA_FRAME
    ecoprovince_frame_path: Path = DEFAULT_ECOPROVINCE_FRAME
    ecostrat_path: Path = DEFAULT_ECOSTRAT
    models_path: Path = DEFAULT_MODELS
    tile_metadata_path: Path = DEFAULT_TILE_METADATA
    output_dir: Path = DEFAULT_OUTPUT_DIR
    durable_report_path: Path | None = DEFAULT_DURABLE_REPORT
    limit: int | None = None
    jobs: int = 1


@dataclass(frozen=True)
class BuiltCurve:
    """The front-ended curve shared by every area cell of one identity."""

    model: ModelChoice
    target: TargetChoice
    raw: np.ndarray | None
    chosen: np.ndarray | None
    status: str
    metrics: dict[str, Any]
    reasons: tuple[str, ...]
    nearest_achievable_age: int | None
    target_gap_years: float | None
    reachable_ages: tuple[int, ...]
    j_base: int | None


@dataclass(frozen=True)
class CurveRecord:
    """One needed area-frame key and the curve resolved for it."""

    cell: AreaCell
    curve: BuiltCurve


def _require_file(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")


def failed_checks(metrics: dict[str, Any]) -> tuple[str, ...]:
    """Return the hard checks a retained curve does not satisfy."""
    reasons: list[str] = []
    if not metrics.get("raw_backend_exact", False):
        reasons.append("raw_backend")
    if float(metrics.get("c2_gap_at_J", 1.0)) > C2_TOL:
        reasons.append("c2_join")
    if int(metrics.get("inflections", -1)) not in (2, 3):
        reasons.append("total_infl")
    if int(metrics.get("cmai_age_chosen", 0)) in BAD_CMAI_AGES:
        reasons.append("cmai_age_excluded")
    return tuple(reasons)


def _unbuilt_curve(
    model: ModelChoice,
    target: TargetChoice,
    *,
    status: str,
    reasons: tuple[str, ...],
    raw: np.ndarray | None = None,
    metrics: dict[str, Any] | None = None,
    j_base: int | None = None,
) -> BuiltCurve:
    return BuiltCurve(
        model=model,
        target=target,
        raw=raw,
        chosen=None,
        status=status,
        metrics=metrics or {},
        reasons=reasons,
        nearest_achievable_age=None,
        target_gap_years=None,
        reachable_ages=(),
        j_base=j_base,
    )


def build_curve(model: ModelChoice, target: TargetChoice) -> BuiltCurve:
    """Build one front-ended curve for a resolved model and target."""
    if not model.is_resolved:
        return _unbuilt_curve(
            model, target, status="failed", reasons=("no_model_at_any_level",)
        )
    try:
        raw = raw_volume(
            float(model.b1),
            float(model.b2),
            float(model.b3),
            float(model.b4),
            model_id=model.model_id,
        )
    except FrontEndError as error:
        return _unbuilt_curve(
            model,
            target,
            status="failed",
            reasons=(f"invalid_raw_curve: {error}",),
        )

    j_base = int(np.argmax(raw)) + 1
    result = search_curve(raw, target.age)
    candidate = result.candidate
    metrics = curve_metrics(
        raw,
        candidate.curve,
        target.age,
        p=candidate.p,
        s=candidate.s,
        J=candidate.J,
        q=1.0,
        construction=CONSTRUCTION,
    )
    reasons = failed_checks(metrics)
    if result.status == "failed":
        return _unbuilt_curve(
            model,
            target,
            status="failed",
            reasons=(*reasons, "no_hard_check_valid_candidate"),
            raw=raw,
            metrics=metrics,
            j_base=j_base,
        )
    if result.status == "cmai_target_unreachable":
        reasons = (*reasons, "target_not_reached")
    return BuiltCurve(
        model=model,
        target=target,
        raw=raw,
        chosen=candidate.curve,
        status=result.status,
        metrics=metrics,
        reasons=reasons,
        nearest_achievable_age=result.nearest_achievable_age,
        target_gap_years=result.target_gap_years,
        reachable_ages=result.reachable_ages,
        j_base=j_base,
    )


def _build_task(task: tuple[ModelChoice, TargetChoice]) -> BuiltCurve:
    """Worker entry point: one resolved model and target in, one curve out."""
    return build_curve(*task)


def _build_all(
    tasks: list[tuple[ModelChoice, TargetChoice]], jobs: int
) -> list[BuiltCurve]:
    """Build every curve, optionally across worker processes.

    The front math is a pure function of the resolved model and target, so the
    process pool only changes wall-clock time, never the result.
    """
    if jobs <= 1:
        built: list[BuiltCurve] = []
        for index, task in enumerate(tasks, start=1):
            built.append(_build_task(task))
            if index % 250 == 0:
                print(f"  {index}/{len(tasks)} curve identities", flush=True)
        return built
    print(f"building {len(tasks)} curve identities with {jobs} workers", flush=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(_build_task, tasks, chunksize=4))


def build_records(
    cells: list[AreaCell],
    model_index: dict[tuple[str, str, str], dict[str, Any]],
    pools: TargetPools,
    *,
    limit: int | None = None,
    jobs: int = 1,
) -> list[CurveRecord]:
    """Resolve and build every needed key, building each identity once."""
    by_identity: dict[str, list[AreaCell]] = defaultdict(list)
    for cell in cells:
        by_identity[cell.curve_key].append(cell)
    identities = sorted(by_identity)
    if limit is not None:
        identities = identities[:limit]
        print(f"limited run: {len(identities)} curve identities", flush=True)

    tasks = [
        (
            resolve_model(by_identity[curve_key][0], model_index),
            resolve_target(by_identity[curve_key][0], pools),
        )
        for curve_key in identities
    ]
    curves = _build_all(tasks, jobs)

    records: list[CurveRecord] = []
    for curve_key, curve in zip(identities, curves, strict=True):
        records.extend(
            CurveRecord(cell=cell, curve=curve) for cell in by_identity[curve_key]
        )
    records.sort(key=lambda record: record.cell.cell_key)
    return records


class BuildError(ValueError):
    """Raised when a build configuration would produce an unsafe artifact."""


def path_is_inside(path: Path, parent: Path) -> bool:
    """Return whether ``path`` is ``parent`` or lives inside it."""
    resolved = Path(path).resolve()
    parent_resolved = Path(parent).resolve()
    return resolved == parent_resolved or parent_resolved in resolved.parents


def require_safe_limited_run(config: BuildConfig) -> None:
    """Refuse a limited run that could overwrite production artifacts.

    A limited run is a smoke run.  It may never write the production output
    directory (or anything inside it) or the durable report, whatever entry
    point asks for it.
    """
    if config.limit is None:
        return
    if path_is_inside(config.output_dir, DEFAULT_OUTPUT_DIR):
        raise BuildError(
            f"a limited run (--limit {config.limit}) refuses to write the "
            f"production output directory {DEFAULT_OUTPUT_DIR}; pass an explicit "
            "--output-dir outside it"
        )
    if config.durable_report_path is not None:
        raise BuildError(
            f"a limited run (--limit {config.limit}) refuses to write the durable "
            f"report {config.durable_report_path}; the durable report is "
            "production-only"
        )


def build_dataset(config: BuildConfig) -> dict[str, Any]:
    """Load inputs, build every needed key, and write the artifacts."""
    from .artifacts import write_artifacts
    from .report import write_report

    require_safe_limited_run(config)
    for path, label in (
        (config.area_frame_path, "SCANFI ecodistrict area frame"),
        (config.ecoprovince_frame_path, "SCANFI ecoprovince area frame"),
        (config.ecostrat_path, "RSYC ecostrat layer"),
        (config.models_path, "RSYC model catalogue"),
        (config.tile_metadata_path, "tile front-end metadata"),
    ):
        _require_file(path, label)

    start = time.perf_counter()
    hierarchy = load_hierarchy(config.ecostrat_path)
    prior: TilePrior = load_tile_prior(config.tile_metadata_path)
    cells, frame_diagnostics = load_area_frame(
        config.area_frame_path, hierarchy, prior.species_groups
    )
    residual = check_ecoprovince_residual(
        config.area_frame_path, config.ecoprovince_frame_path
    )
    model_index = load_model_index(config.models_path)
    pools = build_target_pools(prior)
    records = build_records(
        cells, model_index, pools, limit=config.limit, jobs=config.jobs
    )
    runtime_s = time.perf_counter() - start

    if len(records) != len(cells) and config.limit is None:
        raise FrontEndError("record count does not match the needed-key count")

    summary = write_artifacts(
        config=config,
        records=records,
        frame_diagnostics=frame_diagnostics,
        residual=residual,
        prior=prior,
        model_index=model_index,
        runtime_s=runtime_s,
    )
    write_report(summary, config.output_dir, config.durable_report_path)
    return summary
