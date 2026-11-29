"""Fine-tune PhoBERT to predict prison terms, and score a saved model."""

import argparse
import json
import platform
from contextlib import nullcontext
from datetime import date
from operator import itemgetter
from pathlib import Path

import numpy as np
import torch

from scripts.train_sentencing import (
    DEFAULT_PHOBERT,
    DEFAULT_PHOBERT_REVISION,
    PREDICTION_FLOOR_MONTHS,
    Case,
    apply_medians,
    chunk_ids,
    error_metrics,
    fit_medians,
    group_results,
    load_cases,
    mae_differences,
    residual_rows,
    temporal_split,
    word_segmenter,
)
from src.sentencing_checks import label_status


MODEL_NAME = "phobert_finetuned"
VALIDATION_START = date(2024, 1, 1)
TEST_START = date(2025, 1, 1)
# Fixed before any 2024 score was seen.
MAX_EPOCHS = 5
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_SHARE = 0.1
BATCH_CASES = 8
MAX_CHUNKS = 8
DROPOUT = 0.1
CLIP_NORM = 1.0
SEED = 42
FIXED_SETTINGS = {
    "max_epochs": MAX_EPOCHS,
    "learning_rate": LEARNING_RATE,
    "weight_decay": WEIGHT_DECAY,
    "warmup_share": WARMUP_SHARE,
    "batch_cases": BATCH_CASES,
    "max_chunks": MAX_CHUNKS,
    "dropout": DROPOUT,
    "clip_norm": CLIP_NORM,
    "seed": SEED,
}


def model_input(case: Case) -> str:
    """Name the offence and clause before the facts."""
    number, _, clause = case.article.split(":")[-1].partition(".")
    provision = f"Điều {number} khoản {clause}" if clause else f"Điều {number}"
    return f"Tội {case.offense}. {provision}. {case.text}"


class Regressor(torch.nn.Module):
    """One number per case from the mean of its chunk vectors."""

    def __init__(self, encoder):
        super().__init__()
        self.encoder = encoder
        self.dropout = torch.nn.Dropout(DROPOUT)
        self.head = torch.nn.Linear(encoder.config.hidden_size, 1)

    def forward(self, input_ids, attention_mask, owners, cases: int):
        tokens = self.encoder(
            input_ids=input_ids, attention_mask=attention_mask
        ).last_hidden_state
        mask = attention_mask.unsqueeze(-1)
        chunks = (tokens * mask).sum(dim=1) / mask.sum(dim=1)
        totals = chunks.new_zeros((cases, chunks.shape[1]))
        totals.index_add_(0, owners, chunks)
        counts = torch.bincount(owners, minlength=cases).unsqueeze(-1)
        return self.head(self.dropout(totals / counts)).squeeze(-1)


def _load_tokenizer(model_id, revision):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_id, use_fast=False, revision=revision)


def _load_encoder(model_id, revision):
    from transformers import AutoModel

    return AutoModel.from_pretrained(
        model_id, revision=revision, add_pooling_layer=False
    )


def _encode(tokenizer, texts):
    return [chunk_ids(tokenizer, text, MAX_CHUNKS) for text in texts]


def _precision(device):
    """bfloat16 where the GPU has it (not on a T4); full precision elsewhere."""
    if device == "cuda" and torch.cuda.is_bf16_supported():
        return torch.autocast("cuda", dtype=torch.bfloat16)
    return nullcontext()


def _forward(fitted, case_chunks, device):
    flat = [chunk for chunks in case_chunks for chunk in chunks]
    owners = [index for index, chunks in enumerate(case_chunks) for _ in chunks]
    batch = fitted["tokenizer"].pad(
        {"input_ids": flat}, padding=True, return_tensors="pt"
    )
    with _precision(device):
        output = fitted["model"](
            batch["input_ids"].to(device),
            batch["attention_mask"].to(device),
            torch.tensor(owners, device=device),
            len(case_chunks),
        )
    return output.float()


