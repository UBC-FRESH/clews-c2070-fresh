"""Export the provisional BC/QC RSYC natural-transform v2 curves for the portal.

The export applies the reviewed ``rsyc_transform_v2`` BC/QC core at commit
``f7a1540`` to the committed raw RSYC library and publishes one payload per
province (``v2_bc.json``, ``v2_qc.json``).  No model is refitted here: the
committed ``v2_models.json`` profiles are loaded and applied.  Curves without a
stable domain x group model are flagged ``no_ratio_model`` and carry no v2
volume; they are never passed through as raw or v1 curves.

The v2 release is provisional and BC/QC-only.  Managed-basis curves are
quarantined, and no curve from this export is a national yield.

Usage:
    .venv/bin/python workflows/ui/export_v2_curves_ui.py
    .venv/bin/python workflows/ui/export_v2_curves_ui.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from workflows.ui import export_yield_curves_ui as v1

SCHEMA_VERSION = "yield-curves/v2/1"
ARTIFACT = "ui_yield_curves_v2_bc_qc"
OUTPUT_DIR = Path("ui/public/data/yield_curves")
DEFAULT_CORE_DIR = Path("tmp/v2_core_f7a1540")
CORE_COMMIT = "f7a1540d383b057beff9d189890821b927935ebc"
CORE_COMMIT_SHORT = "f7a1540"

LIBRARY = v1.RAW_LIBRARY
CURVE_METADATA = v1.CURVE_METADATA
WEIGHTS = Path(
    "data/derived/national/assortments/rsyc_tile_production/tile_ecodistrict_weights.csv"
)
CORE_SOURCES = (
    Path("workflows/national/transform/v2.py"),
    Path("workflows/national/transform/domains.py"),
    Path("workflows/national/transform/domains.json"),
    Path("workflows/national/transform/config/v2_models.json"),
    Path("workflows/national/transform/config/disturbance_shares.csv"),
)

PROVINCES = ("BC", "QC")
PROVINCE_LABELS = {"BC": "British Columbia", "QC": "Quebec"}
AGES = tuple(range(1, 201))
EXPECTED_LIBRARY_ROWS = 3948
EXPECTED_CURVES = {"BC": 485, "QC": 674}
EXPECTED_MODELLED = {"BC": 297, "QC": 190}

PASS_DOMAINS = (
    "coastal",
    "coastal_spruce",
    "dry_interior",
    "moist_interior",
    "boreal_spruce_fir",
    "boreal_moss",
    "boreal_mixedwood_yellow",
    "temperate_hardwood",
)
FAIL_DOMAINS = ("coastal_fir", "boreal_lichen", "boreal_mixedwood_white")
NO_MODEL_DOMAINS = ("boreal_mixedwood", "unknown")
QUALITY_ORDER = ("ok", "thin", "fail", "no_ratio_model")
UNEXPECTED_QUALITY_FLAGS = {
    "managed_quarantined",
    "merchantable_quarantined",
    "source_qc_fail",
}
NOTE = (
    "v2 provisional — BC/QC core only. 8 domains pass, 3 fail, 2 no-model. "
    "Managed curves quarantined. Not a national yield."
)
MANAGED_QUARANTINE = (
    "Managed-basis curves are quarantined. This preview contains natural "
    "total-volume curves only; no managed AAC curve is published."
)

LABELS = {
    "model_estimate": True,
    "observed": False,
    "policy_grade": False,
    "national_claim": False,
    "provisional": True,
    "managed_basis_quarantined": True,
    "official_osecan_changed": False,
    "read_only": True,
    "national_yield": False,
}


class V2ExportError(SystemExit):
    """Raised when the v2 export contract is broken."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise V2ExportError("export_v2_curves_ui: " + message)


