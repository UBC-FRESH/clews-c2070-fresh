"""The forest envelope is not a bounding land base.

Two independent demonstrations, written to ``envelope_bound.json``:

1. Units whose own jurisdiction publishes an operable area *larger* than the
   envelope measured inside that unit's polygon.
2. BC TSAs whose FAIB THLB layer carries ``thlb_fact`` rows that are null.  Those
   rows contribute 0 ha of THLB, so the measured ratio is a lower bound; the
   upper bound is the ratio if every null row were counted at its full area.

Nothing here re-scales the envelope and nothing here is a supply figure.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sources import Unit, parse_all  # noqa: E402

OUT = Path(__file__).parent
BC_NULL_FIELD_AUDIT = Path("/tmp/opencode/bc_scale/null_field_audit.json")


def load_null_field_audit() -> dict[str, dict[str, float]]:
    """Parse the BC null-field audit at the boundary; fail loudly if it is absent."""
    if not BC_NULL_FIELD_AUDIT.exists():
        raise FileNotFoundError(f"required BC null-field audit missing: {BC_NULL_FIELD_AUDIT}")
    audit = json.loads(BC_NULL_FIELD_AUDIT.read_text())
    if not audit:
        raise ValueError(f"BC null-field audit is empty: {BC_NULL_FIELD_AUDIT}")
    return audit


def units_exceeding_their_envelope(units: list[Unit]) -> list[dict[str, object]]:
    """Every unit whose published figure is larger than its own envelope."""
    return [
        {
            "unit": u.key,
            "name": u.unit_name,
            "province": u.province,
            "definition_label": u.definition_label,
            "figure_ha": u.figure_ha,
            "envelope_ha": u.envelope_ha,
            "ratio": u.ratio,
            "excess_ha": u.figure_ha - u.envelope_ha,
        }
        for u in units if u.ratio > 1.0
    ]


def null_fact_rows(units: list[Unit], audit: dict[str, dict[str, float]]) -> list[dict[str, object]]:
    """Per BC TSA: what the null ``thlb_fact`` rows hide, and the ratio's upper bound."""
    by_code = {u.unit_code: u for u in units if u.province == "BC"}
    rows: list[dict[str, object]] = []
    for code in sorted(audit, key=int):
        if code not in by_code:
            raise ValueError(f"null-field audit names TSA {code}, which is not in the unit table")
        unit = by_code[code]
        entry = audit[code]
        null_area_ha = float(entry["area_ha_null_thlb_fact"])
        upper_bound_ha = unit.figure_ha + null_area_ha
        rows.append({
            "unit": unit.key,
            "name": unit.unit_name,
            "rows": int(entry["rows"]),
            "rows_null_thlb_fact": int(entry["rows_null_thlb_fact"]),
            "area_ha_null_thlb_fact": null_area_ha,
            "thlb_area_ha_carried_by_null_rows": float(entry["thlb_area_ha_null_rows"]),
            "published_thlb_ha": unit.figure_ha,
            "envelope_ha": unit.envelope_ha,
            "measured_ratio": unit.ratio,
            "upper_bound_ratio_if_null_rows_counted_in_full": upper_bound_ha / unit.envelope_ha,
            "exceeds_envelope_at_upper_bound":
                upper_bound_ha / unit.envelope_ha > 1.0,
        })
    return rows


def main() -> None:
    units = parse_all()
    audit = load_null_field_audit()
    exceeding = units_exceeding_their_envelope(units)
    null_rows = null_fact_rows(units, audit)

    payload = {
        "envelope_is_a_bounding_land_base": False,
        "unit_count": len(units),
        "units_whose_figure_exceeds_their_envelope": exceeding,
        "bc_tsa_null_thlb_fact_rows": null_rows,
        "bc_null_row_area_ha_total": sum(r["area_ha_null_thlb_fact"] for r in null_rows),
        "bc_tsa_count_with_null_rows": len(null_rows),
        "bc_tsa_count_exceeding_envelope_at_upper_bound":
            sum(1 for r in null_rows if r["exceeds_envelope_at_upper_bound"]),
    }
    (OUT / "envelope_bound.json").write_text(json.dumps(payload, indent=2, default=str))

    for row in exceeding:
        print(f"  {row['unit']:<10} ratio {row['ratio']:.4f}  figure {row['figure_ha']:,.1f} ha"
              f"  envelope {row['envelope_ha']:,.1f} ha")
    for row in null_rows:
        print(f"  {row['unit']:<10} ratio {row['measured_ratio']:.4f}"
              f"  upper bound {row['upper_bound_ratio_if_null_rows_counted_in_full']:.4f}"
              f"  null area {row['area_ha_null_thlb_fact']:,.0f} ha")
    print(f"\nwrote {OUT / 'envelope_bound.json'}")


if __name__ == "__main__":
    main()
