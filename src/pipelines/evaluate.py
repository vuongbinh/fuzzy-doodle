from typing import Any, Dict, List, Union
import torch
from torch.utils.data import DataLoader
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from src.utils.helpers import setup_logger

logger = setup_logger("evaluate_pipeline")

def evaluate_predictions(y_true: List[Any], y_pred: List[Any]) -> Dict[str, float]:
    """Calculates accuracy, precision, recall, and F1 score for predictions."""
    accuracy = accuracy_score(y_true, y_pred)

    # Use binary average as default, fallback to macro if multiclass
    try:
        precision, recall, f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average="binary"
        )
    except ValueError:
        precision, recall, f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average="macro"
        )

    return {
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
    }

def evaluate_baseline(
    model: Any, texts: List[str], labels: List[Union[int, float]]
) -> Dict[str, float]:
    """Generates predictions and evaluates baseline model."""
    logger.info("Evaluating baseline classification model...")
    y_pred = model.predict(texts)
    metrics = evaluate_predictions(labels, y_pred)

    for k, v in metrics.items():
        logger.info(f"Baseline - {k}: {v:.4f}")
    return metrics

def evaluate_transformer(
    model: torch.nn.Module, dataloader: DataLoader, device: str = "cpu"
) -> Dict[str, float]:
    """Runs evaluation over a DataLoader for a PyTorch classification model."""
    logger.info("Evaluating deep learning transformer model...")
    model.eval()
    model.to(device)

    all_preds = []
    all_labels = []

    with torch.no_grad():
        for batch in dataloader:
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"]

            outputs = model(input_ids=input_ids, attention_mask=attention_mask)
            logits = outputs.logits
            preds = torch.argmax(logits, dim=-1)

            all_preds.extend(preds.cpu().tolist())
            all_labels.extend(labels.tolist())

    metrics = evaluate_predictions(all_labels, all_preds)
    for k, v in metrics.items():
        logger.info(f"Transformer - {k}: {v:.4f}")
    return metrics
