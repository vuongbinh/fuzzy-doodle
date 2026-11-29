"""Predict prison terms from extracted legal facts alone, as a point of comparison."""

import argparse
import json
from operator import itemgetter
from pathlib import Path

import numpy as np

from scripts.train_sentencing import (
    PREDICTION_FLOOR_MONTHS,
    TEST_START,
    VALIDATION_START,
    apply_medians,
    error_metrics,
    fit_medians,
    group_results,
    lightgbm_predictions,
    load_cases,
    residual_rows,
    selection_score,
    structured_features,
    temporal_split,
)
from src.sentencing_checks import label_status
from src.sentencing_features import extract_facts, feature_vector


MODEL_NAME = "facts_lightgbm"
_COVERAGE = {
    "weight": "drug_weight_count",
    "money": "money_count",
    "prior_conviction": "prior_conviction",
}


def fit_and_score(train, test) -> list[dict]:
    """Learn how far terms lie from their group median, using clause and facts."""
    medians, fallback = fit_medians(train)
    train_median = apply_medians(medians, fallback, train)
    test_median = apply_medians(medians, fallback, test)
    train_x, test_x, _ = structured_features(train, test)
    train_x, test_x = (
        np.hstack((columns, [feature_vector(row.text) for row in rows]))
        for columns, rows in ((train_x, train), (test_x, test))
    )
    labels = np.array([row.months for row in train]) - train_median
    difference = lightgbm_predictions(train_x, test_x, labels, floor=None)
    predicted = np.maximum(PREDICTION_FLOOR_MONTHS, test_median + difference)
    return residual_rows(test, {"median": test_median, MODEL_NAME: predicted})


def coverage(cases) -> dict:
    """For each offence, the share of cases where each kind of fact was found."""
    found = {}
    for row in cases:
        found.setdefault(row.offense, []).append(extract_facts(row.text))
    return {
        offense: {
            name: float(np.mean([facts[field] > 0 for facts in rows]))
            for name, field in _COVERAGE.items()
        }
        for offense, rows in sorted(found.items())
    }


def _summary(residuals) -> dict:
    return {
        "metrics": error_metrics(residuals),
        "by_offense": group_results(residuals, itemgetter("offense")),
    }


def _write_rows(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Curated defendant JSONL")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--score", type=Path, help="Also score this file's cases from the test period"
    )
    args = parser.parse_args(argv)
    if (args.output_dir / "metrics.json").exists():
        parser.error(f"{args.output_dir} already holds results")
    try:
        cases = load_cases(args.input)
        before, test = temporal_split(cases, TEST_START)
        earlier, validation = temporal_split(before, VALIDATION_START)
        other = []
        if args.score:
            other = [
                row for row in load_cases(args.score) if row.issued_date >= TEST_START
            ]
            if not other:
                raise ValueError(f"No cases from {TEST_START} in {args.score.name}")
    except (OSError, ValueError) as error:
        parser.error(str(error))

    validated = fit_and_score(earlier, validation)
    tested = fit_and_score(before, test)
    metrics = {
        "labels": label_status(row.reviewed for row in cases),
        "validation": {
            **_summary(validated),
            "selection_score": selection_score(validated, MODEL_NAME),
        },
        "test": _summary(tested),
        "coverage": coverage(cases),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_rows(args.output_dir / "residuals.jsonl", tested)
    if args.score:
        scored = fit_and_score(before, other)
        _write_rows(args.output_dir / "score-residuals.jsonl", scored)
    (args.output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
