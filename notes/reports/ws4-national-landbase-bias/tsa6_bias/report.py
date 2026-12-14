#!/usr/bin/env python3
"""Assemble the six-TSA proxy-vs-THLB report from the per-TSA measurements.

Read-only.  Writes nothing outside /tmp/opencode.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

OUT_DIR = Path("/tmp/opencode/tsa6_bias")
ORDER = ("23", "26", "24", "13", "08", "04")


def load() -> dict[str, dict[str, Any]]:
    payloads = {}
    for number in ORDER:
        path = OUT_DIR / f"tsa{number}" / "measurement.json"
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        payloads[number] = json.loads(path.read_text())
    return payloads


def fmt(value: float, digits: int = 6) -> str:
    return f"{value:,.{digits}f}"


def describe(values: list[float]) -> dict[str, float]:
    mean = statistics.fmean(values)
    sd_sample = statistics.stdev(values)
    sd_population = statistics.pstdev(values)
    return {
        "n": len(values),
        "min": min(values),
        "max": max(values),
        "max_over_min": max(values) / min(values),
        "mean": mean,
        "median": statistics.median(values),
        "stdev_sample": sd_sample,
        "stdev_population": sd_population,
        "cv_sample": sd_sample / mean,
        "cv_population": sd_population / mean,
    }


def pearson(xs: list[float], ys: list[float]) -> float:
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(
        sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)
    )
    return num / den if den else float("nan")


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    position = 0
    while position < len(order):
        end = position
        while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
            end += 1
        average = (position + end) / 2.0 + 1.0
        for index in range(position, end + 1):
            out[order[index]] = average
        position = end + 1
    return out


def spearman(xs: list[float], ys: list[float]) -> float:
    return pearson(ranks(xs), ranks(ys))


def main() -> int:
    payloads = load()

    headline = {
        number: payload["ratios"]["managed_over_published_thlb"]
        for number, payload in payloads.items()
    }
    layer_basis = {
        number: payload["ratios"]["managed_over_faib_layer_thlb"]
        for number, payload in payloads.items()
    }
    thlb_share = {
        number: payload["ratios"]["published_thlb_over_published_glb"]
        for number, payload in payloads.items()
    }
    layer_share = {
        number: payload["ratios"]["faib_layer_thlb_over_published_glb"]
        for number, payload in payloads.items()
    }
    proxy_share = {
        number: payload["ratios"]["managed_over_published_glb"]
        for number, payload in payloads.items()
    }
    treed_share = {
        number: payload["ratios"]["treed_over_published_glb"]
        for number, payload in payloads.items()
    }

    numbers = list(ORDER)
    summary = {
        "headline_published_basis": describe([headline[n] for n in numbers]),
        "layer_basis": describe([layer_basis[n] for n in numbers]),
        "proxy_over_glb": describe([proxy_share[n] for n in numbers]),
        "treed_over_glb": describe([treed_share[n] for n in numbers]),
        "thlb_over_glb": describe([thlb_share[n] for n in numbers]),
        "correlations": {
            "pearson_ratio_vs_thlb_share": pearson(
                [headline[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
            "spearman_ratio_vs_thlb_share": spearman(
                [headline[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
            "pearson_ratio_vs_layer_thlb_share": pearson(
                [layer_basis[n] for n in numbers], [layer_share[n] for n in numbers]
            ),
            "spearman_ratio_vs_layer_thlb_share": spearman(
                [layer_basis[n] for n in numbers], [layer_share[n] for n in numbers]
            ),
            "pearson_proxy_share_vs_thlb_share": pearson(
                [proxy_share[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
            "spearman_proxy_share_vs_thlb_share": spearman(
                [proxy_share[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
            "pearson_treed_share_vs_thlb_share": pearson(
                [treed_share[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
            "spearman_treed_share_vs_thlb_share": spearman(
                [treed_share[n] for n in numbers], [thlb_share[n] for n in numbers]
            ),
        },
        "per_tsa": {
            number: {
                "name": payloads[number]["name"],
                "managed_over_published_thlb": headline[number],
                "managed_over_faib_layer_thlb": layer_basis[number],
                "thlb_over_glb_published": thlb_share[number],
                "thlb_over_glb_layer": layer_share[number],
                "proxy_over_glb": proxy_share[number],
                "treed_over_glb": treed_share[number],
            }
            for number in numbers
        },
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))

    lines: list[str] = []
    add = lines.append
    add("=" * 100)
    add("HEADLINE - proxy managed / published THLB, six BC TSAs")
    add("=" * 100)
    add(
        f"{'TSA':>4s} {'name':>16s} {'proxy managed ha':>18s} "
        f"{'published THLB ha':>18s} {'RATIO':>10s} {'layer-THLB basis':>17s}"
    )
    for number in numbers:
        payload = payloads[number]
        add(
            f"{number:>4s} {payload['name']:>16s} "
            f"{payload['totals']['managed_ha']:18,.3f} "
            f"{payload['published']['thlb_ha']:18,.3f} "
            f"{headline[number]:10.6f} {layer_basis[number]:17.6f}"
        )
    stats = summary["headline_published_basis"]
    add("")
    add(
        f"min {stats['min']:.6f}  max {stats['max']:.6f}  "
        f"max/min {stats['max_over_min']:.6f}  mean {stats['mean']:.6f}  "
        f"sd {stats['stdev_sample']:.6f}  CV {stats['cv_sample']:.6f}"
    )
    lstats = summary["layer_basis"]
    add(
        f"FAIB-layer basis: min {lstats['min']:.6f}  max {lstats['max']:.6f}  "
        f"max/min {lstats['max_over_min']:.6f}  mean {lstats['mean']:.6f}  "
        f"sd {lstats['stdev_sample']:.6f}  CV {lstats['cv_sample']:.6f}"
    )
    add("")
    add("=" * 100)
    add("TASK 1 - tile sets and coverage (EPSG:3005 ha)")
    add("=" * 100)
    add(
        f"{'TSA':>4s} {'tiles':>6s} {'inside':>7s} {'straddle':>9s} "
        f"{'clipped sum':>16s} {'published GLB':>16s} {'residual':>12s} "
        f"{'land cov %':>11s}"
    )
    for number in numbers:
        coverage = payloads[number]["coverage"]
        add(
            f"{number:>4s} {coverage['tiles']:6d} {coverage['tiles_fully_inside']:7d} "
            f"{coverage['tiles_straddling']:9d} "
            f"{coverage['clipped_area_sum_ha_3005']:16,.3f} "
            f"{coverage['published_glb_ha']:16,.3f} "
            f"{coverage['clipped_minus_published_glb_ha']:12,.3f} "
            f"{coverage['land_coverage_pct']:11.4f}"
        )
    add("")
    add("=" * 100)
    add("TASK 2 - decomposition inside the TSA (EPSG:3005 ha)")
    add("=" * 100)
    add(
        f"{'TSA':>4s} {'treed':>16s} {'CPCAD only':>14s} {'MF20 only':>13s} "
        f"{'MF other only':>15s} {'both':>15s} {'MANAGED':>16s}"
    )
    for number in numbers:
        totals = payloads[number]["totals"]
        add(
            f"{number:>4s} {totals['treed_ha_3005']:16,.3f} "
            f"{totals['cpcad_only_ha']:14,.3f} {totals['mf20_only_ha']:13,.3f} "
            f"{totals['mf_other_only_ha']:15,.3f} {totals['both_ha']:15,.3f} "
            f"{totals['managed_ha']:16,.3f}"
        )
    add("")
    add("MF class 13 (flag) and 11/12 (diagnostic) areas inside the TSA, EPSG:3005 ha")
    for number in numbers:
        payload = payloads[number]
        classes = payload["mf_class_ha_3005"]
        treed_classes = payload["mf_class_treed_ha_3005"]
        add(
            f"  TSA {number}: class13 all={classes.get('13', 0.0):,.3f} "
            f"treed={treed_classes.get('13', 0.0):,.3f} | "
            f"class11 all={classes.get('11', 0.0):,.3f} "
            f"treed={treed_classes.get('11', 0.0):,.3f} | "
            f"class12 all={classes.get('12', 0.0):,.3f} "
            f"treed={treed_classes.get('12', 0.0):,.3f}"
        )
    add("")
    add("=" * 100)
    add("TASK 3 - ratios and published-THLB overlay")
    add("=" * 100)
    add(
        f"{'TSA':>4s} {'proxy/THLB':>11s} {'treed/AFLB':>11s} {'treed/GLB':>10s} "
        f"{'proxy/treed':>12s} {'recall %':>9s} {'prec %':>8s} "
        f"{'THLB out: excl':>16s} {'non-treed':>12s}"
    )
    for number in numbers:
        payload = payloads[number]
        ratios = payload["ratios"]
        overlay = payload["overlay"]
        add(
            f"{number:>4s} {ratios['managed_over_published_thlb']:11.6f} "
            f"{ratios['treed_over_published_aflb']:11.6f} "
            f"{ratios['treed_over_published_glb']:10.6f} "
            f"{ratios['managed_over_treed']:12.6f} "
            f"{overlay['recall_thlb_inside_proxy_pct']:9.4f} "
            f"{overlay['precision_proxy_that_is_thlb_pct']:8.4f} "
            f"{overlay['thlb_on_excluded_ha']:16,.3f} "
            f"{overlay['thlb_on_nontreed_ha']:12,.3f}"
        )
    add("")
    add("rasterised published THLB (thlb_fact x per-pixel EPSG:3005 area)")
    for number in numbers:
        overlay = payloads[number]["overlay"]
        add(
            f"  TSA {number}: in-TSA {overlay['thlb_rasterised_in_tsa_ha']:,.3f} ha "
            f"subcell-wide {overlay['thlb_rasterised_subcell_ha']:,.3f} ha "
            f"(published {payloads[number]['published']['thlb_ha']:,.3f} ha, "
            f"FAIB layer {payloads[number]['published']['faib_layer_thlb_ha']:,.3f} ha)"
        )
    add("")
    add("=" * 100)
    add("TASK 4 - distribution and structure")
    add("=" * 100)
    for key, stats_block in (
        ("proxy/THLB (published basis)", summary["headline_published_basis"]),
        ("proxy/THLB (FAIB layer basis)", summary["layer_basis"]),
        ("proxy managed / GLB", summary["proxy_over_glb"]),
        ("treed / GLB", summary["treed_over_glb"]),
        ("published THLB / GLB", summary["thlb_over_glb"]),
    ):
        add(
            f"{key:32s} min {stats_block['min']:.6f} max {stats_block['max']:.6f} "
            f"max/min {stats_block['max_over_min']:.4f} mean {stats_block['mean']:.6f} "
            f"sd {stats_block['stdev_sample']:.6f} CV {stats_block['cv_sample']:.6f}"
        )
    add("")
    for key, value in summary["correlations"].items():
        add(f"{key:44s} {value:+.6f}")
    add("")
    add("=" * 100)
    add("TASK 5 - vintage and null-field audit")
    add("=" * 100)
    for number in numbers:
        payload = payloads[number]
        layer = payload["thlb_layer"]
        published = payload["published"]
        add(
            f"TSA {number} {payload['name']}: vintage {published['vintage_year']} "
            f"({published['vintage_project']})"
        )
        add(
            f"    rows {layer['rows']:,} thlb_fact null {layer['thlb_fact_null_rows']:,} "
            f"({layer['thlb_fact_null_area_ha']:,.3f} ha)  "
            f"aflb_fact null {layer['aflb_fact_null_rows']:,} "
            f"({layer['aflb_fact_null_area_ha']:,.3f} ha)"
        )
        add(
            f"    layer sum thlb_area_ha {layer['thlb_area_ha_sum']:,.3f}  "
            f"aflb_ha {layer['aflb_ha_sum']:,.3f}  "
            f"polygon area {layer['polygon_area_ha_sum']:,.3f}"
        )
        add(
            f"    published THLB {published['thlb_ha']:,.3f} "
            f"({published['thlb_source']})"
        )
        add(
            f"    FAIB layer THLB {published['faib_layer_thlb_ha']:,.3f} "
            f"delta {published['faib_layer_thlb_ha'] - published['thlb_ha']:+,.3f}"
        )

    text = "\n".join(lines)
    (OUT_DIR / "report.txt").write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