def _load_module(name: str, path: Path) -> Any:
    _require(path.is_file(), f"missing committed v2 core file: {path}")
    spec = importlib.util.spec_from_file_location(name, path)
    _require(spec is not None and spec.loader is not None, f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


def load_v2_core(core_dir: Path) -> tuple[Any, Path]:
    """Load the committed f7a1540 transform core without touching the worktree."""
    transform = (core_dir / "workflows/national/transform").resolve()
    _require(transform.is_dir(), f"committed v2 core is missing: {transform}")
    import workflows.national.transform  # noqa: F401  (parent package for dataclasses)

    domains_name = "workflows.national.transform.domains"
    previous = sys.modules.get(domains_name)
    try:
        _load_module(domains_name, transform / "domains.py")
        v2 = _load_module("_rsyc_v2_core_f7a1540", transform / "v2.py")
    finally:
        if previous is None:
            sys.modules.pop(domains_name, None)
        else:
            sys.modules[domains_name] = previous
    _require(
        Path(v2.__file__).resolve() == (transform / "v2.py").resolve(),
        "loaded v2 module is not the committed core",
    )
    return v2, transform


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dump_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def _round_volume(value: float) -> float:
    rounded = round(float(value), 1)
    _require(
        math.isfinite(rounded) and rounded >= 0.0,
        f"invalid v2 volume {value!r}",
    )
    return rounded


def _raw_curve(row: Any, v2: Any) -> tuple[list[float], list[float]]:
    values = v2.raw_volume(
        float(row.b1), float(row.b2), float(row.b3), float(row.b4), list(AGES)
    )
    return list(values), [_round_volume(value) for value in values]


def _profile_quality(
    quality_flag: str,
    domain: str,
) -> str:
    if quality_flag == "no_ratio_model":
        return "no_ratio_model"
    if domain in FAIL_DOMAINS:
        return "fail"
    if quality_flag == "thin":
        return "thin"
    if quality_flag in {"ok", "ok_donor"}:
        return "ok"
    raise V2ExportError(
        f"export_v2_curves_ui: unexpected profile quality flag {quality_flag!r} in domain {domain!r}"
    )


def _check_metadata(metadata: pd.DataFrame, province: str) -> None:
    _require(
        len(metadata) == EXPECTED_CURVES[province],
        f"{province} curve count changed: {len(metadata)}",
    )
    _require(
        metadata["curve_uid"].is_unique,
        f"{province} curve_uid is not unique",
    )
    unexpected = set(metadata["quality_flag"]) & UNEXPECTED_QUALITY_FLAGS
    _require(
        not unexpected,
        f"{province} export would leak quarantined curves: {sorted(unexpected)}",
    )
    modelled = int((metadata["quality_flag"] != "no_ratio_model").sum())
    _require(
        modelled == EXPECTED_MODELLED[province],
        f"{province} modelled count changed: {modelled}",
    )
    _require(
        set(metadata["domain"]) <= set(PASS_DOMAINS) | set(FAIL_DOMAINS) | set(NO_MODEL_DOMAINS),
        f"{province} carries an unclassified domain",
    )


def _curve_payload(
    row: Any,
    profile_pair: Mapping[str, Any],
    v2: Any,
    raw: list[float],
) -> dict[str, Any]:
    uid = int(row.curve_uid)
    quality = _profile_quality(str(row.quality_flag), str(row.domain))
    if quality == "no_ratio_model":
        return {
            "curve_uid": uid,
            "model_id": str(row.model_id),
            "tile_id": str(row.tile_id),
            "species": str(row.species),
            "species_group": str(row.species_group),
            "domain": str(row.domain),
            "group": str(row.group),
            "quality": quality,
            "profile_quality": str(row.quality_flag),
            "donor": "",
            "modes": [],
            "age_range": [1, 200],
            "model_age_range": None,
            "extrapolated": False,
            "anchor_age": 100,
            "anchor_source": "",
            "anchor_ratio": None,
            "r100": None,
            "r100_potential": None,
            "r100_landscape": None,
            "raw": raw,
            "v2_potential": None,
            "v2_landscape": None,
        }

    potential = profile_pair.get("potential")
    landscape = profile_pair.get("landscape")
    _require(
        potential is not None and landscape is not None,
        f"curve {uid} has no potential/landscape pair",
    )
    r100 = float(potential.anchor_ratio)
    _require(
        abs(float(landscape.anchor_ratio) - r100) <= 1e-9,
        f"curve {uid} modes disagree at the anchor",
    )
    potential_at_anchor = float(potential.eval_ratio([100])[0])
    landscape_at_anchor = float(landscape.eval_ratio([100])[0])
    _require(
        abs(potential_at_anchor - r100) <= 1e-6,
        f"curve {uid} potential mode does not pass through its V100 anchor",
    )
    # The committed landscape profile applies the old-age disturbance discount
    # H(age), which is a few percent at age 100 for a steep negative-share
    # gradient.  It is still the reviewed f7a1540 profile; report its actual
    # R100 rather than silently rescaling it.
    _require(
        landscape_at_anchor > 0.0 and potential_at_anchor > 0.0,
        f"curve {uid} has an invalid V100 anchor",
    )
    return {
        "curve_uid": uid,
        "model_id": str(row.model_id),
        "tile_id": str(row.tile_id),
        "species": str(row.species),
        "species_group": str(row.species_group),
        "domain": str(row.domain),
        "group": str(row.group),
        "quality": quality,
        "profile_quality": str(row.quality_flag),
        "donor": str(row.get("donor", "") or ""),
        "modes": ["potential", "landscape"],
        "age_range": [1, 200],
        "model_age_range": [int(potential.age_min), int(potential.age_max)],
        "extrapolated": bool(row.extrapolated),
        "anchor_age": int(potential.anchor_age),
        "anchor_source": str(potential.anchor_source),
        "anchor_ratio": round(r100, 6),
        "r100": round(r100, 6),
        "r100_potential": round(potential_at_anchor, 6),
        "r100_landscape": round(landscape_at_anchor, 6),
        "raw": raw,
        "v2_potential": None,
        "v2_landscape": None,
    }


def _domain_summary(metadata: pd.DataFrame) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for domain in sorted(metadata["domain"].unique()):
        chunk = metadata[metadata["domain"] == domain]
        quality = {
            name: int((chunk["quality"] == name).sum()) for name in QUALITY_ORDER
        }
        modelled = chunk[chunk["quality"] != "no_ratio_model"]
        rows.append(
            {
                "domain": domain,
                "curves": len(chunk),
                "modelled": len(modelled),
                "no_model": quality["no_ratio_model"],
                "quality": quality,
                "models": sorted(
                    {
                        f"{province}|{domain}|{group}"
                        for province, group in zip(
                            modelled["province"], modelled["group"], strict=True
                        )
                    }
                ),
            }
        )
    return rows


def _source_hashes(root: Path, core_dir: Path) -> dict[str, dict[str, Any]]:
    hashes: dict[str, dict[str, Any]] = {}
    for relative in (LIBRARY, CURVE_METADATA, WEIGHTS):
        target = root / relative
        _require(target.is_file(), f"missing v2 source: {relative}")
        hashes[relative.as_posix()] = {
            "sha256": _sha256_file(target),
            "bytes": target.stat().st_size,
        }
    for relative in CORE_SOURCES:
        target = core_dir / relative
        _require(target.is_file(), f"missing committed v2 core source: {relative}")
        hashes[relative.as_posix()] = {
            "sha256": _sha256_file(target),
            "bytes": target.stat().st_size,
        }
    return hashes


def build_province(
    root: Path,
    core_dir: Path,
    province: str,
    v2: Any,
) -> dict[str, Any]:
    _require(province in PROVINCES, f"unsupported province {province!r}")
    library = pd.read_csv(root / LIBRARY)
    _require(
        len(library) == EXPECTED_LIBRARY_ROWS,
        f"raw library must carry {EXPECTED_LIBRARY_ROWS} curves",
    )
    if "curve_uid" not in library.columns:
        library = library.copy()
        library["curve_uid"] = range(len(library))
    metadata_rows = pd.read_csv(root / CURVE_METADATA)
    _require(
        len(metadata_rows) == EXPECTED_LIBRARY_ROWS,
        "curve metadata must carry the full library",
    )
    models = v2.load_models(core_dir / "workflows/national/transform/config/v2_models.json")

    mode_frames: dict[str, pd.DataFrame] = {}
    mode_meta: dict[str, pd.DataFrame] = {}
    for mode in ("potential", "landscape"):
        metadata, curves = v2.build_curves(
            library,
            models,
            province=province,
            mode=mode,
            weights_path=root / WEIGHTS,
            curve_metadata=metadata_rows,
        )
        _check_metadata(metadata, province)
        _require(
            len(curves) == int((metadata["quality_flag"] != "no_ratio_model").sum()) * 200,
            f"{province} {mode} curve rows do not conserve",
        )
        pivot = curves.pivot(index="curve_uid", columns="age", values="volume_v2")
        _require(
            list(pivot.columns) == list(AGES),
            f"{province} {mode} ages are not 1-200",
        )
        mode_frames[mode] = pivot
        mode_meta[mode] = metadata.set_index("curve_uid", drop=False)

    base = mode_meta["potential"]
    _require(
        set(base.index) == set(mode_meta["landscape"].index),
        f"{province} modes do not share a curve set",
    )
    potential_flags = base["quality_flag"].to_dict()
    landscape_flags = mode_meta["landscape"]["quality_flag"].to_dict()
    _require(
        potential_flags == landscape_flags,
        f"{province} modes disagree on model availability",
    )

    library_by_uid = library.set_index("curve_uid", drop=False)
    curves_payload: dict[str, dict[str, Any]] = {}
    for uid, row in base.iterrows():
        source = library_by_uid.loc[uid]
        raw_values, raw = _raw_curve(source, v2)
        if "raw_v100" in metadata_rows.columns:
            reported = float(
                metadata_rows.loc[metadata_rows["curve_uid"] == uid, "raw_v100"].iloc[0]
            )
            _require(
                abs(raw_values[99] - reported) <= 0.01,
                f"curve {uid} raw V100 does not match committed metadata",
            )
        profile_pair = models.get((province, str(row.domain), str(row.group)), {})
        payload = _curve_payload(row, profile_pair, v2, raw)
        if payload["quality"] != "no_ratio_model":
            for mode, field in (
                ("potential", "v2_potential"),
                ("landscape", "v2_landscape"),
            ):
                values = mode_frames[mode].loc[uid].to_numpy(dtype=float)
                _require(
                    len(values) == 200 and all(value >= 0.0 for value in values),
                    f"curve {uid} {mode} array is invalid",
                )
                payload[field] = [_round_volume(value) for value in values]
        curves_payload[str(uid)] = payload

    _require(
        len(curves_payload) == EXPECTED_CURVES[province],
        f"{province} payload curve count changed",
    )
    quality_counts = {
        name: sum(1 for curve in curves_payload.values() if curve["quality"] == name)
        for name in QUALITY_ORDER
    }
    modelled = EXPECTED_CURVES[province] - quality_counts["no_ratio_model"]
    _require(
        modelled == EXPECTED_MODELLED[province],
        f"{province} payload modelled count changed",
    )
    _require(
        all(
            (curve["quality"] == "no_ratio_model")
            == (curve["v2_potential"] is None and curve["v2_landscape"] is None)
            for curve in curves_payload.values()
        ),
        f"{province} no-model curves leaked a v2 array",
    )
    _require(
        all(
            len(curve["raw"]) == 200
            and all(value >= 0.0 for value in curve["raw"])
            for curve in curves_payload.values()
        ),
        f"{province} raw arrays are invalid",
    )

    domain_summary = _domain_summary(
        base.assign(
            quality=base.apply(
                lambda item: _profile_quality(str(item["quality_flag"]), str(item["domain"])),
                axis=1,
            )
        )
    )
    hashes = _source_hashes(root, core_dir)
    curves_hash = _sha256_bytes(_dump_json(curves_payload).encode("utf-8"))
    generated_utc = datetime.now(UTC).replace(microsecond=0).isoformat()
    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": ARTIFACT,
        "generated_utc": generated_utc,
        "province": province,
        "province_label": PROVINCE_LABELS[province],
        "provisional": True,
        "ages": [1, 200],
        "count": EXPECTED_CURVES[province],
        "modes": ["potential", "landscape"],
        "counts": {
            "curves": EXPECTED_CURVES[province],
            "with_operational_payload": modelled,
            "without_operational_payload": quality_counts["no_ratio_model"],
            "with_ratio_model": modelled,
            "without_ratio_model": quality_counts["no_ratio_model"],
            "quality": quality_counts,
        },
        "domains": {
            "pass_domains": list(PASS_DOMAINS),
            "fail_domains": list(FAIL_DOMAINS),
            "no_model_domains": list(NO_MODEL_DOMAINS),
            "summary": domain_summary,
        },
        "labels": dict(LABELS),
        "metadata": {
            "core_commit": CORE_COMMIT,
            "core_commit_short": CORE_COMMIT_SHORT,
            "provisional": True,
            "note": NOTE,
            "managed_quarantine": MANAGED_QUARANTINE,
            "pass_domains": list(PASS_DOMAINS),
            "fail_domains": list(FAIL_DOMAINS),
            "no_model_domains": list(NO_MODEL_DOMAINS),
            "labels": dict(LABELS),
            "source_hashes": hashes,
        },
        "hashes": {
            "curves_sha256": curves_hash,
            "source_hashes": hashes,
        },
        "curves": curves_payload,
    }


