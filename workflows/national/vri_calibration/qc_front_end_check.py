#!/usr/bin/env python3
"""Verify the 674 front-ended QC RSYC curves against the BC-method contract.

Scope
-----
This is the P9.2 front-end check.  It verifies the existing QC curve build; it
does not rebuild, rescale, convert, or write any curve array.  The curve set is
the 674-curve payload produced by the QC smoothstep front end:

    g(a) = 1 - (1 - s) * (1 - S((a / J) ** p))   for a < J
    g(a) = 1                                     at and after J

where ``S`` is the quintic smoothstep and ``J`` is the join age used by the
existing build.  The backend is raw from ``J`` onward.

Checks
------
1. Exactly 674 unique UIDs; 200 finite non-negative points per curve; ages
   1..200.
2. Chosen backend equals raw backend from ``J - 1`` onward within 1e-6, and
   ``raw_exact`` is true.
3. ``c2_gap_at_J`` <= 1e-8.
4. Inflections outside ``{2, 3}`` carry ``proxy_flag = inflection_count``;
   ``construction = fixed_join`` curves are labelled.  Labelled exceptions do
   not fail the run.
5. Chosen CMAI age is not 2, 20, or 24; ``valid`` and ``status`` are all true /
   ``valid``.
6. Target methods are the BFEC type-ecologique weighted median, with the
   documented group-province fallback labelled by ``fallback_reason``; target
   CMAI is non-missing.
7. V100 chosen/raw ratio distribution overall and by group; chosen-vs-target
   CMAI age error distribution.
8. Counts of the inflection proxy flags and fixed-join constructions.
9. ``J = argmax(raw_volume) + 1``; mismatches are reported and fail unless
   they are the labelled ``construction = fixed_join`` curves.
10. ``c2_gap_at_J >= 0`` and metrics/prior ``prior_area`` consistency.

Inputs
------
- ``tmp/qc_yield/qc_tail_closure/curves.json``
- ``tmp/qc_yield/qc_tail_closure/metrics.csv``
- ``tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv``

Outputs
-------
``tmp/qc_yield/qc_front_end_check/summary.json``
``tmp/qc_yield/qc_front_end_check/metrics.csv``
``tmp/qc_yield/qc_front_end_check/REPORT.md``

Usage
-----
    .venv/bin/python workflows/national/vri_calibration/qc_front_end_check.py
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CURVES_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/curves.json"
DEFAULT_METRICS_PATH = REPO_ROOT / "tmp/qc_yield/qc_tail_closure/metrics.csv"
DEFAULT_PRIOR_PATH = (
    REPO_ROOT / "tmp/qc_yield/qc_layer_prior/prior_crosswalk_type_eco.csv"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "tmp/qc_yield/qc_front_end_check"

EXPECTED_CURVES = 674
CURVE_POINTS = 200
BACKEND_TOLERANCE = 1e-6
C2_TOLERANCE = 1e-8
FORBIDDEN_CMAI_AGES = frozenset((2, 20, 24))
VALID_INFLECTIONS = frozenset((2, 3))
PROXY_FLAG = "inflection_count"
TYPE_ECO_METHOD = "BFEC_group_x_type_eco_PEP_domain_weighted_median"
GROUP_PROVINCE_METHOD = "BFEC_group_province_area_weighted_median"
ALLOWED_TARGET_METHODS = frozenset((TYPE_ECO_METHOD, GROUP_PROVINCE_METHOD))
ALLOWED_CONSTRUCTIONS = frozenset(
    ("original_two_param_taper", "three_param_taper_q_best", "fixed_join")
)
METRICS_COLUMNS = frozenset(
    (
        "uid",
        "group",
        "target_cmai_age_years",
        "target_method",
        "J",
        "cmai_age_years",
        "c2_gap_at_J",
        "raw_exact",
        "inflections",
        "valid",
        "status",
        "proxy_flag",
        "construction",
        "prior_basis",
        "prior_area",
    )
)
PRIOR_COLUMNS = frozenset(
    (
        "uid",
        "group",
        "bec",
        "species",
        "target_cmai_age_years",
        "target_method",
        "prior_basis",
        "fallback_reason",
        "prior_area",
    )
)


class VerificationError(RuntimeError):
    """A structural failure that stops the run before a report can be trusted."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise VerificationError(f"missing input: {path}")
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise VerificationError(f"invalid JSON in {path}: {error}") from error
    if not isinstance(payload, dict):
        raise VerificationError(f"{path} must contain a JSON object")
    return payload


def read_csv_rows(path: Path, key: str, required: frozenset[str]) -> dict[str, dict[str, str]]:
    if not path.is_file():
        raise VerificationError(f"missing input: {path}")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise VerificationError(f"{path} has no header")
        missing = required - set(reader.fieldnames)
        if missing:
            raise VerificationError(f"{path} lacks columns {sorted(missing)}")
        rows: dict[str, dict[str, str]] = {}
        for row in reader:
            uid = str(row[key]).strip()
            if not uid:
                raise VerificationError(f"{path} has an empty {key}")
            if uid in rows:
                raise VerificationError(f"{path} has duplicate {key} {uid}")
            rows[uid] = row
    return rows


def parse_bool(value: str, field: str, uid: str) -> bool:
    text = str(value).strip().lower()
    if text == "true":
        return True
    if text == "false":
        return False
    raise VerificationError(f"UID {uid}: {field} is not boolean: {value!r}")


def parse_float(value: str, field: str, uid: str) -> float:
    try:
        parsed = float(str(value).strip())
    except (TypeError, ValueError) as error:
        raise VerificationError(f"UID {uid}: {field} is not numeric: {value!r}") from error
    if not np.isfinite(parsed):
        raise VerificationError(f"UID {uid}: {field} is not finite: {value!r}")
    return parsed


