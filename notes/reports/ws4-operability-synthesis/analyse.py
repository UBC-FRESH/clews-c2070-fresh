"""TASKS 2-4 - distribution, population tests, regressions and drivers.

Reads the assembled units, writes results.json and prints a readable digest.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))

from sources import Unit, parse_all  # noqa: E402
from stats import (correlation, describe, describe_groups, kruskal_wallis,  # noqa: E402
                   mann_whitney, nested_f_test, ols, one_way_anova, welch_anova)

OUT = Path(__file__).parent
PROVINCES = ("ON", "QC", "MB", "BC")


def group_by(units: list[Unit], key) -> dict[str, list[Unit]]:
    groups: dict[str, list[Unit]] = {}
    for u in units:
        groups.setdefault(key(u), []).append(u)
    return dict(sorted(groups.items()))


def dump(name: str, value: object) -> None:
    print(f"\n### {name}\n{json.dumps(value, indent=2, default=str)}")


def pct_of_actual(predicted: float, actual: float) -> float | None:
    """Percentage error against an actual that is legitimately allowed to be zero."""
    if actual == 0.0:
        return None
    return (predicted - actual) / actual * 100


# --------------------------------------------------------------------------
# TASK 2
# --------------------------------------------------------------------------

def task2(units: list[Unit]) -> dict:
    out: dict = {}
    ratios = {p: [u.ratio for u in units if u.province == p] for p in PROVINCES}
    out["distribution_all_147"] = describe_groups(ratios)

    survived = [u for u in units if u.survived_envelope_check]
    out["distribution_survived_only"] = describe_groups(
        {p: [u.ratio for u in survived if u.province == p] for p in PROVINCES})

    out["anova_province"] = one_way_anova(ratios)
    out["welch_province"] = welch_anova(ratios)
    out["kruskal_province"] = kruskal_wallis(ratios)

    # The same tests on the 145 units whose figure survived the envelope check.
    survived_ratios = {p: [u.ratio for u in survived if u.province == p] for p in PROVINCES}
    out["anova_province_survived"] = one_way_anova(survived_ratios)
    out["kruskal_province_survived"] = kruskal_wallis(survived_ratios)

    # Definition rather than province.
    by_def = group_by(units, lambda u: u.definition_key)
    out["distribution_by_definition"] = {
        k: describe([u.ratio for u in v]) for k, v in by_def.items()}
    by_family = group_by(units, lambda u: u.definition_family)
    out["distribution_by_definition_family"] = {
        k: describe([u.ratio for u in v]) for k, v in by_family.items()}
    out["kruskal_definition_key"] = kruskal_wallis(
        {k: [u.ratio for u in v] for k, v in by_def.items()})
    out["kruskal_definition_family"] = kruskal_wallis(
        {k: [u.ratio for u in v] for k, v in by_family.items()})

    # Definition is nested inside province for ON, QC and BC.  The only place
    # definition varies within a province is Manitoba, so that is the only
    # unconfounded contrast available.
    mb = [u for u in units if u.province == "MB"]
    mb_def = group_by(mb, lambda u: u.definition_key)
    out["mb_distribution_by_definition"] = {
        k: describe([u.ratio for u in v]) for k, v in mb_def.items()}
    out["mb_kruskal_definition"] = kruskal_wallis(
        {k: [u.ratio for u in v] for k, v in mb_def.items()})
    netdown = [u.ratio for u in mb if u.definition_family == "wood supply netdown"]
    managed = [u.ratio for u in mb if u.definition_family == "plan table: managed area of the model"]
    out["mb_netdown_vs_managed"] = {
        "netdown_n": len(netdown), "managed_n": len(managed),
        "netdown_median": float(np.median(netdown)),
        "managed_median": float(np.median(managed)),
        **mann_whitney(netdown, managed),
    }

    # Variance in the ratio explained by province against variance explained by
    # definition.  Definition refines province, so the extra degrees of freedom
    # are exactly Manitoba's within-province definition contrasts.
    ratio = [u.ratio for u in units]
    prov_cols = {f"prov_{p}": [1.0 if u.province == p else 0.0 for u in units]
                 for p in PROVINCES[1:]}
    def_cols = {f"def_{k}": [1.0 if u.definition_key == k else 0.0 for u in units]
                for k in sorted(by_def)[1:]}
    fit_prov = ols(ratio, prov_cols)
    fit_def = ols(ratio, def_cols)
    out["ratio_variance_province_vs_definition"] = {
        "province_r_squared": fit_prov.r_squared,
        "province_adj_r_squared": fit_prov.adj_r_squared,
        "province_aic": fit_prov.aic,
        "definition_r_squared": fit_def.r_squared,
        "definition_adj_r_squared": fit_def.adj_r_squared,
        "definition_aic": fit_def.aic,
        "extra_df_from_definition": fit_def.n_params - fit_prov.n_params,
        "nested_f": nested_f_test(fit_prov, fit_def),
    }
    return out


# --------------------------------------------------------------------------
# TASK 3
# --------------------------------------------------------------------------

def task3(units: list[Unit]) -> dict:
    out: dict = {}
    y = [u.figure_ha for u in units]
    x = [u.envelope_ha for u in units]

    linear = ols(y, {"envelope": x})
    out["linear"] = {
        "a_intercept_ha": linear.coef_of("const"),
        "a_se": linear.se[0], "a_p": linear.p[0],
        "b_slope": linear.coef_of("envelope"),
        "b_se": linear.se[1], "b_p": linear.p[1],
        "r_squared": linear.r_squared, "adj_r_squared": linear.adj_r_squared,
        "rse_ha": linear.rse, "n": linear.n,
    }

    origin = ols(y, {"envelope": x}, through_origin=True)
    k_ols = origin.coef_of("envelope")
    k_sums = float(sum(y) / sum(x))
    resid_ols = np.array([yi - k_ols * xi for yi, xi in zip(y, x)])
    resid_sums = np.array([yi - k_sums * xi for yi, xi in zip(y, x)])
    out["through_origin"] = {
        "k_ols": k_ols, "k_ols_se": origin.se[0],
        "k_ratio_of_sums": k_sums,
        "k_mean_of_ratios": float(np.mean([u.ratio for u in units])),
        "rmse_ha_k_ols": float(np.sqrt((resid_ols ** 2).mean())),
        "rmse_ha_k_sums": float(np.sqrt((resid_sums ** 2).mean())),
        "ratio_error_around_k_ols": describe([u.ratio - k_ols for u in units]),
        "ratio_error_around_k_sums": describe([u.ratio - k_sums for u in units]),
        "n": origin.n,
    }

    # Log-log: MB-60 publishes a managed area of exactly zero, so log(0) is
    # undefined and that unit cannot enter a log-log fit.
    loggable = [u for u in units if u.figure_ha > 0 and u.envelope_ha > 0]
    dropped = [u.key for u in units if u not in loggable]
    logx = [np.log(u.envelope_ha) for u in loggable]
    logy = [np.log(u.figure_ha) for u in loggable]
    loglog = ols(logy, {"log_envelope": logx})
    b = loglog.coef_of("log_envelope")
    b_se = loglog.se[1]
    dof = loglog.n - loglog.n_params
    tcrit = float(stats.t.ppf(0.975, dof))
    out["log_log"] = {
        "n": loglog.n, "dropped_units": dropped,
        "a": loglog.coef_of("const"), "b": b, "b_se": b_se,
        "b_ci95": [b - tcrit * b_se, b + tcrit * b_se],
        "t_stat_b_equals_1": float((b - 1.0) / b_se),
        "p_b_equals_1": float(2 * stats.t.sf(abs((b - 1.0) / b_se), dof)),
        "r_squared": loglog.r_squared, "adj_r_squared": loglog.adj_r_squared,
        "rse_log": loglog.rse,
        "implied_multiplier_at_1M_ha": float(np.exp(loglog.coef_of("const") + b * np.log(1e6))),
    }

    # Province fixed effect on the level model, and province-wise slopes.
    dummies = {f"prov_{p}": [1.0 if u.province == p else 0.0 for u in units]
               for p in PROVINCES[1:]}
    fe = ols(y, {"envelope": x, **dummies})
    out["province_fixed_effect"] = {
        "fit": {n: c for n, c in zip(fe.names, fe.coef)},
        "p": {n: p for n, p in zip(fe.names, fe.p)},
        "r_squared": fe.r_squared, "adj_r_squared": fe.adj_r_squared,
        "rse_ha": fe.rse, "aic": fe.aic, "n": fe.n,
        "f_vs_pooled": nested_f_test(linear, fe),
    }
    interactions = {f"env_x_{p}": [u.envelope_ha if u.province == p else 0.0
                                   for u in units] for p in PROVINCES[1:]}
    slopes = ols(y, {"envelope": x, **dummies, **interactions})
    out["province_wise_slopes"] = {
        "fit": {n: c for n, c in zip(slopes.names, slopes.coef)},
        "p": {n: p for n, p in zip(slopes.names, slopes.p)},
        "r_squared": slopes.r_squared, "adj_r_squared": slopes.adj_r_squared,
        "rse_ha": slopes.rse, "aic": slopes.aic,
        "f_vs_pooled": nested_f_test(linear, slopes),
        "f_vs_fixed_effect": nested_f_test(fe, slopes),
    }

    # The three candidate national factors are not the same number, and the
    # difference is entirely a weighting choice.  Through the origin, weighting
    # by 1/envelope is algebraically the ratio of sums, and weighting by
    # 1/envelope^2 is algebraically the mean of the unit ratios.
    w1 = np.array([1.0 / u.envelope_ha for u in units])
    w2 = np.array([1.0 / u.envelope_ha ** 2 for u in units])
    xv, yv = np.array(x), np.array(y)
    out["national_factor_weighting"] = {
        "k_unweighted_ols": float((xv * yv).sum() / (xv * xv).sum()),
        "k_wls_weight_1_over_envelope": float((w1 * xv * yv).sum() / (w1 * xv * xv).sum()),
        "k_wls_weight_1_over_envelope_squared": float((w2 * xv * yv).sum() / (w2 * xv * xv).sum()),
        "k_ratio_of_sums": k_sums,
        "k_mean_of_ratios": float(np.mean([u.ratio for u in units])),
        "note": "weights 1/envelope reproduce the ratio of sums exactly; weights "
                "1/envelope^2 reproduce the mean of the unit ratios exactly",
    }

    # Is the log-log slope 1 inside each province as well as pooled?
    out["log_log_by_province"] = {}
    for p in PROVINCES:
        members = [u for u in loggable if u.province == p]
        fit = ols([np.log(u.figure_ha) for u in members],
                  {"log_envelope": [np.log(u.envelope_ha) for u in members]})
        b_p, se_p = fit.coef_of("log_envelope"), fit.se[1]
        dof_p = fit.n - fit.n_params
        out["log_log_by_province"][p] = {
            "n": fit.n, "b": b_p, "b_se": se_p,
            "p_b_equals_1": float(2 * stats.t.sf(abs((b_p - 1.0) / se_p), dof_p)),
            "r_squared": fit.r_squared,
        }

    # Residual distribution of the pooled linear model, and the worst units.
    order = np.argsort(np.abs(np.array(linear.residuals)))[::-1]
    out["linear_residuals"] = {
        "distribution_ha": describe(linear.residuals),
        "largest_absolute": [
            {"unit": units[i].key, "name": units[i].unit_name,
             "figure_ha": units[i].figure_ha, "envelope_ha": units[i].envelope_ha,
             "ratio": units[i].ratio, "residual_ha": linear.residuals[i],
             "residual_pct_of_figure": pct_of_actual(
                 linear.residuals[i] + units[i].figure_ha, units[i].figure_ha)}
            for i in order[:10]
        ],
    }

    # Per-province factor and the residual spread around it.
    out["per_province_factor"] = {}
    for p in PROVINCES:
        members = [u for u in units if u.province == p]
        kp = sum(u.figure_ha for u in members) / sum(u.envelope_ha for u in members)
        spread = describe([u.ratio - kp for u in members])
        out["per_province_factor"][p] = {
            "n": len(members),
            "k_ratio_of_sums": kp,
            "k_mean_of_ratios": float(np.mean([u.ratio for u in members])),
            "k_median_of_ratios": float(np.median([u.ratio for u in members])),
            "sum_figure_ha": sum(u.figure_ha for u in members),
            "sum_envelope_ha": sum(u.envelope_ha for u in members),
            "ratio_error_sd": spread["sd"],
            "ratio_error_p10": spread["p10"],
            "ratio_error_p90": spread["p90"],
            "ratio_error_min": spread["min"],
            "ratio_error_max": spread["max"],
            "ratio_over_k_p10": float(np.quantile(
                [u.ratio / kp for u in members], 0.10)),
            "ratio_over_k_p90": float(np.quantile(
                [u.ratio / kp for u in members], 0.90)),
        }

    # The units a single national factor gets most wrong, in ratio terms.
    worst = sorted(units, key=lambda u: abs(u.ratio - k_sums), reverse=True)
    out["national_factor_worst_units"] = [
        {"unit": u.key, "name": u.unit_name, "province": u.province,
         "ratio": u.ratio, "k": k_sums,
         "predicted_ha": k_sums * u.envelope_ha, "actual_ha": u.figure_ha,
         "error_ha": k_sums * u.envelope_ha - u.figure_ha,
         "error_pct_of_actual": pct_of_actual(k_sums * u.envelope_ha, u.figure_ha)}
        for u in worst[:12]
    ]

    # What a single national factor costs, per province, in hectares and percent.
    out["national_factor_error_by_province"] = {}
    for label, k in (("k_ratio_of_sums", k_sums), ("k_ols", k_ols)):
        rows = {}
        for p in PROVINCES:
            members = [u for u in units if u.province == p]
            actual = sum(u.figure_ha for u in members)
            predicted = k * sum(u.envelope_ha for u in members)
            rows[p] = {
                "actual_ha": actual, "predicted_ha": predicted,
                "error_ha": predicted - actual,
                "error_pct_of_actual": (predicted - actual) / actual * 100,
            }
        actual_all = sum(u.figure_ha for u in units)
        predicted_all = k * sum(u.envelope_ha for u in units)
        rows["CANADA_4_PROVINCES"] = {
            "actual_ha": actual_all, "predicted_ha": predicted_all,
            "error_ha": predicted_all - actual_all,
            "error_pct_of_actual": (predicted_all - actual_all) / actual_all * 100,
        }
        out["national_factor_error_by_province"][label] = rows
    return out


# --------------------------------------------------------------------------
# TASK 4
# --------------------------------------------------------------------------

def task4(units: list[Unit]) -> dict:
    out: dict = {}

    # Envelope as a share of gross area - is the ratio just "how forested is it"?
    out["ratio_vs_envelope_share_of_gross"] = {
        "pooled": correlation([u.ratio for u in units],
                              [u.envelope_share_of_gross for u in units]),
    }
    for p in PROVINCES:
        members = [u for u in units if u.province == p]
        out["ratio_vs_envelope_share_of_gross"][p] = correlation(
            [u.ratio for u in members], [u.envelope_share_of_gross for u in members])
    # The pooled correlation mixes the between-province difference with the
    # within-province one.  Demeaning each province isolates the within part.
    out["ratio_vs_envelope_share_of_gross"]["pooled_within_province"] = correlation(
        [u.ratio - np.mean([v.ratio for v in units if v.province == u.province])
         for u in units],
        [u.envelope_share_of_gross
         - np.mean([v.envelope_share_of_gross for v in units if v.province == u.province])
         for u in units])

    # Unit size.
    out["ratio_vs_log_gross_area"] = {
        "pooled": correlation([u.ratio for u in units],
                              [np.log(u.gross_area_ha) for u in units]),
    }
    for p in PROVINCES:
        members = [u for u in units if u.province == p]
        out["ratio_vs_log_gross_area"][p] = correlation(
            [u.ratio for u in members], [np.log(u.gross_area_ha) for u in members])
    out["ratio_vs_log_gross_area"]["pooled_within_province"] = correlation(
        [u.ratio - np.mean([v.ratio for v in units if v.province == u.province])
         for u in units],
        [np.log(u.gross_area_ha)
         - np.mean([np.log(v.gross_area_ha) for v in units if v.province == u.province])
         for u in units])

    # Map of Forest Management class composition, where it exists per unit.
    with_mf = [u for u in units if u.mf_class_ha]
    out["mf_class_coverage"] = {
        "units_with_per_unit_mf_class": len(with_mf),
        "provinces": sorted({u.province for u in with_mf}),
        "provinces_without": sorted(set(PROVINCES) - {u.province for u in with_mf}),
    }

    def class_share(u: Unit, cls: str) -> float:
        total = sum(u.mf_class_ha.values())
        return u.mf_class_ha.get(cls, 0.0) / total if total > 0 else 0.0

    out["ratio_vs_mf_class_share"] = {}
    for cls in ("11", "12", "13"):
        entry = {"pooled_ON_MB": correlation([u.ratio for u in with_mf],
                                             [class_share(u, cls) for u in with_mf])}
        for p in sorted({u.province for u in with_mf}):
            members = [u for u in with_mf if u.province == p]
            entry[p] = correlation([u.ratio for u in members],
                                   [class_share(u, cls) for u in members])
        entry["class_share_distribution"] = describe([class_share(u, cls) for u in with_mf])
        entry["units_with_any_class"] = sum(1 for u in with_mf if class_share(u, cls) > 0)
        entry["largest_class_share_unit"] = max(
            with_mf, key=lambda u: class_share(u, cls)).key
        out["ratio_vs_mf_class_share"][f"class_{cls}"] = entry

    # Quebec: does the ratio predict harvest intensity better than the envelope?
    qc = [u for u in units if u.province == "QC"]
    aac = [u for u in qc if u.extra["aac_per_inclus_ha_m3"] is not None]
    intensity = [u.extra["aac_per_inclus_ha_m3"] for u in aac]
    envelope = [u.envelope_ha for u in aac]
    ratio = [u.ratio for u in aac]
    figure = [u.figure_ha for u in aac]
    m_env = ols(intensity, {"envelope": envelope})
    m_ratio = ols(intensity, {"ratio": ratio})
    m_both = ols(intensity, {"envelope": envelope, "ratio": ratio})
    m_fig = ols(intensity, {"figure": figure})
    out["qc_harvest_intensity"] = {
        "definition": "AAC m3/yr divided by theme-8 INC ha (gross INC, _LOCK rows included)",
        "n": len(aac),
        "distribution": describe(intensity),
        "intensity_on_envelope": {
            "r_squared": m_env.r_squared, "adj_r_squared": m_env.adj_r_squared,
            "slope": m_env.coef_of("envelope"), "slope_p": m_env.p[1],
            "rse": m_env.rse, "aic": m_env.aic},
        "intensity_on_ratio": {
            "r_squared": m_ratio.r_squared, "adj_r_squared": m_ratio.adj_r_squared,
            "slope": m_ratio.coef_of("ratio"), "slope_p": m_ratio.p[1],
            "rse": m_ratio.rse, "aic": m_ratio.aic},
        "intensity_on_envelope_and_ratio": {
            "r_squared": m_both.r_squared, "adj_r_squared": m_both.adj_r_squared,
            "rse": m_both.rse, "aic": m_both.aic,
            "f_ratio_adds_to_envelope": nested_f_test(m_env, m_both),
            "f_envelope_adds_to_ratio": nested_f_test(m_ratio, m_both)},
        "intensity_on_operable_figure": {
            "r_squared": m_fig.r_squared, "adj_r_squared": m_fig.adj_r_squared,
            "slope": m_fig.coef_of("figure"), "slope_p": m_fig.p[1],
            "rse": m_fig.rse, "aic": m_fig.aic},
        "correlation_ratio_vs_intensity": correlation(ratio, intensity),
        "correlation_envelope_vs_intensity": correlation(envelope, intensity),
    }

    # The solved schedule, where it carries a non-zero harvest.
    sched = [u for u in qc if u.extra["scheduled_harvest_area_ha_per_year"]]
    sched = [u for u in sched if u.extra["scheduled_harvest_area_ha_per_year"] > 0]
    s_area = [u.extra["scheduled_harvest_area_ha_per_year"] for u in sched]
    s_frac = [u.extra["scheduled_harvest_fraction_per_year"] for u in sched]
    out["qc_solved_schedule"] = {
        "n_units_with_nonzero_solved_harvest": len(sched),
        "units_without_a_usable_schedule": sorted(
            u.unit_code for u in qc
            if not u.extra["scheduled_harvest_area_ha_per_year"]),
        "scheduled_area_on_envelope": {
            "r_squared": ols(s_area, {"envelope": [u.envelope_ha for u in sched]}).r_squared,
            "adj_r_squared": ols(s_area, {"envelope": [u.envelope_ha for u in sched]}).adj_r_squared,
        },
        "scheduled_area_on_operable_figure": {
            "r_squared": ols(s_area, {"figure": [u.figure_ha for u in sched]}).r_squared,
            "adj_r_squared": ols(s_area, {"figure": [u.figure_ha for u in sched]}).adj_r_squared,
        },
        "harvest_fraction_of_INC_on_ratio": {
            "r_squared": ols(s_frac, {"ratio": [u.ratio for u in sched]}).r_squared,
            "adj_r_squared": ols(s_frac, {"ratio": [u.ratio for u in sched]}).adj_r_squared,
            "slope_p": ols(s_frac, {"ratio": [u.ratio for u in sched]}).p[1],
        },
        "harvest_fraction_of_INC_on_envelope": {
            "r_squared": ols(s_frac, {"envelope": [u.envelope_ha for u in sched]}).r_squared,
            "adj_r_squared": ols(s_frac, {"envelope": [u.envelope_ha for u in sched]}).adj_r_squared,
            "slope_p": ols(s_frac, {"envelope": [u.envelope_ha for u in sched]}).p[1],
        },
    }
    return out


def sample_coverage(units: list[Unit]) -> dict:
    """How much of the national envelope the four measured provinces cover."""
    national = json.loads(Path("/tmp/opencode/national_envelope/report.json").read_text())
    nat_env = float(national["national"]["envelope_ha"])
    by_prov = {p: float(v["envelope_ha"]) for p, v in national["by_province"].items()}

    measured_env = sum(u.envelope_ha for u in units)
    four_prov_env = sum(by_prov[p] for p in PROVINCES)
    return {
        "national_envelope_ha": nat_env,
        "envelope_of_the_four_provinces_ha": four_prov_env,
        "envelope_inside_the_measured_units_ha": measured_env,
        "share_of_national_covered_by_units": measured_env / nat_env,
        "share_of_national_in_the_four_provinces": four_prov_env / nat_env,
        "envelope_of_provinces_with_no_measurement_ha": nat_env - four_prov_env,
        "share_of_national_with_no_measurement": (nat_env - four_prov_env) / nat_env,
        "per_province_envelope_ha": by_prov,
        "per_province_unit_coverage": {
            p: sum(u.envelope_ha for u in units if u.province == p) / by_prov[p]
            for p in PROVINCES},
    }


def main() -> None:
    units = parse_all()
    results = {"task2": task2(units), "task3": task3(units), "task4": task4(units),
               "sample_coverage": sample_coverage(units)}
    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=str))
    for name, section in results.items():
        dump(name, section)
    print(f"\nwrote {OUT/'results.json'}")


if __name__ == "__main__":
    main()
