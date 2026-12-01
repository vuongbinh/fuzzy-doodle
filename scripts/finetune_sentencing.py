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
    TEST_START,
    VALIDATION_START,
    Case,
    apply_medians,
    chunk_ids,
    error_metrics,
    fit_medians,
    group_results,
    load_cases,
    mae_differences,
    residual_rows,
    selection_score,
    temporal_split,
    word_segmenter,
)
from src.sentencing_checks import label_status
from src.sentencing_features import FEATURE_NAMES, feature_vector


MODEL_NAME = "phobert_finetuned"
# Fixed before any 2024 score was seen.
MAX_EPOCHS = 12
PATIENCE = 2
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_SHARE = 0.1
BATCH_CASES = 8
MAX_CHUNKS = 8
DROPOUT = 0.1
CLIP_NORM = 1.0
SEED = 42
FACTS_WIDTH = 32
# New layers learn faster than the pretrained ones.
FACTS_LEARNING_RATE = 1e-3
FIXED_SETTINGS = {
    "max_epochs": MAX_EPOCHS,
    "patience": PATIENCE,
    "facts_width": FACTS_WIDTH,
    "facts_learning_rate": FACTS_LEARNING_RATE,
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
    """One number per case from the mean of its chunk vectors, plus any facts."""

    def __init__(self, encoder, with_facts: bool = False):
        super().__init__()
        self.encoder = encoder
        self.dropout = torch.nn.Dropout(DROPOUT)
        width = encoder.config.hidden_size
        self.facts_layer = None
        if with_facts:
            self.facts_layer = torch.nn.Sequential(
                torch.nn.Linear(len(FEATURE_NAMES), FACTS_WIDTH), torch.nn.GELU()
            )
            width += FACTS_WIDTH
        self.head = torch.nn.Linear(width, 1)

    def forward(self, input_ids, attention_mask, owners, cases: int, facts=None):
        tokens = self.encoder(
            input_ids=input_ids, attention_mask=attention_mask
        ).last_hidden_state
        mask = attention_mask.unsqueeze(-1)
        chunks = (tokens * mask).sum(dim=1) / mask.sum(dim=1)
        totals = chunks.new_zeros((cases, chunks.shape[1]))
        totals.index_add_(0, owners, chunks)
        counts = torch.bincount(owners, minlength=cases).unsqueeze(-1)
        vectors = self.dropout(totals / counts)
        if self.facts_layer is not None:
            vectors = torch.cat((vectors, self.facts_layer(facts)), dim=1)
        return self.head(vectors).squeeze(-1)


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


def _facts_matrix(rows) -> np.ndarray:
    """Facts come from the same text the model reads, before word segmentation."""
    return np.array([feature_vector(row.text) for row in rows])


def _facts_inputs(fitted, rows, device):
    """Standardized facts for a model that uses them, otherwise None."""
    stats = fitted["facts"]
    if stats is None:
        return None
    matrix = (_facts_matrix(rows) - stats["mean"]) / np.array(stats["std"])
    return torch.tensor(matrix, dtype=torch.float32, device=device)


def _forward(fitted, case_chunks, facts, device):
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
            facts,
        )
    return output.float()


