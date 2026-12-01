"""Combine the text estimate with table features in LightGBM, and score the models.

The five models: a median per charge, LightGBM on the table features, PhoBERT
alone (its estimates), and the hybrid without and with the province.
"""

import argparse
import json
from collections import Counter
from operator import itemgetter
from pathlib import Path

import numpy as np

from scripts.hybrid_cases import (
    FOLDS,
    case_key,
    file_sha256,
    fold_of,
    read_cases,
    split_cases,
)
from scripts.prepare_sentencing import read_jsonl, write_jsonl
from scripts.train_sentencing import (
    PREDICTION_FLOOR_MONTHS,
    VALIDATION_START,
    error_metrics,
    group_results,
    mae_differences,
    median_predictions,
    residual_rows,
)
from src.sentencing_checks import is_finite_number, label_status
from src.sentencing_features import FEATURE_NAMES, feature_vector


CATEGORY_NAMES = ("group", "offence", "article", "clause")
# The LightGBM models: whether each gets the text estimate and the province.
# "hybrid" is last: it is the main model, and residual rows report the last one.
TREE_MODELS = {
    "lightgbm": (False, False),
    "hybrid_province": (True, True),
    "hybrid": (True, False),
}
BASELINES = ("median", "lightgbm", "phobert")
# Fixed before any 2024 error was seen; only the number of trees is chosen.
PARAMETERS = {
    "objective": "regression_l1",
    "metric": "l1",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 20,
    "seed": 0,
    "deterministic": True,
    "force_col_wise": True,
    "num_threads": 4,
    "verbosity": -1,
}
MAX_TREES = 3000
PATIENCE_TREES = 100
ARTICLE_MINIMUM = 30
TEST_YEAR = "2025"
YEARS = ("2024", TEST_YEAR, "2026")


def feature_names(estimate: bool, province: bool) -> list[str]:
    names = [*CATEGORY_NAMES, *FEATURE_NAMES]
    if estimate:
        names.append("text_estimate")
    if province:
        names.append("province")
    return names


def _values(row) -> dict:
    number, _, clause = row.article.split(":")[-1].partition(".")
    return {
        "group": row.group,
        "offence": row.offense,
        "article": number,
        "clause": clause,
        "province": row.province,
    }


def categories_from(train) -> dict[str, dict[str, int]]:
    values = [_values(row) for row in train]
    return {
        name: {
            value: code
            for code, value in enumerate(sorted({item[name] for item in values}))
        }
        for name in (*CATEGORY_NAMES, "province")
    }


def build_matrix(rows, categories, estimates=None, province=False) -> np.ndarray:
    """One line per case, in the order of `feature_names`.

    Only what is known before trial is read. A value unseen in training is missing.
    """
    matrix = []
    for index, row in enumerate(rows):
        values = _values(row)

        def code(name):
            return categories[name].get(values[name], np.nan)

        line = [code(name) for name in CATEGORY_NAMES]
        line += feature_vector(row.text)
        if estimates is not None:
            line.append(estimates[index])
        if province:
            line.append(code("province"))
        matrix.append(line)
    return np.array(matrix, dtype=float)


def read_estimates(folders, train, validation, later, input_sha: str) -> dict:
    """The text estimate of every defendant, each from a model that never saw them."""
    jobs = [
        (
            Path(folder),
            json.loads((Path(folder) / "metrics.json").read_text(encoding="utf-8")),
        )
        for folder in folders
    ]
    if any(metrics["input_sha256"] != input_sha for _, metrics in jobs):
        raise ValueError("A job used a different input file")
    if len({(metrics["model"], metrics["revision"]) for _, metrics in jobs}) != 1:
        raise ValueError("The jobs used different pretrained models")
    mains = [metrics for _, metrics in jobs if metrics["stage"] == "main"]
    copies = [metrics for _, metrics in jobs if metrics["stage"] == "copy"]
    parts = sorted(metrics["fold"] for metrics in copies)
    if len(mains) != 1 or parts != list(range(FOLDS)):
        raise ValueError("Give one main job and one copy for each part")
    if any(metrics["epochs"] != mains[0]["selected_epoch"] for metrics in copies):
        raise ValueError("A copy did not train for the main model's number of passes")

    estimates = {}
    for folder, metrics in jobs:
        if metrics["stage"] == "main":
            rows = validation + later
        else:
            rows = [row for row in train if fold_of(row.doc_name) == metrics["fold"]]
        lines = list(read_jsonl(folder / "estimates.jsonl"))
        found = {
            (line["doc_name"], line["defendant_id"]): line["estimate"] for line in lines
        }
        if len(found) != len(lines) or found.keys() != {case_key(row) for row in rows}:
            raise ValueError(
                f"{folder.name}: expected one estimate for each of its "
                f"{len(rows)} defendants and no other"
            )
        if not all(is_finite_number(value) for value in found.values()):
            raise ValueError(f"{folder.name}: an estimate is not a number")
        estimates.update(found)
    return estimates


def fit_booster(names, train_x, train_y, validation_x, validation_y):
    """LightGBM with as many trees as give the lowest error on the validation cases."""
    import lightgbm

    categorical = [name for name in names if name in (*CATEGORY_NAMES, "province")]
    data = lightgbm.Dataset(
        train_x, train_y, feature_name=names, categorical_feature=categorical
    )
    return lightgbm.train(
        PARAMETERS,
        data,
        num_boost_round=MAX_TREES,
        valid_sets=[data.create_valid(validation_x, validation_y)],
        callbacks=[lightgbm.early_stopping(PATIENCE_TREES, verbose=False)],
    )


