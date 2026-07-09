import uuid
import json
import socket
import ipaddress
from urllib.parse import urlparse
import trafilatura
from datetime import datetime
from src.core.enums import SourceType
from src.core.models import ContentItem
from src.data.preprocess import (
    preprocess_text,
    detect_content_type,
)
from src.utils.config import load_config

class ContentExtractor:
    """Extracts and normalizes ContentItem objects from raw text inputs and URL sources."""

    def __init__(self) -> None:
        try:
            self.config = load_config()
            self.default_lang = self.config.get("default_language", "vi")
            extraction_cfg = self.config.get("extraction", {})
            self.min_len = extraction_cfg.get("min_content_length", 50)
            self.max_len = extraction_cfg.get("max_content_length", 50000)
            self.timeout = extraction_cfg.get("timeout_seconds", 15)
        except Exception:
            # Fallbacks if config loading fails
            self.default_lang = "vi"
            self.min_len = 50
            self.max_len = 50000
            self.timeout = 15

    def _is_safe_url(self, url: str) -> bool:
        """Validates that a URL is safe to fetch (prevents SSRF targeting internal network addresses)."""
        try:
            parsed = urlparse(url)
            if not parsed.scheme or parsed.scheme not in ("http", "https"):
                return False
            hostname = parsed.hostname
            if not hostname:
                return False
            
            # Resolve hostname to check its IP address
            ip = socket.gethostbyname(hostname)
            ip_obj = ipaddress.ip_address(ip)
            
            # Reject loopback, private IP subnets, and link-local addresses
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                return False
            return True
        except Exception:
            return False

    def extract_from_text(self, text: str | None, source_hint: SourceType = SourceType.PASTED_TEXT) -> ContentItem:
        """Processes raw pasted text or post text, cleaning and creating a ContentItem."""
        submitted_at = datetime.now()
        item_id = str(uuid.uuid4())
        
        if not isinstance(text, str) or not text.strip():
            return ContentItem(
                id=item_id,
                source_type=SourceType.UNKNOWN,
                raw_text="" if text is None else str(text),
                clean_text="",
                submitted_at=submitted_at,
                language=self.default_lang
            )
            
        # Clean and preprocess text
        clean = preprocess_text(
            text,
            lowercase=True,
            remove_punctuation=True,
            use_vietnamese_segmentation=True
        )
        
        # Check source constraints
        detected = detect_content_type(text)
        src_type = detected if source_hint in (SourceType.PASTED_TEXT, SourceType.UNKNOWN) else source_hint
        
        # Try to infer title
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        title = lines[0] if lines else None
        if title and len(title) > 100:
            title = title[:97] + "..."
            
        return ContentItem(
            id=item_id,
            source_type=src_type,
            raw_text=text,
            clean_text=clean,
            submitted_at=submitted_at,
            title=title,
            language=self.default_lang
        )

    def extract_from_url(self, url: str | None) -> ContentItem:
        """Fetches and extracts clean article content and metadata from a URL."""
        submitted_at = datetime.now()
        item_id = str(uuid.uuid4())
        
        if not isinstance(url, str) or not url.strip():
            return ContentItem(
                id=item_id,
                source_type=SourceType.UNKNOWN,
                raw_text="",
                clean_text="",
                submitted_at=submitted_at,
                language=self.default_lang
            )
            
        # SSRF Protection validation
        if not self._is_safe_url(url):
            return ContentItem(
                id=item_id,
                source_type=SourceType.UNKNOWN,
                raw_text="",
                clean_text="",
                submitted_at=submitted_at,
                source_url=url,
                language=self.default_lang
            )
        try:
            # Download webpage content with configured timeout in trafilatura config
            import trafilatura.settings
            t_config = trafilatura.settings.use_config()
            if t_config is not None:
                t_config.set('DEFAULT', 'TIMEOUT', str(self.timeout))
            downloaded = trafilatura.fetch_url(url, config=t_config)
            if downloaded is None:
                # Fetch failed
                return ContentItem(
                    id=item_id,
                    source_type=SourceType.UNKNOWN,
                    raw_text="",
                    clean_text="",
                    submitted_at=submitted_at,
                    source_url=url,
                    language=self.default_lang
                )
                
            # Extract content with metadata in JSON format
            extracted_json = trafilatura.extract(
                downloaded,
                output_format="json",
                with_metadata=True
            )
            
            if not extracted_json:
                # Extraction yielded no result
                return ContentItem(
                    id=item_id,
                    source_type=SourceType.UNKNOWN,
                    raw_text="",
                    clean_text="",
                    submitted_at=submitted_at,
                    source_url=url,
                    language=self.default_lang
                )
                
            # Parse the extracted JSON metadata
            data = json.loads(extracted_json)
            raw_text = data.get("text", "") or ""
            title = data.get("title")
            
            # Clean and preprocess text
            clean = preprocess_text(
                raw_text,
                lowercase=True,
                remove_punctuation=True,
                use_vietnamese_segmentation=True
            )
            
            return ContentItem(
                id=item_id,
                source_type=SourceType.URL,
                raw_text=raw_text,
                clean_text=clean,
                submitted_at=submitted_at,
                source_url=url,
                title=title,
                language=self.default_lang
            )
            
        except Exception:
            # Fallback on extraction exception
            return ContentItem(
                id=item_id,
                source_type=SourceType.UNKNOWN,
                raw_text="",
                clean_text="",
                submitted_at=submitted_at,
                source_url=url,
                language=self.default_lang
            )

    def extract_batch(self, inputs: list[dict]) -> list[ContentItem]:
        """Accepts a list of dictionaries with content information and processes them in batch.

        Each dict should be in the format:
        {"content_type": SourceType, "content": str}
        """
        results = []
        for inp in inputs:
            content_type = inp.get("content_type", SourceType.PASTED_TEXT)
            content = inp.get("content", "")
            
            if content_type == SourceType.URL:
                results.append(self.extract_from_url(content))
            else:
                results.append(self.extract_from_text(content, content_type))
            
        return results
