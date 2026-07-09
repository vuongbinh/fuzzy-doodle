import re
from typing import Any

_PUNCTUATION_PATTERN = re.compile(r"[^\w\s]", flags=re.UNICODE)
_WHITESPACE_PATTERN = re.compile(r"\s+")


def tokenize_vietnamese(text: str) -> str:
    """Tokenize Vietnamese text with underthesea when available."""
    if not isinstance(text, str):
        text = ""

    try:
        from underthesea import word_tokenize

        tokenized = word_tokenize(text, format="text")
        if isinstance(tokenized, str) and tokenized.strip():
            return tokenized
    except Exception:
        pass

    return _WHITESPACE_PATTERN.sub(" ", text).strip()


def preprocess_text(
    text: Any,
    lowercase: bool = True,
    remove_punctuation: bool = True,
    use_vietnamese_segmentation: bool = False,
) -> str:
    """Normalize text with optional punctuation removal and segmentation."""
    if not isinstance(text, str):
        text = ""

    if lowercase:
        text = text.lower()

    if remove_punctuation:
        text = _PUNCTUATION_PATTERN.sub(" ", text)

    text = _WHITESPACE_PATTERN.sub(" ", text).strip()

    if use_vietnamese_segmentation:
        text = tokenize_vietnamese(text)

    return text