def explain(booster, names, vector) -> dict:
    """How much each feature moved one prediction (before the floor of 0 months)."""
    *contributions, base = booster.predict(vector[None], pred_contrib=True)[0]
    return {
        "base": float(base),
        "contributions": dict(zip(names, map(float, contributions), strict=True)),
    }


def _interval(differences, later, earlier):
    return differences[f"{later}_minus_{earlier}"]["ci95"]


def verdicts(differences: dict) -> dict:
    """The rules fixed before training: a win needs the whole 95% interval."""
    result = {}
    for name in BASELINES:
        interval = _interval(differences, "hybrid", name)
        result[f"hybrid_beats_{name}"] = interval is not None and interval[1] < 0
    interval = _interval(differences, "hybrid", "hybrid_province")
    result["province_helps"] = interval is not None and interval[0] > 0
    return result


def _report(residuals) -> dict:
    counts = Counter(row["article"] for row in residuals)
    frequent = [row for row in residuals if counts[row["article"]] >= ARTICLE_MINIMUM]
    return {
        "defendants": len(residuals),
        "metrics": error_metrics(residuals),
        "mae_differences": mae_differences(residuals),
        "by_group": group_results(residuals, itemgetter("group")),
        "by_article": group_results(frequent, itemgetter("article")),
    }


def _mean_contributions(booster, matrix, rows, names) -> dict:
    """The average size of each feature's contribution, overall and per group."""
    sizes = np.abs(booster.predict(matrix, pred_contrib=True)[:, :-1])
    groups = np.array([row.group for row in rows])
    chosen = {"all": np.full(len(rows), True)}
    chosen |= {group: groups == group for group in sorted(set(groups))}
    return {
        key: dict(zip(names, sizes[mask].mean(axis=0).tolist(), strict=True))
        for key, mask in chosen.items()
    }


def score(cases, train, validation, later, estimates, output_dir: Path) -> None:
    scored = validation + later
    actual = [row.months for row in train]
    validation_actual = [row.months for row in validation]
    categories = categories_from(train)

    def matrix(rows, with_estimate, with_province):
        values = [estimates[case_key(row)] for row in rows] if with_estimate else None
        return build_matrix(rows, categories, values, with_province)

    predictions = {
        "median": median_predictions(train, scored),
        "lightgbm": None,
        "phobert": np.array([estimates[case_key(row)] for row in scored]),
    }
    test_rows = [row for row in later if str(row.issued_date.year) == TEST_YEAR]
    boosters, contributions = {}, {}
    for name, options in TREE_MODELS.items():
        names = feature_names(*options)
        booster = fit_booster(
            names,
            matrix(train, *options),
            actual,
            matrix(validation, *options),
            validation_actual,
        )
        boosters[name] = booster
        predictions[name] = booster.predict(matrix(scored, *options))
        # Explained for the hybrids, on the test year.
        if options[0]:
            contributions[name] = _mean_contributions(
                booster, matrix(test_rows, *options), test_rows, names
            )
    predictions = {
        name: np.maximum(PREDICTION_FLOOR_MONTHS, values)
        for name, values in predictions.items()
    }

    residuals = residual_rows(scored, predictions)
    years = {
        year: [row for row in residuals if row["issued_date"][:4] == year]
        for year in YEARS
    }
    reports = {year: _report(rows) for year, rows in years.items() if rows}
    known = [row for row in years[TEST_YEAR] if row["province"] != "unknown"]

    output_dir.mkdir(parents=True, exist_ok=True)
    for name, booster in boosters.items():
        booster.save_model(
            str(output_dir / f"{name}.txt"), num_iteration=booster.best_iteration
        )
    features = {
        "categories": categories,
        "names": {name: feature_names(*TREE_MODELS[name]) for name in TREE_MODELS},
    }
    (output_dir / "features.json").write_text(
        json.dumps(features, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_jsonl(
        output_dir / "estimates.jsonl",
        (
            {"doc_name": doc, "defendant_id": defendant, "estimate": value}
            for (doc, defendant), value in estimates.items()
        ),
    )
    write_jsonl(output_dir / "predictions.jsonl", residuals)
    metrics = {
        "labels": label_status(row.reviewed for row in cases),
        "train_defendants": len(train),
        "removed_repeated_texts": sum(
            row.issued_date < VALIDATION_START for row in cases
        )
        - len(train),
        "trees": {name: booster.best_iteration for name, booster in boosters.items()},
        **reports,
        "known_province_2025": _report(known),
        "verdicts": verdicts(reports[TEST_YEAR]["mae_differences"]),
        "shap": contributions,
    }
    # Written last: its presence marks a finished run.
    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="The model file of the pipeline")
    parser.add_argument(
        "--estimates",
        required=True,
        nargs=FOLDS + 1,
        type=Path,
        help="The folders of the main job and the copies",
    )
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error(f"{args.output_dir} is not empty")
    try:
        cases = read_cases(args.input)
        train, validation, later = split_cases(cases)
        estimates = read_estimates(
            args.estimates, train, validation, later, file_sha256(args.input)
        )
        score(cases, train, validation, later, estimates, args.output_dir)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