def fit(rows, chunks, tokenizer, model_id, revision, epochs, device, on_epoch=None):
    """Train a fresh model for `epochs` passes of a MAX_EPOCHS schedule."""
    torch.manual_seed(SEED)
    medians, fallback = fit_medians(rows)
    residual = np.array([row.months for row in rows]) - apply_medians(
        medians, fallback, rows
    )
    scale = max(1.0, float(np.abs(residual).mean()))
    target = torch.tensor(residual / scale, dtype=torch.float32, device=device)
    model = Regressor(_load_encoder(model_id, revision)).to(device)
    fitted = {
        "model": model,
        "tokenizer": tokenizer,
        "medians": medians,
        "fallback": fallback,
        "scale": scale,
    }
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY
    )
    steps = -(-len(rows) // BATCH_CASES)
    total = steps * MAX_EPOCHS
    warmup = max(1, round(WARMUP_SHARE * total))

    def rate(step):
        if step < warmup:
            return (step + 1) / warmup
        return max(0.0, (total - step) / (total - warmup))

    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, rate)
    shuffle = torch.Generator().manual_seed(SEED)
    for epoch in range(1, epochs + 1):
        model.train()
        order = torch.randperm(len(rows), generator=shuffle).tolist()
        losses = []
        for step in range(steps):
            picked = order[step * BATCH_CASES : (step + 1) * BATCH_CASES]
            output = _forward(fitted, [chunks[index] for index in picked], device)
            loss = torch.nn.functional.l1_loss(output, target[picked])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), CLIP_NORM)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
            losses.append(loss.item())
            if (step + 1) % 50 == 0 or step + 1 == steps:
                print(
                    f"epoch {epoch}/{epochs} step {step + 1}/{steps} "
                    f"loss {np.mean(losses[-50:]):.4f}",
                    flush=True,
                )
        if on_epoch is not None:
            on_epoch(epoch, fitted)
    return fitted


def predict(fitted, rows, chunks, device) -> np.ndarray:
    """Months: the group median plus the scaled model output."""
    fitted["model"].eval()
    outputs = []
    with torch.inference_mode():
        for start in range(0, len(rows), BATCH_CASES):
            batch = chunks[start : start + BATCH_CASES]
            outputs.extend(_forward(fitted, batch, device).tolist())
    baseline = apply_medians(fitted["medians"], fitted["fallback"], rows)
    return np.maximum(
        PREDICTION_FLOOR_MONTHS, baseline + fitted["scale"] * np.array(outputs)
    )


def _scored(fitted, rows, chunks, device) -> list[dict]:
    baseline = apply_medians(fitted["medians"], fitted["fallback"], rows)
    return residual_rows(
        rows,
        {"median": baseline, MODEL_NAME: predict(fitted, rows, chunks, device)},
    )