def build_all(root: Path, core_dir: Path) -> dict[str, dict[str, Any]]:
    v2, _ = load_v2_core(core_dir)
    return {
        province: build_province(root, core_dir, province, v2)
        for province in PROVINCES
    }


def write_payloads(out_dir: Path, payloads: dict[str, dict[str, Any]]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for province, payload in payloads.items():
        (out_dir / v1.V2_FILES[province]).write_text(
            _dump_json(payload), encoding="utf-8"
        )


def check_payloads(
    out_dir: Path, payloads: dict[str, dict[str, Any]]
) -> None:
    for province, fresh in payloads.items():
        path = out_dir / v1.V2_FILES[province]
        _require(path.is_file(), f"missing exported v2 payload: {path}")
        committed = json.loads(path.read_text(encoding="utf-8"))
        committed_core = {key: value for key, value in committed.items() if key != "generated_utc"}
        fresh_core = {key: value for key, value in fresh.items() if key != "generated_utc"}
        _require(
            committed_core == fresh_core,
            f"exported v2 {province} payload is stale versus the committed f7a1540 core",
        )
        _require(
            _sha256_bytes(path.read_bytes()) == _sha256_bytes(_dump_json(committed).encode("utf-8")),
            f"exported v2 {province} payload is not in canonical export form",
        )


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=repo_root, help="Repository root")
    parser.add_argument(
        "--out",
        type=Path,
        default=repo_root / OUTPUT_DIR,
        help="Yield-curve export directory",
    )
    parser.add_argument(
        "--core",
        type=Path,
        default=repo_root / DEFAULT_CORE_DIR,
        help=f"Committed f7a1540 transform core (default: {DEFAULT_CORE_DIR})",
    )
    parser.add_argument("--check", action="store_true", help="Verify payloads and index hashes")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    out_dir = args.out.resolve()
    core_dir = args.core.resolve()
    payloads = build_all(root, core_dir)
    if args.check:
        check_payloads(out_dir, payloads)
        result = v1.check_bundle(root, out_dir)
        result["v2"] = {
            province: {
                "curves": payload["counts"]["curves"],
                "with_operational_payload": payload["counts"]["with_operational_payload"],
                "without_operational_payload": payload["counts"]["without_operational_payload"],
                "with_ratio_model": payload["counts"]["with_ratio_model"],
                "without_ratio_model": payload["counts"]["without_ratio_model"],
                "curves_sha256": payload["hashes"]["curves_sha256"],
            }
            for province, payload in sorted(payloads.items())
        }
        print(json.dumps(result, indent=2))
        return 0

    write_payloads(out_dir, payloads)
    index, manifest = v1.build_bundle(root, out_dir)
    print(
        json.dumps(
            {
                "v2_provinces": sorted(payloads),
                "v2_curves": {province: payload["count"] for province, payload in payloads.items()},
                "v2_with_operational_payload": {
                    province: payload["counts"]["with_operational_payload"]
                    for province, payload in payloads.items()
                },
                "v2_without_operational_payload": {
                    province: payload["counts"]["without_operational_payload"]
                    for province, payload in payloads.items()
                },
                "index_curves": index["count"],
                "generated_files": len(manifest["generated"]),
                "out": str(out_dir),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
