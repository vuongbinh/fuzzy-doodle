"""Summarize held-out sentence prediction residuals by province."""

import argparse
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

from src.sentencing_checks import is_finite_number, is_text, label_status


def _required_text(row, field):
    value = row.get(field)
    if not is_text(value):
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _months(row, field):
    value = row.get(field)
    if not is_finite_number(value) or value < 0:
        raise ValueError(f"{field} must be a finite, nonnegative number")
    return value


def _predicted(row, model):
    """The reference prediction, or the named model's prediction."""
    if model is None:
        return _months(row, "predicted_months")
    predictions = row.get("predictions")
    if not isinstance(predictions, dict) or model not in predictions:
        raise ValueError(f"predictions has no model {model}")
    return _months(predictions, model)


def _issue_year(row):
    value = _required_text(row, "issued_date")
    try:
        return date.fromisoformat(value).year
    except ValueError as error:
        raise ValueError("issued_date must be an ISO date") from error


def _bootstrap(case_rows, draws, random):
    """Resample cases within a province, retaining every row from each draw."""
    if len(case_rows) < 2:
        return None, None

    case_totals = np.array(
        [
            (sum(residuals), sum(map(abs, residuals)), len(residuals))
            for residuals in case_rows.values()
        ]
    )
    estimates = np.empty((draws, 2))
    for draw in range(draws):
        indexes = random.integers(len(case_totals), size=len(case_totals))
        signed, absolute, count = case_totals[indexes].sum(axis=0)
        estimates[draw] = (signed / count, absolute / count)
    intervals = np.quantile(estimates, [0.025, 0.975], axis=0).T.tolist()
    return intervals[0], intervals[1]


def _peer_bootstrap(strata, eligible, provinces, draws, random):
    """Bootstrap each province once per draw, then reuse its totals as peer data."""
    estimates = defaultdict(list)
    if not eligible:
        return estimates

    stratum_index = {
        key: index for index, key in enumerate(sorted(set().union(*eligible.values())))
    }
    case_index = {
        province: {case: index for index, case in enumerate(cases)}
        for province, cases in sorted(provinces.items())
    }
    observations = defaultdict(list)
    for stratum, index in stratum_index.items():
        for province, values in strata[stratum].items():
            observations[province].extend(
                (case_index[province][case], index, residual)
                for case, residual in values
            )
    indexed = {
        province: (
            np.array([item[0] for item in values], dtype=np.intp),
            np.array([item[1] for item in values], dtype=np.intp),
            np.array([item[2] for item in values]),
        )
        for province, values in sorted(observations.items())
    }
    comparisons = {
        province: np.array([stratum_index[key] for key in sorted(keys)])
        for province, keys in eligible.items()
    }
    width = len(stratum_index)
    for _ in range(draws):
        local = {}
        for province, (case, group, residual) in indexed.items():
            n_cases = len(case_index[province])
            sampled = random.integers(n_cases, size=n_cases)
            weights = np.bincount(sampled, minlength=n_cases)[case]
            local[province] = (
                np.bincount(group, weights=weights, minlength=width),
                np.bincount(group, weights=weights * residual, minlength=width),
            )
        totals = np.sum(list(local.values()), axis=0)
        for province, groups in comparisons.items():
            count, signed = local[province]
            active = groups[count[groups] > 0]
            peer_count = totals[0, active] - count[active]
            if not active.size or np.any(peer_count == 0):
                continue
            peer_mean = (totals[1, active] - signed[active]) / peer_count
            gap = (signed[active] - count[active] * peer_mean).sum()
            estimates[province].append(gap / count[active].sum())
    return estimates


