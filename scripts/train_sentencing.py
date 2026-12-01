"""Compare prison-term regressors on held-out periods of defendant records."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations
import json
from operator import itemgetter
import os
import re
from pathlib import Path
from statistics import median

import numpy as np

from src.sentencing_checks import (
    is_count,
    is_finite_number,
    is_text,
    label_status,
)


DEFAULT_PHOBERT = "vinai/phobert-base-v2"
DEFAULT_PHOBERT_REVISION = "86cd7fd4c148980922ac11a2cf5e257f2ba639e1"
PREDICTION_FLOOR_MONTHS = 0
CHUNK_TOKENS = 256
# Settings are chosen on the validation year; later cases only test.
VALIDATION_START = date(2024, 1, 1)
TEST_START = date(2025, 1, 1)


@dataclass(frozen=True)
class Case:
    doc_name: str
    issued_date: date
    province: str
    offense: str
    article: str
    months: float
    text: str
    aggravating_count: int | None = None
    mitigating_count: int | None = None
    defendant_id: str | None = None
    reviewed: bool = False
    group: str | None = None


def load_cases(path: Path) -> list[Case]:
    cases = []
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                fields = ("doc_name", "province", "offense", "article", "text")
                if not all(is_text(row[key]) for key in fields):
                    raise ValueError("expected nonempty text fields")
                months = row["months"]
                if not is_finite_number(months) or months <= 0:
                    raise ValueError("months must be finite and positive")
                counts = [
                    row.get(key) for key in ("aggravating_count", "mitigating_count")
                ]
                if not all(value is None or is_count(value) for value in counts):
                    raise ValueError("expected nonnegative integer factor counts")
                defendant_id = row.get("defendant_id")
                if defendant_id is not None and not is_text(defendant_id):
                    raise ValueError("expected a nonempty defendant ID")
                reviewed = row.get("reviewed", False)
                if type(reviewed) is not bool:
                    raise ValueError("expected a boolean reviewed flag")
                group = row.get("group")
                if group is not None and not is_text(group):
                    raise ValueError("expected a nonempty offence group")
                cases.append(
                    Case(
                        row["doc_name"],
                        date.fromisoformat(row["issued_date"]),
                        row["province"],
                        row["offense"],
                        # The same clause is sometimes written 173.01.
                        re.sub(r"(?<=\.)0+(?=\d)", "", row["article"]),
                        float(months),
                        row["text"],
                        *counts,
                        defendant_id,
                        reviewed,
                        group,
                    )
                )
            except (KeyError, OverflowError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"{path.name}:{number}: invalid defendant record"
                ) from exc
    return cases


def temporal_split(
    cases: list[Case], test_start: date
) -> tuple[list[Case], list[Case]]:
    dates = {}
    train, test = [], []
    for case in cases:
        if dates.setdefault(case.doc_name, case.issued_date) != case.issued_date:
            raise ValueError(
                f"inconsistent decision dates for judgment {case.doc_name}"
            )
        (train if case.issued_date < test_start else test).append(case)
    if not train or not test:
        raise ValueError("test cutoff must leave at least one judgment in each split")
    return train, test


def yearly_folds(
    cases: list[Case], first_year: int
) -> list[tuple[list[Case], list[Case]]]:
    """Pair each tested year with all earlier cases. `cases` must be date ordered."""
    years = sorted(
        {row.issued_date.year for row in cases if row.issued_date.year >= first_year}
    )
    if not years:
        raise ValueError(f"No judgments from {first_year} onward")
    if cases[0].issued_date.year >= years[0]:
        raise ValueError(f"No judgments before {years[0]} to train on")
    return [
        temporal_split(
            [row for row in cases if row.issued_date.year <= year], date(year, 1, 1)
        )
        for year in years
    ]


def fit_medians(train: list[Case]) -> tuple[dict[tuple[str, str], float], float]:
    """Median term of each (offense, article), and of all cases."""
    grouped = defaultdict(list)
    for row in train:
        grouped[row.offense, row.article].append(row.months)
    medians = {key: median(values) for key, values in grouped.items()}
    return medians, median(row.months for row in train)


def apply_medians(medians, fallback, rows: list[Case]) -> np.ndarray:
    return np.array([medians.get((row.offense, row.article), fallback) for row in rows])


def median_predictions(train: list[Case], test: list[Case]) -> np.ndarray:
    return apply_medians(*fit_medians(train), test)


def structured_features(
    train: list[Case],
    test: list[Case],
) -> tuple[np.ndarray, np.ndarray, dict[str, dict[str, int]]]:
    offense_ids = {
        value: i for i, value in enumerate(sorted({row.offense for row in train}))
    }
    article_ids = {
        value: i for i, value in enumerate(sorted({row.article for row in train}))
    }

    def transform(rows):
        return np.array(
            [
                [
                    offense_ids.get(row.offense, np.nan),
                    article_ids.get(row.article, np.nan),
                    row.aggravating_count,
                    row.mitigating_count,
                ]
                for row in rows
            ],
            dtype=float,
        )

    return (
        transform(train),
        transform(test),
        {"offense": offense_ids, "article": article_ids},
    )


def lightgbm_predictions(
    train_x, test_x, labels, model_path=None, floor=PREDICTION_FLOOR_MONTHS
) -> np.ndarray:
    from lightgbm import LGBMRegressor

    # Small pilot datasets need smaller leaves so the same CLI can exercise model fitting.
    model = LGBMRegressor(
        objective="regression_l1",
        n_estimators=200,
        learning_rate=0.05,
        min_child_samples=max(2, min(20, len(labels) // 10)),
        random_state=0,
        deterministic=True,
        force_col_wise=True,
        verbosity=-1,
        n_jobs=4,
    )
    # Use the underlying Booster to avoid mixing sklearn-generated names with array features.
    model.fit(train_x, labels, categorical_feature=[0, 1])
    if model_path is not None:
        model.booster_.save_model(str(model_path))
    predicted = model.booster_.predict(test_x)
    return predicted if floor is None else np.maximum(floor, predicted)


def word_segmenter(vncorenlp_dir: Path | None):
    """Join words with VnCoreNLP, or keep text that is already segmented."""
    if vncorenlp_dir is None:
        return lambda text: text

    import py_vncorenlp

    cwd = Path.cwd()
    try:
        segmenter = py_vncorenlp.VnCoreNLP(
            annotators=["wseg"], save_dir=str(vncorenlp_dir.resolve())
        )
    finally:
        os.chdir(cwd)
    return lambda text: " ".join(segmenter.word_segment(text))


def chunk_ids(tokenizer, text: str, max_chunks: int) -> list[list[int]]:
    """Token ids of evenly spaced chunks of one segmented text."""
    max_tokens = CHUNK_TOKENS - tokenizer.num_special_tokens_to_add(pair=False)
    token_ids = tokenizer.encode(text, add_special_tokens=False, verbose=False)
    if not token_ids:
        raise ValueError("word segmentation produced an empty model input")
    starts = range(0, len(token_ids), max_tokens)
    selected = np.linspace(0, len(starts) - 1, min(len(starts), max_chunks), dtype=int)
    return [
        tokenizer.build_inputs_with_special_tokens(
            token_ids[starts[index] : starts[index] + max_tokens]
        )
        for index in selected
    ]


def phobert_embeddings(
    texts: list[str],
    segment,
    model_id: str,
    revision: str | None,
    batch_size: int,
    max_chunks: int,
    device: str | None,
) -> np.ndarray:
    import torch
    from transformers import AutoModel, AutoTokenizer

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer = AutoTokenizer.from_pretrained(
        model_id, use_fast=False, revision=revision
    )
    model = AutoModel.from_pretrained(model_id, revision=revision).to(device).eval()
    vectors = np.zeros((len(texts), model.config.hidden_size), dtype=np.float32)
    counts = np.zeros(len(texts), dtype=np.int32)
    pending = []
    owners = []

    def flush():
        batch = tokenizer.pad({"input_ids": pending}, padding=True, return_tensors="pt")
        batch = {key: value.to(device) for key, value in batch.items()}
        mask = batch["attention_mask"].unsqueeze(-1)
        with torch.inference_mode():
            encoded = model(**batch).last_hidden_state
            pooled = (
                ((encoded * mask).sum(dim=1) / mask.sum(dim=1)).float().cpu().numpy()
            )
        np.add.at(vectors, owners, pooled)
        np.add.at(counts, owners, 1)
        pending.clear()
        owners.clear()

    for owner, text in enumerate(texts):
        for chunk in chunk_ids(tokenizer, segment(text), max_chunks):
            pending.append(chunk)
            owners.append(owner)
            if len(pending) == batch_size:
                flush()
    if pending:
        flush()
    return vectors / counts[:, None]


def evaluate(train, test, *, median_only=False, output_dir=None, embeddings=None):
    labels = np.array([row.months for row in train])
    predictions = {"median": median_predictions(train, test)}
    if not median_only:
        train_x, test_x, vocab = structured_features(train, test)
        if output_dir is not None:
            metadata = {
                "columns": [
                    "offense",
                    "article",
                    "aggravating_count",
                    "mitigating_count",
                ],
                "categories": vocab,
            }
            (output_dir / "structured_features.json").write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        structured_path = output_dir / "structured_lightgbm.txt" if output_dir else None
        predictions["structured_lightgbm"] = lightgbm_predictions(
            train_x, test_x, labels, structured_path
        )
        if embeddings is not None:
            predictions["phobert_lightgbm"] = lightgbm_predictions(
                np.hstack((train_x, embeddings[: len(train)])),
                np.hstack((test_x, embeddings[len(train) :])),
                labels,
                output_dir / "phobert_lightgbm.txt" if output_dir else None,
            )

    residuals = residual_rows(test, predictions)
    return error_metrics(residuals), residuals


def residual_rows(rows: list[Case], predictions: dict) -> list[dict]:
    """One output row per case; the last model's prediction is the reference."""
    reference = next(reversed(predictions))
    return [
        {
            "doc_name": row.doc_name,
            "defendant_id": row.defendant_id,
            "issued_date": row.issued_date.isoformat(),
            "province": row.province,
            "offense": row.offense,
            "article": row.article,
            "group": row.group,
            "actual_months": row.months,
            "predicted_months": float(predictions[reference][index]),
            "residual_months": float(row.months - predictions[reference][index]),
            "model": reference,
            "predictions": {
                name: float(values[index]) for name, values in predictions.items()
            },
            "reviewed": row.reviewed,
        }
        for index, row in enumerate(rows)
    ]


