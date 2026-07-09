from typing import Any, Dict, List, Optional, Tuple, Union
import torch
from torch.utils.data import Dataset

class NLPDataset(Dataset):
    """Custom Dataset for NLP classification and generation tasks.

    Can be used with or without a Hugging Face tokenizer.
    """

    def __init__(
        self,
        texts: List[str],
        labels: Optional[List[Union[int, float]]] = None,
        tokenizer: Optional[Any] = None,
        max_len: int = 128,
        preprocess_fn: Optional[Any] = None,
    ):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_len = max_len
        self.preprocess_fn = preprocess_fn

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(
        self, idx: int
    ) -> Union[Dict[str, torch.Tensor], Tuple[str, Optional[Union[int, float]]]]:
        raw_text = self.texts[idx]
        text = self.preprocess_fn(raw_text) if self.preprocess_fn else raw_text

        # If a transformer tokenizer is provided, return tokenized tensors
        if self.tokenizer is not None:
            encoding = self.tokenizer(
                text,
                add_special_tokens=True,
                max_length=self.max_len,
                padding="max_length",
                truncation=True,
                return_tensors="pt",
            )

            item = {
                "input_ids": encoding["input_ids"].flatten(),
                "attention_mask": encoding["attention_mask"].flatten(),
            }

            if "token_type_ids" in encoding:
                item["token_type_ids"] = encoding["token_type_ids"].flatten()

            if self.labels is not None:
                item["labels"] = torch.tensor(self.labels[idx], dtype=torch.long)

            return item

        # Otherwise, return text and label for simple baseline models
        label = self.labels[idx] if self.labels is not None else None
        return text, label
