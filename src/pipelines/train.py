from typing import Any, Dict, List, Union
import torch
from torch.utils.data import DataLoader
from src.models.baseline import BaselineClassifier
from src.utils.helpers import setup_logger

logger = setup_logger("train_pipeline")

def train_baseline(
    texts: List[str],
    labels: List[Union[int, float]],
    config: Dict[str, Any],
    save_path: str,
) -> BaselineClassifier:
    """Trains and serializes a traditional ML baseline classifier."""
    logger.info("Starting training of traditional baseline model...")

    baseline_cfg = config.get("baseline", {})
    model_type = baseline_cfg.get("model_type", "ridge")
    vectorizer_params = baseline_cfg.get("vectorizer", {})
    classifier_params = baseline_cfg.get("hyperparams", {})

    model = BaselineClassifier(
        model_type=model_type,
        vectorizer_params=vectorizer_params,
        classifier_params=classifier_params,
    )

    model.fit(texts, labels)
    logger.info(f"Baseline model training complete. Saving pipeline to {save_path}...")
    model.save(save_path)
    return model

def train_transformer_pytorch(
    model: torch.nn.Module,
    train_loader: DataLoader,
    val_loader: DataLoader,
    config: Dict[str, Any],
    device: str = "cpu",
) -> torch.nn.Module:
    """Trains a PyTorch sequence classification model using a standard training

    loop.
    """
    logger.info("Starting training of deep learning transformer model...")
    model.to(device)

    train_cfg = config.get("transformer", {}).get("training", {})
    epochs = train_cfg.get("epochs", 3)
    lr = float(train_cfg.get("learning_rate", 2e-5))

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr)

    for epoch in range(epochs):
        model.train()
        total_loss = 0.0

        for batch in train_loader:
            optimizer.zero_grad()

            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)

            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            loss = outputs.loss
            loss.backward()
            optimizer.step()

            total_loss += loss.item()

        avg_loss = total_loss / len(train_loader)
        logger.info(f"Epoch {epoch + 1}/{epochs} - Training Loss: {avg_loss:.4f}")

        # Basic validation check
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for batch in val_loader:
                input_ids = batch["input_ids"].to(device)
                attention_mask = batch["attention_mask"].to(device)
                labels = batch["labels"].to(device)

                outputs = model(
                    input_ids=input_ids, attention_mask=attention_mask, labels=labels
                )
                val_loss += outputs.loss.item()

        avg_val_loss = val_loss / len(val_loader)
        logger.info(f"Epoch {epoch + 1}/{epochs} - Validation Loss: {avg_val_loss:.4f}")

    logger.info("Transformer model training complete.")
    return model