def _absolute_errors(residuals, model) -> np.ndarray:
    return np.array(
        [abs(row["actual_months"] - row["predictions"][model]) for row in residuals]
    )


def error_metrics(residuals) -> dict:
    actual = np.array([row["actual_months"] for row in residuals])
    variation = np.square(actual - actual.mean()).sum()
    metrics = {}
    for name in residuals[0]["predictions"]:
        errors = _absolute_errors(residuals, name)
        squared = np.square(errors)
        metrics[name] = {
            "mae_months": float(errors.mean()),
            "rmse_months": float(np.sqrt(squared.mean())),
            "r2": float(1 - squared.sum() / variation) if variation else None,
            "within_3_months": float(np.mean(errors <= 3)),
            "within_12_months": float(np.mean(errors <= 12)),
        }
    return metrics


def selection_score(residuals, model: str) -> float:
    """Mean over offences of one model's error, so each offence weighs the same."""
    offenses = defaultdict(list)
    for row in residuals:
        offenses[row["offense"]].append(row)
    return float(
        np.mean([_absolute_errors(rows, model).mean() for rows in offenses.values()])
    )


def judgment_interval(
    doc_names, values: np.ndarray, *, draws: int = 1000, seed: int = 42
) -> tuple[float, list[float] | None]:
    """Mean of `values` with a 95% interval from resampling whole judgments."""
    _, judgment = np.unique(np.asarray(doc_names), return_inverse=True)
    sums = np.bincount(judgment, weights=values)
    counts = np.bincount(judgment)
    mean = float(np.mean(values))
    if len(counts) < 2:
        return mean, None
    random = np.random.default_rng(seed)
    estimates = np.empty(draws)
    for draw in range(draws):
        chosen = random.integers(len(counts), size=len(counts))
        estimates[draw] = sums[chosen].sum() / counts[chosen].sum()
    return mean, np.quantile(estimates, [0.025, 0.975]).tolist()


