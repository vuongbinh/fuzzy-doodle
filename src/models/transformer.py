import os
from typing import Any, Optional
import torch
import torch.nn as nn

try:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False

class TransformerClassifier(nn.Module):
    """Wrapper module for Hugging Face sequence classification models."""

    def __init__(self, model_name_or_path: str, num_labels: int = 2):
        super().__init__()
        self.model_name_or_path = model_name_or_path
        self.num_labels = num_labels

        if TRANSFORMERS_AVAILABLE:
            self.tokenizer = AutoTokenizer.from_pretrained(model_name_or_path)
            self.model = AutoModelForSequenceClassification.from_pretrained(
                model_name_or_path, num_labels=num_labels
            )
        else:
            self.tokenizer = None
            self.model = None

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        labels: Optional[torch.Tensor] = None,
    ) -> Any:
        """Runs model forward pass."""
        if not TRANSFORMERS_AVAILABLE or self.model is None:
            raise RuntimeError(
                "Hugging Face transformers is not available. Please install dependencies in requirements.txt"
            )

        # Some models require token_type_ids, but standard models work with input_ids and attention_mask
        return self.model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)

    def save_pretrained(self, save_directory: str) -> None:
        """Saves model weights and tokenizer configs."""
        if not TRANSFORMERS_AVAILABLE or self.model is None:
            raise RuntimeError("Model is not loaded.")
        os.makedirs(save_directory, exist_ok=True)
        self.model.save_pretrained(save_directory)
        self.tokenizer.save_pretrained(save_directory)