def build_report(
    rows, *, draws=20000, seed=42, min_cases=30, min_peer_cases=10, model=None
):
    """Compare residuals in matched offense, article and issue-year strata."""
    if min(draws, min_cases, min_peer_cases) < 1 or seed < 0:
        raise ValueError(
            "draws and support thresholds must be positive and seed nonnegative"
        )

    provinces = defaultdict(lambda: defaultdict(list))
    strata = defaultdict(dict)
    case_province = {}
    reviewed = []
    for number, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("expected a JSON object")
            case = _required_text(row, "doc_name")
            province = _required_text(row, "province")
            stratum = (
                _required_text(row, "offense"),
                _required_text(row, "article"),
                _issue_year(row),
            )
            residual = _months(row, "actual_months") - _predicted(row, model)
            if case_province.setdefault(case, province) != province:
                raise ValueError("case assigned to multiple provinces")
        except ValueError as error:
            raise ValueError(f"row {number}: {error}") from error
        reviewed.append(row.get("reviewed"))
        provinces[province][case].append(residual)
        strata[stratum].setdefault(province, []).append((case, residual))

    if not provinces:
        raise ValueError("no residual rows")

    comparable_rows = defaultdict(int)
    comparable_cases = defaultdict(set)
    gap_totals = defaultdict(float)
    eligible = defaultdict(set)
    for stratum, province_rows in strata.items():
        summaries = {
            province: (
                sum(value for _, value in values),
                len(values),
                {case for case, _ in values},
            )
            for province, values in province_rows.items()
        }
        total_signed = sum(item[0] for item in summaries.values())
        total_rows = sum(item[1] for item in summaries.values())
        total_cases = sum(len(item[2]) for item in summaries.values())
        for province, (signed, count, cases) in summaries.items():
            if total_cases - len(cases) < min_peer_cases:
                continue
            eligible[province].add(stratum)
            peer_mean = (total_signed - signed) / (total_rows - count)
            gap_totals[province] += signed - count * peer_mean
            comparable_rows[province] += count
            comparable_cases[province].update(cases)

    random = np.random.default_rng(seed)
    adjusted = _peer_bootstrap(strata, eligible, provinces, draws, random)
    min_usable_draws = max(2, math.ceil(0.8 * draws))
    results = []
    corrected = []
    for province, cases in sorted(provinces.items()):
        residuals = [value for values in cases.values() for value in values]
        signed_ci, absolute_ci = _bootstrap(cases, draws, random)
        count = len(residuals)
        n_comparable = comparable_rows[province]
        n_cases_comparable = len(comparable_cases[province])
        estimates = adjusted[province]
        adjusted_ci = None
        if n_cases_comparable >= 2 and len(estimates) >= min_usable_draws:
            adjusted_ci = np.quantile(estimates, [0.025, 0.975]).tolist()
            corrected.append((len(results), estimates))
        results.append(
            {
                "province": province,
                "rows": count,
                "cases": len(cases),
                "mean_residual_months": sum(residuals) / count,
                "mean_absolute_residual_months": sum(map(abs, residuals)) / count,
                "mean_residual_ci95": signed_ci,
                "mean_absolute_residual_ci95": absolute_ci,
                "low_support": len(cases) < min_cases,
                "comparable_rows": n_comparable,
                "comparable_cases": n_cases_comparable,
                "overlap_fraction": n_comparable / count,
                "peer_adjusted_gap_months": gap_totals[province] / n_comparable
                if n_comparable
                else None,
                "peer_adjusted_gap_ci95": adjusted_ci,
                "peer_adjusted_gap_ci95_bonferroni": None,
                "peer_adjusted_gap_usable_draws": len(estimates),
                "low_comparison_support": n_cases_comparable < min_cases,
            }
        )
    comparisons = len(corrected)
    for index, estimates in corrected:
        tail = 0.025 / comparisons
        # Fewer than ten draws beyond a bound would leave it mostly to chance.
        if len(estimates) * tail >= 10:
            results[index]["peer_adjusted_gap_ci95_bonferroni"] = np.quantile(
                estimates, [tail, 1 - tail]
            ).tolist()
    return {
        "labels": label_status(reviewed),
        "method": {
            "residual": "actual_months minus predicted_months",
            "model": model,
            "interval": "95% percentile bootstrap within province, resampling cases",
            "adjusted_interval": (
                "95% percentile bootstrap resampling cases separately within every province "
                "and recomputing peer means and local stratum weights. Eligibility is fixed "
                "from the observed data; draws with no local support or empty peer cells for "
                "a sampled local stratum are omitted. At least two local comparable cases "
                "and 80% usable draws (at least two draws) are required."
            ),
            "corrected_interval": (
                "Bonferroni correction of the adjusted interval: quantiles 0.025/m and "
                "1 - 0.025/m of the same draws, where m is the number of provinces with "
                "an adjusted interval. Omitted when fewer than 10 usable draws would lie "
                "beyond a bound."
            ),
            "corrected_comparisons": comparisons,
            "draws": draws,
            "seed": seed,
            "low_support_threshold_cases": min_cases,
            "minimum_peer_cases_per_stratum": min_peer_cases,
            "stratum_fields": ["offense", "article", "year"],
            "adjusted_gap": (
                "Mean difference from the residual in other provinces within each supported "
                "stratum, weighted by this province's comparable defendant rows"
            ),
        },
        "provinces": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "residuals", type=Path, help="Held-out defendant residuals in JSONL"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--model", help="Use this model's predictions instead of the reference model"
    )
    parser.add_argument("--draws", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-cases", type=int, default=30)
    parser.add_argument("--min-peer-cases", type=int, default=10)
    args = parser.parse_args()

    try:
        with args.residuals.open(encoding="utf-8-sig") as source:
            report = build_report(
                (json.loads(line) for line in source if line.strip()),
                draws=args.draws,
                seed=args.seed,
                min_cases=args.min_cases,
                min_peer_cases=args.min_peer_cases,
                model=args.model,
            )
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
