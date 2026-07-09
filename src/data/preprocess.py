import re
import string
import html
from typing import Union
from src.core.enums import SourceType

# Try to import underthesea for Vietnamese word segmentation
try:
    from underthesea import word_tokenize
    UNDERTHESEA_AVAILABLE = True
except ImportError:
    UNDERTHESEA_AVAILABLE = False

def preprocess_text(
    text: Union[str, float],
    lowercase: bool = True,
    remove_punctuation: bool = True,
    use_vietnamese_segmentation: bool = False,
) -> str:
    """Preprocesses a raw string of text by normalizing spaces, optionally

    lowercasing, removing punctuation, and applying word segmentation.
    """
    if not isinstance(text, str):
        return ""

    # Normalize whitespace
    text = re.sub(r"\s+", " ", text).strip()

    if lowercase:
        text = text.lower()

    if remove_punctuation:
        # Keep letters, numbers, and basic whitespaces, strip standard punctuation
        text = text.translate(str.maketrans("", "", string.punctuation))

    if use_vietnamese_segmentation:
        text = tokenize_vietnamese(text)

    # Standardize spaces one last time
    text = re.sub(r"\s+", " ", text).strip()
    return text

def tokenize_vietnamese(text: str) -> str:
    """Segments Vietnamese words using underthesea if available.

    E.g. "học sinh" -> "học_sinh"
    """
    if UNDERTHESEA_AVAILABLE:
        try:
            return word_tokenize(text, format="text")
        except Exception:
            # Fallback if underthesea throws error due to internal issues
            return text
    return text

def clean_html(text: str) -> str:
    """Strips HTML tags and unescapes HTML entities from text."""
    if not text:
        return ""
    # Strip tags using regex
    clean_text = re.sub(r"<[^>]+>", "", text)
    # Unescape HTML entities (e.g. &amp; -> &)
    clean_text = html.unescape(clean_text)
    # Normalize spaces
    clean_text = re.sub(r"\s+", " ", clean_text).strip()
    return clean_text

def normalize_social_post(text: str) -> str:
    """Cleans and normalizes social media post formatting."""
    if not text:
        return ""
    # Normalize whitespace, but preserve hashtags and punctuation
    text = re.sub(r"\s+", " ", text).strip()
    return text

def detect_content_type(text: str) -> SourceType:
    """Detects whether raw text resembles an article or a social post.

    Heuristics:
    - Contains typical social post patterns (e.g. hashtags, many exclamation marks)
    - Shorter than 200 characters
    - Otherwise, classified as pasted article/URL source
    """
    if not text:
        return SourceType.UNKNOWN
        
    text_strip = text.strip()
    
    # Check for social elements
    has_hashtags = "#" in text_strip
    has_many_emojis_or_excl = len(re.findall(r"[!?!]", text_strip)) >= 3
    is_short = len(text_strip) < 200
    
    if has_hashtags or has_many_emojis_or_excl or is_short:
        return SourceType.SOCIAL_POST
        
    return SourceType.URL

def validate_content_length(text: str, min_len: int, max_len: int) -> bool:
    """Validates if text length falls within the min and max constraints."""
    if not text:
        return False
    length = len(text.strip())
    return min_len <= length <= max_len