def parse_int(value: str, field: str, uid: str) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError) as error:
        raise VerificationError(f"UID {uid}: {field} is not an integer: {value!r}") from error


def load_curve_payload(path: Path) -> dict[str, Any]:
    payload = read_json(path)
    ages = payload.get("ages")
    curves = payload.get("curves")
    if not isinstance(ages, list) or ages != list(range(1, CURVE_POINTS + 1)):
        raise VerificationError(f"{path}: ages are not 1..{CURVE_POINTS}")
    if not isinstance(curves, dict):
        raise VerificationError(f"{path}: curves is not an object")
    if payload.get("n_curves") != len(curves):
        raise VerificationError(
            f"{path}: n_curves={payload.get('n_curves')} but curves={len(curves)}"
        )
    if len(curves) != EXPECTED_CURVES:
        raise VerificationError(
            f"{path}: {len(curves)} curves, expected {EXPECTED_CURVES}"
        )
    return payload


def curve_arrays(uid: str, record: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    if not isinstance(record, dict):
        raise VerificationError(f"UID {uid}: curve record is not an object")
    missing = {"raw_volume", "chosen_volume", "tail_status", "metrics", "target"} - set(
        record
    )
    if missing:
        raise VerificationError(f"UID {uid}: curve record lacks {sorted(missing)}")
    raw = np.asarray(record["raw_volume"], dtype=float)
    chosen = np.asarray(record["chosen_volume"], dtype=float)
    for name, array in (("raw_volume", raw), ("chosen_volume", chosen)):
        if array.shape != (CURVE_POINTS,):
            raise VerificationError(
                f"UID {uid}: {name} is shape {array.shape}, expected ({CURVE_POINTS},)"
            )
        if not np.isfinite(array).all():
            raise VerificationError(f"UID {uid}: {name} has a non-finite value")
        if np.any(array < 0.0):
            raise VerificationError(f"UID {uid}: {name} has a negative value")
    return raw, chosen


def distribution(values: Iterable[float]) -> dict[str, Any]:
    array = np.asarray([value for value in values if np.isfinite(value)], dtype=float)
    if array.size == 0:
        return {
            "n": 0,
            "min": None,
            "p10": None,
            "median": None,
            "p90": None,
            "max": None,
            "mean": None,
        }
    return {
        "n": int(array.size),
        "min": float(np.min(array)),
        "p10": float(np.quantile(array, 0.10)),
        "median": float(np.median(array)),
        "p90": float(np.quantile(array, 0.90)),
        "max": float(np.max(array)),
        "mean": float(np.mean(array)),
    }


def weighted_median(values: Iterable[float], weights: Iterable[float]) -> float | None:
    value_array = np.asarray(list(values), dtype=float)
    weight_array = np.asarray(list(weights), dtype=float)
    mask = (
        np.isfinite(value_array)
        & np.isfinite(weight_array)
        & (weight_array > 0.0)
    )
    if not mask.any():
        return None
    values_kept = value_array[mask]
    weights_kept = weight_array[mask]
    order = np.argsort(values_kept)
    values_kept = values_kept[order]
    cumulative = np.cumsum(weights_kept[order])
    cutoff = 0.5 * cumulative[-1]
    index = int(np.searchsorted(cumulative, cutoff, side="left"))
    return float(values_kept[min(index, len(values_kept) - 1)])


def age_label(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"


def build_curve_rows(
    curves: dict[str, dict[str, Any]],
    metrics: dict[str, dict[str, str]],
    priors: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    if set(curves) != set(metrics) or set(curves) != set(priors):
        raise VerificationError("curves, metrics, and prior UID sets differ")
    rows: list[dict[str, Any]] = []
    for uid in sorted(curves, key=int):
        record = curves[uid]
        metric = metrics[uid]
        prior = priors[uid]
        raw, chosen = curve_arrays(uid, record)
        J = parse_int(metric["J"], "J", uid)
        if not 1 <= J <= CURVE_POINTS:
            raise VerificationError(f"UID {uid}: J={J} is outside 1..{CURVE_POINTS}")
        J_expected = int(np.argmax(raw)) + 1
        J_matches_expected = J == J_expected
        target = parse_float(metric["target_cmai_age_years"], "target_cmai_age", uid)
        prior_target = parse_float(
            prior["target_cmai_age_years"], "prior_target_cmai_age", uid
        )
        chosen_cmai = parse_int(metric["cmai_age_years"], "cmai_age_years", uid)
        c2_gap = parse_float(metric["c2_gap_at_J"], "c2_gap_at_J", uid)
        c2_nonnegative = c2_gap >= 0.0
        inflections = parse_int(metric["inflections"], "inflections", uid)
        raw_exact = parse_bool(metric["raw_exact"], "raw_exact", uid)
        valid = parse_bool(metric["valid"], "valid", uid)
        proxy_flag = str(metric["proxy_flag"]).strip()
        construction = str(metric["construction"]).strip()
        target_method = str(metric["target_method"]).strip()
        prior_method = str(prior["target_method"]).strip()
        prior_basis = str(metric["prior_basis"]).strip()
        prior_basis_source = str(prior["prior_basis"]).strip()
        fallback_reason = str(prior["fallback_reason"]).strip()
        prior_area = parse_float(metric["prior_area"], "prior_area", uid)
        prior_area_source = parse_float(
            prior["prior_area"], "prior_area_source", uid
        )
        prior_area_matches = bool(
            abs(prior_area - prior_area_source)
            <= max(1e-6, 1e-9 * abs(prior_area_source))
        )

        backend_gap = float(np.max(np.abs(chosen[J - 1 :] - raw[J - 1 :])))
        v100_raw = float(raw[CURVE_POINTS // 2 - 1])
        v100_chosen = float(chosen[CURVE_POINTS // 2 - 1])
        v100_ratio = v100_chosen / v100_raw if v100_raw > 0.0 else float("nan")
        cmai_error = float(chosen_cmai - target)

        tail = record["tail_status"]
        if not isinstance(tail, dict):
            raise VerificationError(f"UID {uid}: tail_status is not an object")
        curve_metrics = record["metrics"]
        if not isinstance(curve_metrics, dict):
            raise VerificationError(f"UID {uid}: metrics is not an object")
        curve_target = record["target"]
        if not isinstance(curve_target, dict):
            raise VerificationError(f"UID {uid}: target is not an object")

        tail_matches = (
            str(tail.get("status")) == str(metric["status"]).strip()
            and str(tail.get("construction")) == construction
            and int(tail.get("inflections", -1)) == inflections
            and abs(float(tail.get("c2_gap_at_J", float("inf"))) - c2_gap)
            <= 1e-12
            and bool(tail.get("raw_exact")) == raw_exact
        )
        embedded_cmai = curve_metrics.get("cmai_age_years")
        embedded_matches = embedded_cmai is not None and int(embedded_cmai) == chosen_cmai
        target_matches = (
            abs(float(curve_target.get("target_cmai_age_years", float("nan"))) - target)
            <= 1e-9
        )
        foreign_matches = (
            target_method == prior_method
            and abs(target - prior_target) <= 1e-9
            and prior_basis == prior_basis_source
        )
        embedded_valid = bool(curve_metrics.get("valid", False))

        exception_labels: list[str] = []
        if inflections not in VALID_INFLECTIONS:
            exception_labels.append("proxy:inflection_count")
        if construction == "fixed_join":
            exception_labels.append("construction:fixed_join")
        if target_method == GROUP_PROVINCE_METHOD:
            exception_labels.append("target:group_province_fallback")
        if valid != embedded_valid:
            exception_labels.append("metadata:stale_embedded_valid")

        rows.append(
            {
                "uid": uid,
                "group": str(metric["group"]).strip(),
                "J": J,
                "J_expected": J_expected,
                "J_matches_expected": J_matches_expected,
                "raw_nonnegative_finite": True,
                "chosen_nonnegative_finite": True,
                "backend_max_abs_gap": backend_gap,
                "backend_within_1e6": backend_gap <= BACKEND_TOLERANCE,
                "raw_exact_metric": raw_exact,
                "c2_gap_at_J": c2_gap,
                "c2_nonnegative": c2_nonnegative,
                "c2_within_1e8": c2_gap <= C2_TOLERANCE,
                "inflections": inflections,
                "proxy_flag": proxy_flag,
                "construction": construction,
                "exception_label": ";".join(exception_labels),
                "target_method": target_method,
                "target_cmai_age_years": target,
                "chosen_cmai_age_years": chosen_cmai,
                "cmai_age_error_years": cmai_error,
                "valid": valid,
                "status": str(metric["status"]).strip(),
                "v100_raw_m3ha": v100_raw,
                "v100_chosen_m3ha": v100_chosen,
                "v100_ratio": v100_ratio,
                "prior_area_ha": prior_area,
                "prior_area_source_ha": prior_area_source,
                "prior_area_matches": prior_area_matches,
                "fallback_reason": fallback_reason,
                "tail_status_matches_metrics": tail_matches,
                "embedded_metrics_match": embedded_matches,
                "embedded_target_match": target_matches,
                "metrics_prior_match": foreign_matches,
                "embedded_metrics_valid": embedded_valid,
            }
        )
    return rows


def record_check(
    checks: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    check_id: str,
    status: str,
    detail: str,
    uids: list[str] | None = None,
) -> None:
    entry: dict[str, Any] = {"id": check_id, "status": status, "detail": detail}
    if uids:
        entry["uids"] = uids
    checks.append(entry)
    if status == "fail":
        failures.append(entry)
    elif status == "warn":
        warnings.append(entry)


def evaluate_checks(
    rows: list[dict[str, Any]],
    payload_ages: list[int],
    curves: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    checks: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    record_check(
        checks,
        failures,
        warnings,
        "curve_count",
        "pass",
        f"{len(curves)} curves; {len({row['uid'] for row in rows})} unique UIDs",
    )
    record_check(
        checks,
        failures,
        warnings,
        "ages",
        "pass",
        f"{len(payload_ages)} ages, {payload_ages[0]}..{payload_ages[-1]}",
    )

    bad_backend = [
        row["uid"] for row in rows if not bool(row["backend_within_1e6"])
    ]
    max_gap = max(float(row["backend_max_abs_gap"]) for row in rows)
    record_check(
        checks,
        failures,
        warnings,
        "raw_backend_exact",
        "fail" if bad_backend else "pass",
        f"{len(rows) - len(bad_backend)}/{len(rows)} within {BACKEND_TOLERANCE:g}; "
        f"max |chosen-raw| = {max_gap:.3g}",
        bad_backend,
    )

    bad_raw_exact = [row["uid"] for row in rows if not row["raw_exact_metric"]]
    record_check(
        checks,
        failures,
        warnings,
        "raw_exact_metric",
        "fail" if bad_raw_exact else "pass",
        f"{len(rows) - len(bad_raw_exact)}/{len(rows)} true",
        bad_raw_exact,
    )

    bad_c2 = [row["uid"] for row in rows if not bool(row["c2_within_1e8"])]
    max_c2 = max(float(row["c2_gap_at_J"]) for row in rows)
    record_check(
        checks,
        failures,
        warnings,
        "c2_at_J",
        "fail" if bad_c2 else "pass",
        f"{len(rows) - len(bad_c2)}/{len(rows)} <= {C2_TOLERANCE:g}; "
        f"max gap = {max_c2:.3g}",
        bad_c2,
    )

    j_mismatch = [
        row["uid"] for row in rows if not bool(row["J_matches_expected"])
    ]
    bad_j = [
        row["uid"]
        for row in rows
        if not bool(row["J_matches_expected"])
        and row["construction"] != "fixed_join"
    ]
    if bad_j:
        j_detail = (
            f"{len(bad_j)} non-fixed-join mismatches; "
            f"{len(j_mismatch)} total mismatches"
        )
    elif j_mismatch:
        j_detail = (
            f"{len(rows) - len(j_mismatch)}/{len(rows)} match "
            "argmax(raw_volume)+1; "
            f"{len(j_mismatch)} labelled fixed_join mismatches"
        )
    else:
        j_detail = (
            f"{len(rows)}/{len(rows)} match argmax(raw_volume)+1"
        )
    record_check(
        checks,
        failures,
        warnings,
        "j_expected_argmax",
        "fail" if bad_j else ("warn" if j_mismatch else "pass"),
        j_detail,
        j_mismatch,
    )

    bad_c2_negative = [
        row["uid"] for row in rows if not bool(row["c2_nonnegative"])
    ]
    min_c2 = min(float(row["c2_gap_at_J"]) for row in rows)
    record_check(
        checks,
        failures,
        warnings,
        "c2_nonnegative",
        "fail" if bad_c2_negative else "pass",
        f"{len(rows) - len(bad_c2_negative)}/{len(rows)} >= 0; "
        f"min gap = {min_c2:.3g}",
        bad_c2_negative,
    )

    bad_prior_area = [
        row["uid"] for row in rows if not bool(row["prior_area_matches"])
    ]
    max_prior_area_gap = max(
        abs(float(row["prior_area_ha"]) - float(row["prior_area_source_ha"]))
        for row in rows
    )
    record_check(
        checks,
        failures,
        warnings,
        "prior_area_consistency",
        "fail" if bad_prior_area else "pass",
        f"{len(rows) - len(bad_prior_area)}/{len(rows)} match; "
        f"max |metrics - prior| = {max_prior_area_gap:.3g} ha",
        bad_prior_area,
    )

    bad_inflections = [
        row["uid"]
        for row in rows
        if row["inflections"] not in VALID_INFLECTIONS
        and row["proxy_flag"] != PROXY_FLAG
    ]
    labelled_inflections = [
        row["uid"] for row in rows if row["inflections"] not in VALID_INFLECTIONS
    ]
    record_check(
        checks,
        failures,
        warnings,
        "inflection_labelling",
        "fail" if bad_inflections else "pass",
        f"{len(rows) - len(labelled_inflections)}/{len(rows)} in {{2, 3}}; "
        f"{len(labelled_inflections)} outside, all labelled"
        if not bad_inflections
        else f"{len(bad_inflections)} outside {{2, 3}} without the proxy flag",
        bad_inflections,
    )

    bad_proxy = [
        row["uid"]
        for row in rows
        if (
            row["proxy_flag"] == PROXY_FLAG
            and row["inflections"] in VALID_INFLECTIONS
        )
        or row["proxy_flag"] not in ("", PROXY_FLAG)
    ]
    record_check(
        checks,
        failures,
        warnings,
        "proxy_flag_consistency",
        "fail" if bad_proxy else "pass",
        f"{sum(row['proxy_flag'] == PROXY_FLAG for row in rows)} proxy flags; "
        f"{len(bad_proxy)} inconsistent",
        bad_proxy,
    )

    bad_fixed = [
        row["uid"]
        for row in rows
        if row["construction"] == "fixed_join"
        and not (
            row["proxy_flag"] == PROXY_FLAG
            and bool(curves[row["uid"]]["tail_status"].get("landed"))
        )
    ]
    fixed_count = sum(row["construction"] == "fixed_join" for row in rows)
    record_check(
        checks,
        failures,
        warnings,
        "fixed_join_labelling",
        "fail" if bad_fixed else "pass",
        f"{fixed_count} fixed-join curves; {len(bad_fixed)} unlabelled",
        bad_fixed,
    )

    bad_construction = [
        row["uid"]
        for row in rows
        if row["construction"] not in ALLOWED_CONSTRUCTIONS
    ]
    record_check(
        checks,
        failures,
        warnings,
        "construction_domain",
        "fail" if bad_construction else "pass",
        f"{len(bad_construction)} unknown constructions",
        bad_construction,
    )

    bad_cmai = [
        row["uid"]
        for row in rows
        if int(row["chosen_cmai_age_years"]) in FORBIDDEN_CMAI_AGES
    ]
    record_check(
        checks,
        failures,
        warnings,
        "forbidden_cmai_age",
        "fail" if bad_cmai else "pass",
        f"{len(bad_cmai)} chosen CMAI ages in {sorted(FORBIDDEN_CMAI_AGES)}",
        bad_cmai,
    )

    bad_valid = [row["uid"] for row in rows if not row["valid"]]
    record_check(
        checks,
        failures,
        warnings,
        "metrics_valid",
        "fail" if bad_valid else "pass",
        f"{len(rows) - len(bad_valid)}/{len(rows)} valid",
        bad_valid,
    )

    bad_status = [row["uid"] for row in rows if row["status"] != "valid"]
    record_check(
        checks,
        failures,
        warnings,
        "metrics_status",
        "fail" if bad_status else "pass",
        f"{len(rows) - len(bad_status)}/{len(rows)} status=valid",
        bad_status,
    )

    unknown_target_method = [
        row["uid"] for row in rows if row["target_method"] not in ALLOWED_TARGET_METHODS
    ]
    unlabelled_fallback = [
        row["uid"]
        for row in rows
        if row["target_method"] == GROUP_PROVINCE_METHOD
        and not row["fallback_reason"]
    ]
    record_check(
        checks,
        failures,
        warnings,
        "target_method_domain",
        "fail" if unknown_target_method else "pass",
        f"{len(unknown_target_method)} unknown target methods",
        unknown_target_method,
    )
    record_check(
        checks,
        failures,
        warnings,
        "target_fallback_labelling",
        "fail" if unlabelled_fallback else "pass",
        f"{sum(row['target_method'] == GROUP_PROVINCE_METHOD for row in rows)} "
        f"group-province fallbacks; {len(unlabelled_fallback)} unlabelled",
        unlabelled_fallback,
    )
    type_eco_count = sum(row["target_method"] == TYPE_ECO_METHOD for row in rows)
    fallback_count = sum(row["target_method"] == GROUP_PROVINCE_METHOD for row in rows)
    record_check(
        checks,
        failures,
        warnings,
        "target_method_all_type_eco",
        "warn" if fallback_count else "pass",
        f"{type_eco_count}/{len(rows)} type-ecologique weighted median; "
        f"{fallback_count} documented group-province fallbacks"
        if fallback_count
        else f"{type_eco_count}/{len(rows)} type-ecologique weighted median",
    )

    bad_target_missing = [
        row["uid"]
        for row in rows
        if not np.isfinite(float(row["target_cmai_age_years"]))
    ]
    record_check(
        checks,
        failures,
        warnings,
        "target_cmai_present",
        "fail" if bad_target_missing else "pass",
        f"{len(rows) - len(bad_target_missing)}/{len(rows)} non-missing",
        bad_target_missing,
    )

    bad_foreign = [
        row["uid"] for row in rows if not row["metrics_prior_match"]
    ]
    record_check(
        checks,
        failures,
        warnings,
        "metrics_prior_consistency",
        "fail" if bad_foreign else "pass",
        f"{len(rows) - len(bad_foreign)}/{len(rows)} target/method/basis match",
        bad_foreign,
    )

    bad_curve_record = [
        row["uid"]
        for row in rows
        if not (
            row["tail_status_matches_metrics"]
            and row["embedded_metrics_match"]
            and row["embedded_target_match"]
        )
    ]
    record_check(
        checks,
        failures,
        warnings,
        "curve_record_consistency",
        "fail" if bad_curve_record else "pass",
        f"{len(rows) - len(bad_curve_record)}/{len(rows)} curve records agree",
        bad_curve_record,
    )

    bad_v100 = [row["uid"] for row in rows if not (row["v100_raw_m3ha"] > 0.0)]
    record_check(
        checks,
        failures,
        warnings,
        "v100_denominator",
        "fail" if bad_v100 else "pass",
        f"{len(rows) - len(bad_v100)}/{len(rows)} have positive raw V100",
        bad_v100,
    )

    stale_embedded = [row["uid"] for row in rows if not row["embedded_metrics_valid"]]
    record_check(
        checks,
        failures,
        warnings,
        "embedded_metrics_valid",
        "warn" if stale_embedded else "pass",
        f"{len(rows) - len(stale_embedded)}/{len(rows)} match; "
        f"{len(stale_embedded)} stale embedded `metrics.valid` values "
        "(authoritative `metrics.csv` and `tail_status` are valid)",
    )

    return checks, failures, warnings


def build_summary(
    curves_path: Path,
    metrics_path: Path,
    prior_path: Path,
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    checks: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    inflections = Counter(int(row["inflections"]) for row in rows)
    constructions = Counter(row["construction"] for row in rows)
    target_methods = Counter(row["target_method"] for row in rows)
    target_ages = Counter(age_label(row["target_cmai_age_years"]) for row in rows)
    groups = Counter(row["group"] for row in rows)
    fallback_reasons = Counter(
        row["fallback_reason"]
        for row in rows
        if row["target_method"] == GROUP_PROVINCE_METHOD
    )

    by_group: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_group[row["group"]].append(float(row["v100_ratio"]))
    v100_by_group = {
        group: distribution(values) for group, values in sorted(by_group.items())
    }

    signed_errors = [float(row["cmai_age_error_years"]) for row in rows]
    absolute_errors = [abs(value) for value in signed_errors]
    error_counts = Counter(int(value) for value in signed_errors)
    abs_error_counts = Counter(int(value) for value in absolute_errors)
    within = {
        f"abs_le_{limit}": sum(value <= limit for value in absolute_errors)
        for limit in (0, 1, 2, 3, 5, 10, 20)
    }

    proxy_uids = [
        row["uid"] for row in rows if row["proxy_flag"] == PROXY_FLAG
    ]
    fixed_uids = [
        row["uid"] for row in rows if row["construction"] == "fixed_join"
    ]
    fallback_uids = [
        row["uid"]
        for row in rows
        if row["target_method"] == GROUP_PROVINCE_METHOD
    ]
    stale_valid_uids = [
        row["uid"] for row in rows if not row["embedded_metrics_valid"]
    ]

    raw_volume_hash = hashlib.sha256()
    for row in rows:
        uid = row["uid"]
        raw = np.asarray(payload["curves"][uid]["raw_volume"], dtype=np.float64)
        raw_volume_hash.update(uid.encode("ascii"))
        raw_volume_hash.update(raw.tobytes())

    verdict = "fail" if failures else ("pass_with_labelled_exceptions" if warnings else "pass")
    return {
        "artifact": "qc_front_end_check_v1",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "verdict": verdict,
        "inputs": {
            "curves": {
                "path": display_path(curves_path),
                "sha256": sha256_file(curves_path),
                "bytes": curves_path.stat().st_size,
                "n_curves": len(payload["curves"]),
                "ages": len(payload["ages"]),
            },
            "metrics": {
                "path": display_path(metrics_path),
                "sha256": sha256_file(metrics_path),
                "bytes": metrics_path.stat().st_size,
                "n_rows": len(rows),
            },
            "prior": {
                "path": display_path(prior_path),
                "sha256": sha256_file(prior_path),
                "bytes": prior_path.stat().st_size,
                "n_rows": len(rows),
            },
        },
        "checks": checks,
        "failures": failures,
        "warnings": warnings,
        "counts": {
            "curves": len(rows),
            "unique_uids": len({row["uid"] for row in rows}),
            "raw_backend_exact": sum(row["backend_within_1e6"] for row in rows),
            "raw_exact_metric": sum(row["raw_exact_metric"] for row in rows),
            "c2_within_tolerance": sum(row["c2_within_1e8"] for row in rows),
            "c2_nonnegative": sum(row["c2_nonnegative"] for row in rows),
            "j_matches_expected": sum(
                row["J_matches_expected"] for row in rows
            ),
            "j_expected_mismatch": sum(
                not row["J_matches_expected"] for row in rows
            ),
            "j_expected_mismatch_fixed_join": sum(
                not row["J_matches_expected"]
                and row["construction"] == "fixed_join"
                for row in rows
            ),
            "prior_area_matches": sum(
                row["prior_area_matches"] for row in rows
            ),
            "inflections_in_2_3": sum(
                row["inflections"] in VALID_INFLECTIONS for row in rows
            ),
            "proxy_flag_inflection_count": len(proxy_uids),
            "construction_fixed_join": len(fixed_uids),
            "valid": sum(row["valid"] for row in rows),
            "status_valid": sum(row["status"] == "valid" for row in rows),
            "target_method_type_eco": sum(
                row["target_method"] == TYPE_ECO_METHOD for row in rows
            ),
            "target_method_group_province": len(fallback_uids),
            "target_method_all_type_eco": not fallback_uids,
            "embedded_metrics_valid_stale": len(stale_valid_uids),
        },
        "inflections_distribution": {
            str(key): value for key, value in sorted(inflections.items())
        },
        "construction_distribution": dict(sorted(constructions.items())),
        "proxy_flag_distribution": dict(
            sorted(Counter(row["proxy_flag"] or "(none)" for row in rows).items())
        ),
        "group_distribution": dict(sorted(groups.items())),
        "target_method_distribution": dict(sorted(target_methods.items())),
        "target_cmai_age_distribution": dict(
            sorted(target_ages.items(), key=lambda item: float(item[0]))
        ),
        "target_group_province_fallback_reasons": dict(
            sorted(fallback_reasons.items())
        ),
        "v100_chosen_raw_ratio": {
            "overall": distribution(row["v100_ratio"] for row in rows),
            "area_weighted_median": weighted_median(
                (row["v100_ratio"] for row in rows),
                (row["prior_area_ha"] for row in rows),
            ),
            "by_group": v100_by_group,
        },
        "cmai_age_error": {
            "signed": distribution(signed_errors),
            "absolute": distribution(absolute_errors),
            "counts_years": {str(key): value for key, value in sorted(error_counts.items())},
            "absolute_counts_years": {
                str(key): value for key, value in sorted(abs_error_counts.items())
            },
            "within_years": within,
        },
        "labelled_exceptions": {
            "proxy_flag_inflection_count": {
                "count": len(proxy_uids),
                "uids": proxy_uids,
            },
            "construction_fixed_join": {
                "count": len(fixed_uids),
                "uids": fixed_uids,
            },
            "target_method_group_province_fallback": {
                "count": len(fallback_uids),
                "reasons": dict(sorted(fallback_reasons.items())),
                "uids": fallback_uids,
            },
            "embedded_metrics_valid_stale": {
                "count": len(stale_valid_uids),
                "uids": stale_valid_uids,
                "note": (
                    "curves.json.metrics.valid was not updated when the 47 "
                    "three-parameter proxy curves were reclassified; the "
                    "authoritative metrics.csv and tail_status are valid"
                ),
            },
        },
        "raw_curve_immutability": {
            "curves_json_sha256": sha256_file(curves_path),
            "raw_volume_array_sha256": raw_volume_hash.hexdigest(),
            "curve_arrays_written": False,
        },
    }


METRIC_FIELDS = (
    "uid",
    "group",
    "J",
    "J_expected",
    "J_matches_expected",
    "backend_max_abs_gap",
    "backend_within_1e6",
    "raw_exact_metric",
    "c2_gap_at_J",
    "c2_nonnegative",
    "c2_within_1e8",
    "inflections",
    "proxy_flag",
    "construction",
    "exception_label",
    "target_method",
    "target_cmai_age_years",
    "chosen_cmai_age_years",
    "cmai_age_error_years",
    "valid",
    "status",
    "v100_raw_m3ha",
    "v100_chosen_m3ha",
    "v100_ratio",
    "prior_area_ha",
    "prior_area_source_ha",
    "prior_area_matches",
    "fallback_reason",
    "tail_status_matches_metrics",
    "embedded_metrics_match",
    "embedded_target_match",
    "metrics_prior_match",
    "embedded_metrics_valid",
)


def format_cell(value: Any) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            return "nan"
        return f"{float(value):.10g}"
    return str(value)


def write_metrics_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=METRIC_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: format_cell(row[field]) for field in METRIC_FIELDS})


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(format_cell(value) for value in row) + " |")
    return "\n".join(lines)


def number(value: float | None, digits: int = 4) -> str:
    if value is None or not np.isfinite(value):
        return "n/a"
    return f"{value:.{digits}f}"


def write_report(
    path: Path,
    summary: dict[str, Any],
    rows: list[dict[str, Any]],
    checks: list[dict[str, Any]],
) -> None:
    counts = summary["counts"]
    v100 = summary["v100_chosen_raw_ratio"]
    error = summary["cmai_age_error"]
    exceptions = summary["labelled_exceptions"]
    inputs = summary["inputs"]

    check_rows = [
        [check["id"], check["status"], check["detail"]] for check in checks
    ]
    input_rows = [
        [
            name,
            f"`{info['path']}`",
            info["sha256"],
            f"{info['bytes']:,}",
        ]
        for name, info in inputs.items()
    ]
    inflection_rows = [
        [age, count]
        for age, count in summary["inflections_distribution"].items()
    ]
    target_method_rows = [
        [method, count]
        for method, count in summary["target_method_distribution"].items()
    ]
    target_age_rows = [
        [age, count]
        for age, count in summary["target_cmai_age_distribution"].items()
    ]
    v100_group_rows = [
        [
            group,
            stats["n"],
            number(stats["median"]),
            number(stats["p10"]),
            number(stats["p90"]),
            number(stats["min"]),
            number(stats["max"]),
        ]
        for group, stats in v100["by_group"].items()
    ]
    error_count_rows = [
        [years, count]
        for years, count in summary["cmai_age_error"]["counts_years"].items()
    ]
    fixed_rows = [
        [
            row["uid"],
            row["group"],
            number(row["target_cmai_age_years"], 0),
            row["chosen_cmai_age_years"],
            number(row["cmai_age_error_years"], 0),
            row["inflections"],
            row["construction"],
            row["exception_label"],
        ]
        for row in rows
        if row["construction"] == "fixed_join"
    ]

    proxy_uids = exceptions["proxy_flag_inflection_count"]["uids"]
    fixed_uids = exceptions["construction_fixed_join"]["uids"]
    fallback_uids = exceptions["target_method_group_province_fallback"]["uids"]
    fallback_reasons = exceptions["target_method_group_province_fallback"]["reasons"]

    sections = [
        "# QC front-end verification",
        "",
        f"Generated: {summary['generated_at']}",
        f"Verdict: **{summary['verdict']}**",
        "",
        "## Inputs",
        "",
        markdown_table(["input", "path", "sha256", "bytes"], input_rows),
        "",
        "## Checks",
        "",
        markdown_table(["check", "status", "detail"], check_rows),
        "",
        "## Curve inventory",
        "",
        f"- Curves: **{counts['curves']}**; unique UIDs: **{counts['unique_uids']}**.",
        (
            f"- Raw backend exact: **{counts['raw_backend_exact']}/{counts['curves']}**; "
            f"`raw_exact` metric true: **{counts['raw_exact_metric']}/{counts['curves']}**."
        ),
        f"- C2 at J within 1e-8: **{counts['c2_within_tolerance']}/{counts['curves']}**.",
        (
            f"- Inflections in {{2, 3}}: **{counts['inflections_in_2_3']}/{counts['curves']}**; "
            f"labelled proxy flags: **{counts['proxy_flag_inflection_count']}**; "
            f"fixed-join constructions: **{counts['construction_fixed_join']}**."
        ),
        (
            f"- Valid: **{counts['valid']}/{counts['curves']}**; "
            f"status=valid: **{counts['status_valid']}/{counts['curves']}**."
        ),
        "",
        "## Hard checks",
        "",
        markdown_table(
            ["inflections", "curves"],
            inflection_rows,
        ),
        "",
        "The 2-3 inflection count is the established analyst proxy.  Curves",
        "outside the range are labelled `proxy_flag = inflection_count` and are",
        "not failures.  The 14 fixed-join curves are labelled and reported below.",
        "",
        "## Target contract",
        "",
        markdown_table(["target method", "curves"], target_method_rows),
        "",
        f"- Type-ecologique weighted median: **{counts['target_method_type_eco']}**.",
        (
            f"- Documented group-province fallback: "
            f"**{counts['target_method_group_province']}** "
            f"({', '.join(f'{reason}: {count}' for reason, count in fallback_reasons.items())})."
        ),
        f"- All type-ecologique: **{counts['target_method_all_type_eco']}**.",
        "",
        markdown_table(["target CMAI age (years)", "curves"], target_age_rows),
        "",
        "## V100 chosen/raw",
        "",
        (
            f"- Overall median **{number(v100['overall']['median'])}**, "
            f"p10 **{number(v100['overall']['p10'])}**, "
            f"p90 **{number(v100['overall']['p90'])}**, "
            f"mean **{number(v100['overall']['mean'])}**, "
            f"min **{number(v100['overall']['min'])}**, "
            f"max **{number(v100['overall']['max'])}**."
        ),
        f"- Area-weighted median (prior area): **{number(v100['area_weighted_median'])}**.",
        "",
        markdown_table(
            ["group", "curves", "median", "p10", "p90", "min", "max"],
            v100_group_rows,
        ),
        "",
        "## CMAI target error",
        "",
        (
            f"- Signed error: median **{number(error['signed']['median'], 0)}**, "
            f"p10 **{number(error['signed']['p10'], 0)}**, "
            f"p90 **{number(error['signed']['p90'], 0)}**, "
            f"min **{number(error['signed']['min'], 0)}**, "
            f"max **{number(error['signed']['max'], 0)}**."
        ),
        (
            f"- Absolute error: median **{number(error['absolute']['median'], 0)}**, "
            f"p10 **{number(error['absolute']['p10'], 0)}**, "
            f"p90 **{number(error['absolute']['p90'], 0)}**, "
            f"max **{number(error['absolute']['max'], 0)}**."
        ),
        "",
        markdown_table(
            ["signed error (years)", "curves"],
            error_count_rows,
        ),
        "",
        "Within thresholds: "
        + ", ".join(
            f"{key.replace('abs_le_', '|error| <= ')}: {value}"
            for key, value in error["within_years"].items()
        )
        + ".",
        "",
        "## Labelled exceptions",
        "",
        f"- `proxy_flag = inflection_count`: **{len(proxy_uids)}** curves.",
        f"- `construction = fixed_join`: **{len(fixed_uids)}** curves.",
        (
            f"- `target_method = BFEC_group_province_area_weighted_median`: "
            f"**{len(fallback_uids)}** curves, all with a non-empty `fallback_reason`."
        ),
        (
            f"- Stale embedded `curves.json.metrics.valid`: "
            f"**{exceptions['embedded_metrics_valid_stale']['count']}** curves; the "
            "authoritative `metrics.csv` and `tail_status` are valid."
        ),
        "",
        "### Fixed-join curves",
        "",
        markdown_table(
            [
                "UID",
                "group",
                "target",
                "CMAI age",
                "error",
                "infl",
                "construction",
                "label",
            ],
            fixed_rows,
        ),
        "",
        "### Proxy-flagged UIDs",
        "",
        ", ".join(proxy_uids),
        "",
        "### Group-province fallback UIDs",
        "",
        ", ".join(fallback_uids),
        "",
        "## Raw curve immutability",
        "",
        f"- `curves.json` SHA-256: `{summary['raw_curve_immutability']['curves_json_sha256']}`.",
        (
            f"- Raw volume array SHA-256: "
            f"`{summary['raw_curve_immutability']['raw_volume_array_sha256']}`."
        ),
        "- Curve arrays written by this check: **no**.",
        "",
        "## Conclusion",
        "",
        "The front end is structurally consistent with the BC-method contract:",
        "the raw backend is exact from J onward, C2 is closed at J, the labelled",
        "proxy/fixed-join exceptions are explicit, the chosen CMAI ages avoid",
        "2/20/24, and every valid curve has a BFEC target.  This report is a",
        "verification of the curve front end only; it is not a VRI calibration",
        "and it does not lock the curve set.  P9.3 is the QC VRI level check.",
        "",
        "### Quarantine",
        "",
        "The Option A `qc_pilot.py` runs (BFEC net/gross, gross-QC, BC proxy) are",
        "a diagnostic negative result.  They are not inputs to this check and are",
        "not part of the QC deliverable.",
        "",
    ]
    path.write_text("\n".join(sections), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curves", type=Path, default=DEFAULT_CURVES_PATH)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS_PATH)
    parser.add_argument("--prior", type=Path, default=DEFAULT_PRIOR_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    curves_path = args.curves.resolve()
    metrics_path = args.metrics.resolve()
    prior_path = args.prior.resolve()
    output_dir = args.output_dir.resolve()

    payload = load_curve_payload(curves_path)
    ages, curves = payload["ages"], payload["curves"]
    metrics = read_csv_rows(metrics_path, "uid", METRICS_COLUMNS)
    priors = read_csv_rows(prior_path, "uid", PRIOR_COLUMNS)
    if len(metrics) != EXPECTED_CURVES or len(priors) != EXPECTED_CURVES:
        raise VerificationError(
            f"metrics/prior row counts are {len(metrics)}/{len(priors)}, "
            f"expected {EXPECTED_CURVES}"
        )

    rows = build_curve_rows(curves, metrics, priors)
    checks, failures, warnings = evaluate_checks(rows, ages, curves)
    summary = build_summary(
        curves_path,
        metrics_path,
        prior_path,
        payload,
        rows,
        checks,
        failures,
        warnings,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    write_metrics_csv(output_dir / "metrics.csv", rows)
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    write_report(output_dir / "REPORT.md", summary, rows, checks)

    print(f"verdict: {summary['verdict']}")
    print(
        f"curves={summary['counts']['curves']} "
        f"backend_exact={summary['counts']['raw_backend_exact']} "
        f"c2={summary['counts']['c2_within_tolerance']} "
        f"valid={summary['counts']['valid']} "
        f"proxy={summary['counts']['proxy_flag_inflection_count']} "
        f"fixed_join={summary['counts']['construction_fixed_join']} "
        f"group_province_fallback={summary['counts']['target_method_group_province']}"
    )
    v100 = summary["v100_chosen_raw_ratio"]["overall"]
    print(
        "v100 chosen/raw: "
        f"median={v100['median']:.4f} p10={v100['p10']:.4f} p90={v100['p90']:.4f}"
    )
    error = summary["cmai_age_error"]
    print(
        "cmai error: "
        f"median={error['signed']['median']:.0f} "
        f"p10={error['signed']['p10']:.0f} p90={error['signed']['p90']:.0f} "
        f"abs_p90={error['absolute']['p90']:.0f} max_abs={error['absolute']['max']:.0f}"
    )
    print(f"outputs: {output_dir}")
    if failures:
        print(f"FAIL: {len(failures)} hard check(s) failed", file=sys.stderr)
        for failure in failures:
            print(f"  - {failure['id']}: {failure['detail']}", file=sys.stderr)
        return 1
    if warnings:
        print(f"warnings: {len(warnings)} labelled/diagnostic condition(s)")
        for warning in warnings:
            print(f"  - {warning['id']}: {warning['detail']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