def mae_differences(residuals) -> dict:
    """Compare each later model's absolute errors with each earlier model's."""
    doc_names = [row["doc_name"] for row in residuals]
    differences = {}
    for earlier, later in combinations(residuals[0]["predictions"], 2):
        mean, interval = judgment_interval(
            doc_names,
            _absolute_errors(residuals, later) - _absolute_errors(residuals, earlier),
        )
        differences[f"{later}_minus_{earlier}"] = {
            "mae_difference_months": mean,
            "ci95": interval,
        }
    return differences


def group_results(residuals, key) -> dict:
    """Errors and observed terms for each group `key` assigns residual rows to."""
    groups = defaultdict(list)
    for row in residuals:
        groups[key(row)].append(row)
    results = {}
    for value, rows in sorted(groups.items()):
        months = defaultdict(list)
        for row in rows:
            months[row["issued_date"][:4]].append(row["actual_months"])
        results[value] = {
            "test_defendants": len(rows),
            "metrics": error_metrics(rows),
            "mae_differences": mae_differences(rows),
            "median_actual_months_by_year": {
                year: median(values) for year, values in sorted(months.items())
            },
        }
    return results


def _split_counts(train, held_out, name="test") -> dict:
    return {
        "train_defendants": len(train),
        f"{name}_defendants": len(held_out),
        "train_judgments": len({row.doc_name for row in train}),
        f"{name}_judgments": len({row.doc_name for row in held_out}),
    }


