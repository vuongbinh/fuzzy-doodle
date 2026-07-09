from typing import Any, Sequence

try:
    from torch.utils.data import Dataset
except Exception:  # pragma: no cover
    class Dataset:  # type: ignore[override]
        pass


class NLPDataset(Dataset):
    """Dataset wrapper for plain text and optional tokenizer usage."""

    def __init__(
        self,
        texts: Sequence[str],
        labels: Sequence[int] | None = None,
        tokenizer: Any = None,
        max_length: int = 128,
    ) -> None:
        self.texts = list(texts)
        self.labels = list(labels) if labels is not None else None
        self.tokenizer = tokenizer
        self.max_length = max_length

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, idx: int) -> Any:
        text = self.texts[idx]
        label = self.labels[idx] if self.labels is not None else None

        if self.tokenizer is None:
            return (text, label) if label is not None else text

        encoded = self.tokenizer(
            text,
            truncation=True,
            padding="max_length",
            max_length=self.max_length,
            return_tensors="pt",
        )

        encoded = {
            key: value.squeeze(0) if hasattr(value, "squeeze") else value
            for key, value in encoded.items()
        }

        if label is not None:
            encoded["labels"] = label

        return encoded
