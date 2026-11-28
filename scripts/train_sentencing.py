"""Compare prison-term regressors on a held-out period of defendant records."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import json
import math
from pathlib import Path
from statistics import median

import numpy as np


DEFAULT_PHOBERT = "vinai/phobert-base-v2"
DEFAULT_PHOBERT_REVISION = "86cd7fd4c148980922ac11a2cf5e257f2ba639e1"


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


def load_cases(path: Path) -> list[Case]:
    cases = []
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                fields = ("doc_name", "province", "offense", "article", "text")
                if any(
                    not isinstance(row[key], str) or not row[key].strip()
                    for key in fields
                ):
                    raise ValueError("expected nonempty text fields")
                months = row["months"]
                if (
                    type(months) not in (int, float)
                    or not math.isfinite(months)
                    or months <= 0
                ):
                    raise ValueError("months must be finite and positive")
                counts = [
                    row.get(key) for key in ("aggravating_count", "mitigating_count")
                ]
                if any(
                    value is not None and (type(value) is not int or value < 0)
                    for value in counts
                ):
                    raise ValueError("expected nonnegative integer factor counts")
                defendant_id = row.get("defendant_id")
                if defendant_id is not None and (
                    not isinstance(defendant_id, str) or not defendant_id.strip()
                ):
                    raise ValueError("expected a nonempty defendant ID")
                cases.append(
                    Case(
                        row["doc_name"],
                        date.fromisoformat(row["issued_date"]),
                        row["province"],
                        row["offense"],
                        row["article"],
                        float(months),
                        row["text"],
                        *counts,
                        defendant_id,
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


def median_predictions(train: list[Case], test: list[Case]) -> np.ndarray:
    grouped = defaultdict(list)
    for row in train:
        grouped[row.offense, row.article].append(row.months)
    medians = {key: median(values) for key, values in grouped.items()}
    fallback = median(row.months for row in train)
    return np.array([medians.get((row.offense, row.article), fallback) for row in test])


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


def lightgbm_predictions(train_x, test_x, labels, model_path=None) -> np.ndarray:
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
    return np.maximum(0.0, model.booster_.predict(test_x))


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
    max_tokens = 256 - tokenizer.num_special_tokens_to_add(pair=False)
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
        token_ids = tokenizer.encode(
            segment(text), add_special_tokens=False, verbose=False
        )
        if not token_ids:
            raise ValueError("word segmentation produced an empty model input")
        starts = range(0, len(token_ids), max_tokens)
        selected = np.linspace(
            0, len(starts) - 1, min(len(starts), max_chunks), dtype=int
        )
        for index in selected:
            start = starts[index]
            pending.append(
                tokenizer.build_inputs_with_special_tokens(
                    token_ids[start : start + max_tokens]
                )
            )
            owners.append(owner)
            if len(pending) == batch_size:
                flush()
    if pending:
        flush()
    return vectors / counts[:, None]


def evaluate(train, test, *, median_only=False, output_dir=None, embeddings=None):
    labels = np.array([row.months for row in train])
    actual = np.array([row.months for row in test])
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

    metrics = {}
    for name, predicted in predictions.items():
        errors = actual - predicted
        metrics[name] = {
            "mae_months": float(np.abs(errors).mean()),
            "rmse_months": float(np.sqrt(np.square(errors).mean())),
        }

    reference = next(reversed(predictions))
    residuals = [
        {
            "doc_name": row.doc_name,
            "defendant_id": row.defendant_id,
            "issued_date": row.issued_date.isoformat(),
            "province": row.province,
            "offense": row.offense,
            "article": row.article,
            "actual_months": row.months,
            "predicted_months": float(prediction),
            "residual_months": float(row.months - prediction),
            "model": reference,
        }
        for row, prediction in zip(test, predictions[reference], strict=True)
    ]
    return metrics, residuals


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Curated defendant JSONL")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--test-start", required=True, type=date.fromisoformat)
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

    if args.validation_start is not None and args.validation_start >= args.test_start:
        parser.error("--validation-start must precede --test-start")

    args.output_dir = args.output_dir.resolve()
    try:
        train, test = temporal_split(load_cases(args.input), args.test_start)
        if args.validation_start is not None:
            earlier, validation = temporal_split(train, args.validation_start)
            train = earlier + validation
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    def embed(texts):
        def segment(text):
            return text

        if args.vncorenlp_dir:
            import os
            import py_vncorenlp

            cwd = Path.cwd()
            try:
                segmenter = py_vncorenlp.VnCoreNLP(
                    annotators=["wseg"], save_dir=str(args.vncorenlp_dir.resolve())
                )
            finally:
                os.chdir(cwd)

            def segment(text):
                return " ".join(segmenter.word_segment(text))

        return phobert_embeddings(
            texts,
            segment,
            args.model,
            args.revision,
            args.batch_size,
            args.max_chunks,
            args.device,
        )

    embeddings = embed([row.text for row in train + test]) if hybrid else None
    validation_summary = None
    if args.validation_start is not None:
        validation_metrics, _ = evaluate(
            earlier,
            validation,
            median_only=args.median_only,
            embeddings=embeddings[: len(train)] if hybrid else None,
        )
        validation_summary = {
            "start": args.validation_start.isoformat(),
            "train_defendants": len(earlier),
            "validation_defendants": len(validation),
            "train_judgments": len({row.doc_name for row in earlier}),
            "validation_judgments": len({row.doc_name for row in validation}),
            "metrics": validation_metrics,
        }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    metrics, residuals = evaluate(
        train,
        test,
        median_only=args.median_only,
        embeddings=embeddings,
        output_dir=args.output_dir,
    )
    summary = {
        "test_start": args.test_start.isoformat(),
        "train_defendants": len(train),
        "test_defendants": len(test),
        "train_judgments": len({row.doc_name for row in train}),
        "test_judgments": len({row.doc_name for row in test}),
        "reference_model": residuals[0]["model"],
        "prediction_floor_months": 0,
        "phobert": {
            "model": args.model,
            "revision": args.revision,
            "max_chunks": args.max_chunks,
            "batch_size": args.batch_size,
            "word_segmentation": "presegmented" if args.word_segmented else "VnCoreNLP",
        }
        if hybrid
        else None,
        "metrics": metrics,
    }
    if validation_summary is not None:
        summary["validation"] = validation_summary
    (args.output_dir / "metrics.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    with (args.output_dir / "residuals.jsonl").open("w", encoding="utf-8") as stream:
        for row in residuals:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