def evaluate_cutoff(train, test, test_start, validation_split, options):
    """Test one later period, first scoring a validation period when one was split."""
    summary = {"test_start": test_start.isoformat(), **_split_counts(train, test)}
    if validation_split is not None:
        start, earlier, validation = validation_split
        embeddings = options["embeddings"]
        metrics, _ = evaluate(
            earlier,
            validation,
            median_only=options["median_only"],
            embeddings=None if embeddings is None else embeddings[: len(train)],
        )
        summary["validation"] = {
            "start": start.isoformat(),
            **_split_counts(earlier, validation, "validation"),
            "metrics": metrics,
        }
    summary["metrics"], residuals = evaluate(train, test, **options)
    return summary, residuals


def evaluate_years(folds, first_year, *, median_only, embeddings):
    """Test every year with models fitted on earlier years only."""
    years, residuals = [], []
    for train, test in folds:
        # Cases are date ordered, so a fold's vectors are the leading rows.
        end = len(train) + len(test)
        metrics, rows = evaluate(
            train,
            test,
            median_only=median_only,
            embeddings=None if embeddings is None else embeddings[:end],
        )
        years.append(
            {
                "year": test[0].issued_date.year,
                **_split_counts(train, test),
                "metrics": metrics,
            }
        )
        residuals.extend(rows)
    summary = {
        "first_test_year": first_year,
        "years": years,
        "metrics": error_metrics(residuals),
        "by_offense": group_results(residuals, itemgetter("offense")),
        "by_article": group_results(residuals, itemgetter("article")),
    }
    return summary, residuals


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Curated defendant JSONL")
    parser.add_argument("--output-dir", required=True, type=Path)
    period = parser.add_mutually_exclusive_group(required=True)
    period.add_argument(
        "--test-start", type=date.fromisoformat, help="Test everything from this date"
    )
    period.add_argument(
        "--first-test-year",
        type=int,
        help="Test each year from this one, training on earlier years",
    )
    parser.add_argument(
        "--validation-start",
        type=date.fromisoformat,
        help="Start of the evaluation period before the test cutoff",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--median-only", action="store_true")
    mode.add_argument("--structured-only", action="store_true")
    segmentation = parser.add_mutually_exclusive_group()
    segmentation.add_argument("--word-segmented", action="store_true")
    segmentation.add_argument(
        "--vncorenlp-dir", type=Path, help="Existing VnCoreNLP model directory"
    )
    parser.add_argument("--model", default=DEFAULT_PHOBERT)
    parser.add_argument(
        "--revision",
        help="Hugging Face model commit or tag (default encoder uses a pinned commit)",
    )
    parser.add_argument("--batch-size", default=16, type=int)
    parser.add_argument(
        "--max-chunks", default=8, type=int, help="Evenly spaced chunks per defendant"
    )
    parser.add_argument("--device")
    args = parser.parse_args(argv)
    if args.revision is None and args.model == DEFAULT_PHOBERT:
        args.revision = DEFAULT_PHOBERT_REVISION
    hybrid = not (args.median_only or args.structured_only)
    if hybrid and not (args.word_segmented or args.vncorenlp_dir):
        parser.error("PhoBERT requires --word-segmented or --vncorenlp-dir")
    if args.batch_size < 1 or args.max_chunks < 1:
        parser.error("--batch-size and --max-chunks must be positive")

    if args.validation_start is not None:
        if args.test_start is None:
            parser.error("--validation-start requires --test-start")
        if args.validation_start >= args.test_start:
            parser.error("--validation-start must precede --test-start")

    args.output_dir = args.output_dir.resolve()
    validation_split = None
    try:
        cases = load_cases(args.input)
        if args.test_start is None:
            cases = sorted(cases, key=lambda row: row.issued_date)
            folds = yearly_folds(cases, args.first_test_year)
        else:
            train, test = temporal_split(cases, args.test_start)
            if args.validation_start is not None:
                earlier, validation = temporal_split(train, args.validation_start)
                validation_split = (args.validation_start, earlier, validation)
                train = earlier + validation
            cases = train + test
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    def embed(texts):
        segment = word_segmenter(args.vncorenlp_dir)
        return phobert_embeddings(
            texts,
            segment,
            args.model,
            args.revision,
            args.batch_size,
            args.max_chunks,
            args.device,
        )

    embeddings = embed([row.text for row in cases]) if hybrid else None
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if hybrid:
        np.savez(
            args.output_dir / "embeddings.npz",
            vectors=embeddings,
            doc_names=np.array([row.doc_name for row in cases]),
            provinces=np.array([row.province for row in cases]),
            issued_dates=np.array([row.issued_date.isoformat() for row in cases]),
        )
    if args.test_start is None:
        period_summary, residuals = evaluate_years(
            folds,
            args.first_test_year,
            median_only=args.median_only,
            embeddings=embeddings,
        )
    else:
        period_summary, residuals = evaluate_cutoff(
            train,
            test,
            args.test_start,
            validation_split,
            {
                "median_only": args.median_only,
                "embeddings": embeddings,
                "output_dir": args.output_dir,
            },
        )
    summary = {
        "labels": label_status(row.reviewed for row in cases),
        "reference_model": residuals[0]["model"],
        "prediction_floor_months": PREDICTION_FLOOR_MONTHS,
        "phobert": {
            "model": args.model,
            "revision": args.revision,
            "max_chunks": args.max_chunks,
            "batch_size": args.batch_size,
            "word_segmentation": "presegmented" if args.word_segmented else "VnCoreNLP",
        }
        if hybrid
        else None,
        **period_summary,
        "mae_differences": mae_differences(residuals),
    }
    (args.output_dir / "metrics.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (args.output_dir / "residuals.jsonl").open("w", encoding="utf-8") as stream:
        for row in residuals:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
