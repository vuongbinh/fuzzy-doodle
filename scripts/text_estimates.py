"""Give every case a PhoBERT estimate from a model that did not train on it.

`main` trains on 2018-2023, chooses the number of passes on 2024 and estimates
2024 and later. `copy` leaves one part of 2018-2023 out and estimates that part.
"""

import argparse
import json
import time

import numpy as np
import torch

from scripts.finetune_sentencing import (
    MAX_EPOCHS,
    PATIENCE,
    _encode,
    _load_tokenizer,
    add_input_arguments,
    add_model_arguments,
    fit,
    load,
    model_input,
    model_settings,
    pin_revision,
    predict,
    save,
)
from scripts.hybrid_cases import FOLDS, file_sha256, fold_of, read_cases, split_cases
from scripts.prepare_sentencing import write_jsonl
from scripts.train_sentencing import VALIDATION_START, word_segmenter
from src.sentencing_checks import label_status


# Seven passes for the main model, and three copies of five on two thirds.
PROJECTED_PASSES = 17
HOUR_LIMIT = 15
# Not the whole folder: on Colab the job log is already in it.
OUTPUTS = ("metrics.json", "estimates.jsonl", "model")
# Invented. The two marks must still differ after word segmentation.
MARKS_SENTENCE = "[BỊ CÁO] gặp [BỊ CÁO KHÁC]."


def _chunks(tokenizer, segment, rows) -> list:
    chunks = []
    for number, row in enumerate(rows, 1):
        chunks += _encode(tokenizer, [segment(model_input(row))])
        # Colab stops a job that stays silent for too long.
        if number % 5000 == 0 or number == len(rows):
            print(f"segmented {number}/{len(rows)}", flush=True)
    return chunks


def _prepare(args):
    """The word segmenter and tokenizer as one step from cases to chunks."""
    segment = word_segmenter(args.vncorenlp_dir)
    print(segment(MARKS_SENTENCE), flush=True)
    tokenizer = _load_tokenizer(args.model, args.revision)
    return tokenizer, lambda rows: _chunks(tokenizer, segment, rows)


def validation_error(fitted, rows, chunks, device) -> float:
    """Mean absolute error in months over all cases."""
    actual = np.array([row.months for row in rows])
    return float(np.abs(predict(fitted, rows, chunks, device) - actual).mean())


def train_main(args, train, validation, later, device):
    tokenizer, chunked = _prepare(args)
    train_chunks, validation_chunks = chunked(train), chunked(validation)
    estimated = validation + later
    estimated_chunks = validation_chunks + chunked(later)
    model_dir = args.output_dir / "model"
    errors, first_pass = [], []
    started = time.perf_counter()

    def finished_pass(epoch, fitted):
        errors.append(validation_error(fitted, validation, validation_chunks, device))
        print(f"epoch {epoch} validation error {errors[-1]:.4f} months", flush=True)
        if epoch == 1:
            first_pass.append(time.perf_counter() - started)
            hours = first_pass[0] * PROJECTED_PASSES / 3600
            print(f"projected {hours:.1f} GPU hours for the four trainings", flush=True)
            if hours > args.hour_limit:
                raise ValueError(
                    f"Projected {hours:.1f} GPU hours is over the limit of "
                    f"{args.hour_limit:g}"
                )
        best = int(np.argmin(errors)) + 1
        if best == epoch:
            settings = model_settings(args, epoch, VALIDATION_START.isoformat(), train)
            save(fitted, model_dir, settings)
        return epoch - best >= PATIENCE

    fit(
        train,
        train_chunks,
        tokenizer,
        args.model,
        args.revision,
        MAX_EPOCHS,
        device,
        on_epoch=finished_pass,
    )
    # The best pass, as saved, makes the estimates.
    values = predict(load(model_dir, device), estimated, estimated_chunks, device)
    extra = {
        "selected_epoch": int(np.argmin(errors)) + 1,
        "validation_mae_by_epoch": errors,
        "seconds_per_pass": first_pass[0],
    }
    return train, estimated, values, extra


def train_copy(args, train, device):
    kept = [row for row in train if fold_of(row.doc_name) != args.fold]
    held = [row for row in train if fold_of(row.doc_name) == args.fold]
    if not kept or not held:
        raise ValueError(f"Part {args.fold} leaves nothing to train on or to estimate")
    tokenizer, chunked = _prepare(args)
    kept_chunks, held_chunks = chunked(kept), chunked(held)
    fitted = fit(
        kept,
        kept_chunks,
        tokenizer,
        args.model,
        args.revision,
        args.epochs,
        device,
    )
    values = predict(fitted, held, held_chunks, device)
    return kept, held, values, {"fold": args.fold, "epochs": args.epochs}


def _write(args, trained, estimated, values, extra) -> None:
    write_jsonl(
        args.output_dir / "estimates.jsonl",
        (
            {
                "doc_name": row.doc_name,
                "defendant_id": row.defendant_id,
                "estimate": float(value),
            }
            for row, value in zip(estimated, values, strict=True)
        ),
    )
    metrics = {
        "stage": args.stage,
        "input_sha256": file_sha256(args.input),
        "model": args.model,
        "revision": args.revision,
        "train_defendants": len(trained),
        "estimated_defendants": len(estimated),
        "labels": label_status(row.reviewed for row in trained),
        **extra,
    }
    # Written last: its presence marks a finished run.
    (args.output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest="stage", required=True)
    whole = stages.add_parser("main", help="Train on 2018-2023; estimate later cases")
    part = stages.add_parser("copy", help="Leave one part out and estimate it")
    for command in (whole, part):
        add_input_arguments(command)
        add_model_arguments(command)
    whole.add_argument("--hour-limit", type=float, default=HOUR_LIMIT)
    part.add_argument("--fold", required=True, type=int, choices=range(FOLDS))
    part.add_argument(
        "--epochs", required=True, type=int, choices=range(1, MAX_EPOCHS + 1)
    )
    args = parser.parse_args(argv)

    args.output_dir = args.output_dir.resolve()
    if any((args.output_dir / name).exists() for name in OUTPUTS):
        parser.error(f"{args.output_dir} already holds earlier output")
    pin_revision(args)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        train, validation, later = split_cases(read_cases(args.input))
        if args.stage == "main":
            result = train_main(args, train, validation, later, device)
        else:
            result = train_copy(args, train, device)
        _write(args, *result)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