def fit(
    rows,
    chunks,
    tokenizer,
    model_id,
    revision,
    epochs,
    device,
    on_epoch=None,
    use_facts=False,
):
    """Train a fresh model for up to `epochs` passes of a MAX_EPOCHS schedule.

    Training stops early when `on_epoch(epoch, fitted)` returns true.
    """
    torch.manual_seed(SEED)
    medians, fallback = fit_medians(rows)
    residual = np.array([row.months for row in rows]) - apply_medians(
        medians, fallback, rows
    )
    scale = max(1.0, float(np.abs(residual).mean()))
    target = torch.tensor(residual / scale, dtype=torch.float32, device=device)
    stats = None
    if use_facts:
        matrix = _facts_matrix(rows)
        deviation = matrix.std(axis=0)
        stats = {
            "names": list(FEATURE_NAMES),
            "mean": matrix.mean(axis=0).tolist(),
            "std": np.where(deviation > 0, deviation, 1.0).tolist(),
        }
    model = Regressor(_load_encoder(model_id, revision), use_facts).to(device)
    fitted = {
        "model": model,
        "tokenizer": tokenizer,
        "medians": medians,
        "fallback": fallback,
        "scale": scale,
        "facts": stats,
    }
    facts = _facts_inputs(fitted, rows, device)
    groups = [{"params": []}, {"params": [], "lr": FACTS_LEARNING_RATE}]
    for name, parameter in model.named_parameters():
        groups[name.startswith("facts_layer")]["params"].append(parameter)
    optimizer = torch.optim.AdamW(
        [group for group in groups if group["params"]],
        lr=LEARNING_RATE,
        weight_decay=WEIGHT_DECAY,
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
            output = _forward(
                fitted,
                [chunks[index] for index in picked],
                None if facts is None else facts[picked],
                device,
            )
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
        if on_epoch is not None and on_epoch(epoch, fitted):
            break
    return fitted


def predict(fitted, rows, chunks, device) -> np.ndarray:
    """Months: the group median plus the scaled model output."""
    fitted["model"].eval()
    facts = _facts_inputs(fitted, rows, device)
    outputs = []
    with torch.inference_mode():
        for start in range(0, len(rows), BATCH_CASES):
            picked = slice(start, start + BATCH_CASES)
            output = _forward(
                fitted,
                chunks[picked],
                None if facts is None else facts[picked],
                device,
            )
            outputs.extend(output.tolist())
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
    if fitted["facts"] is not None:
        torch.save(fitted["model"].facts_layer.state_dict(), folder / "facts.pt")
    stored = {
        **settings,
        "facts": fitted["facts"],
        "fallback": fitted["fallback"],
        "scale": fitted["scale"],
        "medians": [[*key, value] for key, value in sorted(fitted["medians"].items())],
    }
    (folder / "settings.json").write_text(
        json.dumps(stored, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def load(folder: Path, device) -> dict:
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    # Models saved before facts were an input have no "facts" entry.
    stats = settings.get("facts")
    if stats and stats["names"] != list(FEATURE_NAMES):
        raise ValueError(f"{folder.name} was trained with different facts")
    model = Regressor(_load_encoder(str(folder), None), bool(stats))
    layers = {"head.pt": model.head}
    if stats:
        layers["facts.pt"] = model.facts_layer
    for name, layer in layers.items():
        layer.load_state_dict(
            torch.load(folder / name, map_location="cpu", weights_only=True)
        )
    return {
        "model": model.to(device),
        "tokenizer": _load_tokenizer(str(folder), None),
        "medians": {
            (offense, article): value for offense, article, value in settings["medians"]
        },
        "fallback": settings["fallback"],
        "scale": settings["scale"],
        "facts": stats,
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


def model_settings(args, epochs: int, trained_before: str, cases) -> dict:
    """What is stored with a model, beside what `save` adds."""
    import transformers

    return {
        **FIXED_SETTINGS,
        "model": args.model,
        "revision": args.revision,
        "epochs": epochs,
        "trained_before": trained_before,
        "labels": label_status(row.reviewed for row in cases),
        "versions": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
        },
    }


def train(args, earlier, validation, test, device) -> None:
    before_test = earlier + validation
    segment = word_segmenter(args.vncorenlp_dir)
    tokenizer = _load_tokenizer(args.model, args.revision)
    chunks = _encode(tokenizer, [segment(model_input(row)) for row in before_test])
    earlier_chunks = chunks[: len(earlier)]
    validation_chunks = chunks[len(earlier) :]
    epochs, scores = [], []

    def score(epoch, fitted):
        rows = _scored(fitted, validation, validation_chunks, device)
        epochs.append(rows)
        scores.append(selection_score(rows, MODEL_NAME))
        print(f"epoch {epoch} validation score {scores[-1]:.4f} months", flush=True)
        return epoch - (int(np.argmin(scores)) + 1) >= PATIENCE

    common = (tokenizer, args.model, args.revision)
    fit(
        earlier,
        earlier_chunks,
        *common,
        MAX_EPOCHS,
        device,
        on_epoch=score,
        use_facts=args.facts,
    )
    selected = int(np.argmin(scores)) + 1
    print(f"selected {selected} epochs; training on all earlier cases", flush=True)

    fitted = fit(before_test, chunks, *common, selected, device, use_facts=args.facts)
    settings = model_settings(args, selected, TEST_START.isoformat(), before_test)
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
        "epoch_validation_scores": scores,
        "validation": {
            "defendants": len(chosen),
            "metrics": error_metrics(chosen),
            "mae_differences": mae_differences(chosen),
            "by_offense": group_results(chosen, itemgetter("offense")),
            "selection_score": scores[selected - 1],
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


def add_input_arguments(command) -> None:
    command.add_argument("input", type=Path, help="Curated defendant JSONL")
    command.add_argument("--output-dir", required=True, type=Path)
    segmentation = command.add_mutually_exclusive_group(required=True)
    segmentation.add_argument("--word-segmented", action="store_true")
    segmentation.add_argument(
        "--vncorenlp-dir", type=Path, help="Existing VnCoreNLP model directory"
    )


def add_model_arguments(command) -> None:
    command.add_argument("--model", default=DEFAULT_PHOBERT)
    command.add_argument("--revision", help="Hugging Face model commit or tag")


def pin_revision(args) -> None:
    """The default model is used at one fixed revision unless another is named."""
    if args.revision is None and args.model == DEFAULT_PHOBERT:
        args.revision = DEFAULT_PHOBERT_REVISION


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser("train", help="Train, choose epochs and test")
    scoring = commands.add_parser("evaluate", help="Score a saved model")
    scoring.add_argument("model_dir", type=Path)
    for command in (training, scoring):
        add_input_arguments(command)
    add_model_arguments(training)
    training.add_argument(
        "--facts", action="store_true", help="Also give the model the extracted facts"
    )
    args = parser.parse_args(argv)

    args.output_dir = args.output_dir.resolve()
    if (args.output_dir / "metrics.json").exists():
        parser.error(f"{args.output_dir} already holds results")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        if args.command == "evaluate":
            evaluate_saved(args, device)
            return
        pin_revision(args)
        before, test = temporal_split(load_cases(args.input), TEST_START)
        earlier, validation = temporal_split(before, VALIDATION_START)
        train(args, earlier, validation, test, device)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