def save(fitted, folder: Path, settings: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    fitted["model"].encoder.save_pretrained(folder)
    fitted["tokenizer"].save_pretrained(folder)
    torch.save(fitted["model"].head.state_dict(), folder / "head.pt")
    stored = {
        **settings,
        "fallback": fitted["fallback"],
        "scale": fitted["scale"],
        "medians": [[*key, value] for key, value in sorted(fitted["medians"].items())],
    }
    (folder / "settings.json").write_text(
        json.dumps(stored, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def load(folder: Path, device) -> dict:
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    model = Regressor(_load_encoder(str(folder), None))
    model.head.load_state_dict(
        torch.load(folder / "head.pt", map_location="cpu", weights_only=True)
    )
    return {
        "model": model.to(device),
        "tokenizer": _load_tokenizer(str(folder), None),
        "medians": {
            (offense, article): value for offense, article, value in settings["medians"]
        },
        "fallback": settings["fallback"],
        "scale": settings["scale"],
        "settings": settings,
    }


def _report(residuals, cases, trained_before) -> dict:
    differences = mae_differences(residuals)
    interval = differences[f"{MODEL_NAME}_minus_median"]["ci95"]
    return {
        "labels": label_status(row.reviewed for row in cases),
        "trained_before": trained_before,
        "test_defendants": len(residuals),
        "metrics": error_metrics(residuals),
        "by_year": group_results(residuals, lambda row: row["issued_date"][:4]),
        "by_offense": group_results(residuals, itemgetter("offense")),
        "by_article": group_results(residuals, itemgetter("article")),
        "mae_differences": differences,
        "beats_median": interval is not None and interval[1] < 0,
    }


def _write(output_dir: Path, metrics: dict, residuals: list[dict]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "residuals.jsonl").open("w", encoding="utf-8") as stream:
        for row in residuals:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    # Written last: its presence marks a finished run.
    (output_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def train(args, earlier, validation, test, device) -> None:
    import transformers

    before_test = earlier + validation
    segment = word_segmenter(args.vncorenlp_dir)
    tokenizer = _load_tokenizer(args.model, args.revision)
    chunks = _encode(tokenizer, [segment(model_input(row)) for row in before_test])
    earlier_chunks = chunks[: len(earlier)]
    validation_chunks = chunks[len(earlier) :]
    epochs = []

    def score(epoch, fitted):
        rows = _scored(fitted, validation, validation_chunks, device)
        epochs.append(rows)
        mae = error_metrics(rows)[MODEL_NAME]["mae_months"]
        print(f"epoch {epoch} validation MAE {mae:.4f} months", flush=True)

    common = (tokenizer, args.model, args.revision)
    fit(earlier, earlier_chunks, *common, MAX_EPOCHS, device, on_epoch=score)
    maes = [error_metrics(rows)[MODEL_NAME]["mae_months"] for rows in epochs]
    selected = int(np.argmin(maes)) + 1
    print(f"selected {selected} epochs; training on all earlier cases", flush=True)

    fitted = fit(before_test, chunks, *common, selected, device)
    settings = {
        **FIXED_SETTINGS,
        "model": args.model,
        "revision": args.revision,
        "epochs": selected,
        "trained_before": TEST_START.isoformat(),
        "labels": label_status(row.reviewed for row in before_test),
        "versions": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
        },
    }
    model_dir = args.output_dir / "model"
    save(fitted, model_dir, settings)
    del fitted

    # Test the model as it will be used: reloaded from disk.
    reloaded = load(model_dir, device)
    test_chunks = _encode(
        reloaded["tokenizer"], [segment(model_input(row)) for row in test]
    )
    residuals = _scored(reloaded, test, test_chunks, device)
    chosen = epochs[selected - 1]
    metrics = {
        **_report(residuals, before_test + test, TEST_START.isoformat()),
        "train_defendants": len(before_test),
        "selected_epoch": selected,
        "epoch_validation_mae": maes,
        "validation": {
            "defendants": len(chosen),
            "metrics": error_metrics(chosen),
            "mae_differences": mae_differences(chosen),
        },
        "settings": settings,
    }
    _write(args.output_dir, metrics, residuals)


def evaluate_saved(args, device) -> None:
    fitted = load(args.model_dir, device)
    cutoff = fitted["settings"]["trained_before"]
    cases = [
        row
        for row in load_cases(args.input)
        if row.issued_date >= date.fromisoformat(cutoff)
    ]
    if not cases:
        raise ValueError(
            f"No cases dated {cutoff} or later; earlier ones trained the model"
        )
    segment = word_segmenter(args.vncorenlp_dir)
    chunks = _encode(fitted["tokenizer"], [segment(model_input(row)) for row in cases])
    residuals = _scored(fitted, cases, chunks, device)
    metrics = {
        **_report(residuals, cases, cutoff),
        "training_labels": fitted["settings"]["labels"],
    }
    _write(args.output_dir, metrics, residuals)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser("train", help="Train, choose epochs and test")
    scoring = commands.add_parser("evaluate", help="Score a saved model")
    scoring.add_argument("model_dir", type=Path)
    for command in (training, scoring):
        command.add_argument("input", type=Path, help="Curated defendant JSONL")
        command.add_argument("--output-dir", required=True, type=Path)
        segmentation = command.add_mutually_exclusive_group(required=True)
        segmentation.add_argument("--word-segmented", action="store_true")
        segmentation.add_argument(
            "--vncorenlp-dir", type=Path, help="Existing VnCoreNLP model directory"
        )
    training.add_argument("--model", default=DEFAULT_PHOBERT)
    training.add_argument("--revision", help="Hugging Face model commit or tag")
    args = parser.parse_args(argv)

    args.output_dir = args.output_dir.resolve()
    if (args.output_dir / "metrics.json").exists():
        parser.error(f"{args.output_dir} already holds results")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        if args.command == "evaluate":
            evaluate_saved(args, device)
            return
        if args.revision is None and args.model == DEFAULT_PHOBERT:
            args.revision = DEFAULT_PHOBERT_REVISION
        before, test = temporal_split(load_cases(args.input), TEST_START)
        earlier, validation = temporal_split(before, VALIDATION_START)
        train(args, earlier, validation, test, device)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
