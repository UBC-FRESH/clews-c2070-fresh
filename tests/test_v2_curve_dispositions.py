"""Tests for committed v2 model dispositions and curve classification."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from workflows.national.transform import audit_v2_curves as audit
from workflows.national.transform import v2

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = REPO_ROOT / "workflows/national/transform/config"
FLAGS_PATH = CONFIG_DIR / "v2_model_flags.json"
MODELS_PATH = CONFIG_DIR / "v2_models.json"


def _fake_metrics() -> dict:
    return {
        "cmai_peak": 3.0,
        "flag_cmai_age_lt10": 0,
        "flag_old_age_collapse": 0,
    }


def _flat_curve() -> tuple[np.ndarray, np.ndarray]:
    raw = np.full(200, 100.0)
    return raw, raw.copy()


def test_committed_model_flags_cover_every_model() -> None:
    models = v2.load_models()
    flags = audit.load_model_flags()
    assert set(flags) == set(models)
    assert len(flags) == 19
    for item in flags.values():
        assert item["operational_policy"] in audit.OPERATIONAL_POLICIES
        assert item["reasons"]
        assert item["evidence"]
        assert int(item["counts"]["modelled"]) >= 0


def test_model_flag_counts_match_audit_contract() -> None:
    payload = json.loads(FLAGS_PATH.read_text(encoding="utf-8"))
    counts = [item["counts"] for item in payload["models"]]
    assert sum(item["modelled"] for item in counts) == 487
    assert sum(item["zero_any_age"] for item in counts) == 198
    assert sum(item["zero_in_fitted_range"] for item in counts) == 132
    assert sum(item["juvenile_suppression_harmful"] for item in counts) == 195
    assert sum(item["operational_excluded"] for item in counts) == 214


def test_models_json_points_to_committed_flags() -> None:
    payload = json.loads(MODELS_PATH.read_text(encoding="utf-8"))
    assert payload["quality_flags"] == FLAGS_PATH.name
    assert FLAGS_PATH.is_file()


def test_zero_at_age1_is_valid() -> None:
    raw, arr = _flat_curve()
    raw[0] = 0.0
    arr[0] = 0.0
    result = audit.classify_v2_curve(
        {"domain": "coastal", "group": "deciduous", "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["zero_class"] == "valid_zero_at_age1"
    assert result["operational_eligible"] == 1


def test_zero_inside_fitted_range_is_invalid_and_excluded() -> None:
    raw, arr = _flat_curve()
    arr[9] = 0.0  # age 10, inside [10, 200]
    result = audit.classify_v2_curve(
        {"domain": "dry_interior", "group": "pine", "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["zero_class"] == "invalid_zero_in_fitted_range"
    assert result["hard_unusable"] == 1
    assert result["operational_eligible"] == 0
    assert result["disposition"] == "exclude_operational"


def test_zero_before_fitted_range_is_presentation_rounding() -> None:
    raw, arr = _flat_curve()
    arr[0] = 0.0  # age 1, before [10, 200]
    result = audit.classify_v2_curve(
        {"domain": "boreal_spruce_fir", "group": "spruce_fir",
         "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["zero_class"] == "invalid_zero_extrapolated_rounding"
    assert result["hard_unusable"] == 0
    assert result["operational_eligible"] == 0


def test_all_zero_curve_is_explicit() -> None:
    raw = np.full(200, 100.0)
    result = audit.classify_v2_curve(
        {"domain": "dry_interior", "group": "pine", "model_age_range": [10, 200]},
        np.zeros(200),
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["zero_class"] == "all_zero_curve"
    assert result["hard_unusable"] == 1
    assert result["operational_eligible"] == 0


def test_harmful_juvenile_suppression_is_excluded() -> None:
    raw, arr = _flat_curve()
    arr[19] = 0.5  # ratio 0.005 at age 20 with raw 100
    result = audit.classify_v2_curve(
        {"domain": "moist_interior", "group": "spruce_fir",
         "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmful"
    assert result["operational_eligible"] == 0


def test_harmless_juvenile_delay_stays_operational() -> None:
    raw, arr = _flat_curve()
    arr[19] = 15.0  # ratio 0.15 at age 20 with raw 100
    result = audit.classify_v2_curve(
        {"domain": "moist_interior", "group": "larch", "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["juvenile_ratio_class"] == "juvenile_ratio_extreme_harmless"
    assert result["operational_eligible"] == 1
    assert result["disposition"] == "include_flagged"


def test_mature_ratio_extreme_is_a_data_supported_flag() -> None:
    raw, arr = _flat_curve()
    arr[99] = 250.0  # ratio 2.5 at age 100
    flags = {
        ("BC", "coastal_spruce", "spruce_fir"): {
            "operational_policy": "all_curves",
            "reasons": ["mature_ratio_extreme_data_supported"],
        }
    }
    result = audit.classify_v2_curve(
        {"domain": "coastal_spruce", "group": "spruce_fir",
         "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags=flags,
    )
    assert result["mature_ratio_class"] == "mature_ratio_extreme_data_supported"
    assert result["hard_unusable"] == 0
    assert result["operational_eligible"] == 0
    assert result["disposition"] == "review_required"
    assert result["disposition_reason"].startswith("review_required:")


def test_qc_delay_and_midage_flags_are_explicit() -> None:
    raw, arr = _flat_curve()
    arr[19] = 17.4  # ratio 0.174 at age 20
    flags = {
        ("QC", "boreal_moss", "spruce_fir"): {
            "operational_policy": "all_curves",
            "reasons": ["qc_young_delay_exaggerated", "qc_midage_hump_flattened"],
        }
    }
    result = audit.classify_v2_curve(
        {"domain": "boreal_moss", "group": "spruce_fir",
         "model_age_range": [20, 200]},
        arr,
        raw,
        province="QC",
        metrics=_fake_metrics(),
        model_flags=flags,
    )
    assert result["qc_young_delay_class"] == "qc_young_delay_exaggerated"
    assert result["qc_shape_class"] == "qc_midage_hump_flattened"
    assert result["operational_eligible"] == 1
    assert "qc_young_delay_exaggerated" in result["model_flag_reasons"]


def test_exclude_all_policy_overrides_clean_curve() -> None:
    raw, arr = _flat_curve()
    flags = {
        ("QC", "temperate_hardwood", "spruce_fir"): {
            "operational_policy": "exclude_all_curves",
            "reasons": ["invalid_zero_in_fitted_range"],
        }
    }
    result = audit.classify_v2_curve(
        {"domain": "temperate_hardwood", "group": "spruce_fir",
         "model_age_range": [10, 130]},
        arr,
        raw,
        province="QC",
        metrics=_fake_metrics(),
        model_flags=flags,
    )
    assert result["operational_eligible"] == 0
    assert result["disposition"] == "exclude_operational"
    assert result["disposition_reason"].startswith("model_excluded:")


def test_missing_model_flag_fails_loud() -> None:
    raw, arr = _flat_curve()
    with pytest.raises(FileNotFoundError):
        audit.load_model_flags(Path("/nonexistent/v2_model_flags.json"))
    # A missing key is not silently invented: it falls back to per_curve and is
    # flagged by the dedicated config test above.
    result = audit.classify_v2_curve(
        {"domain": "unknown", "group": "pine", "model_age_range": [10, 200]},
        arr,
        raw,
        province="BC",
        metrics=_fake_metrics(),
        model_flags={},
    )
    assert result["model_operational_policy"] == "per_curve"
