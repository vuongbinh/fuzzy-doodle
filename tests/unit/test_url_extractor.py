from datetime import datetime
from unittest.mock import patch
from src.core.enums import SourceType
from src.extraction.extractor import ContentExtractor

@patch("src.extraction.extractor.trafilatura.fetch_url")
@patch("src.extraction.extractor.trafilatura.extract")
def test_extract_from_url_success(mock_extract, mock_fetch):
    mock_fetch.return_value = "<html>Mock HTML</html>"
    # mock_extract returns JSON string when called with output_format="json"
    mock_extract.return_value = '{"text": "Nội dung bài viết về giáo dục tuyển sinh đại học.", "title": "Tiêu đề bài viết", "date": "2026-07-09"}'
    
    extractor = ContentExtractor()
    item = extractor.extract_from_url("https://example.com/edu-article")
    
    assert item.source_type == SourceType.URL
    assert item.source_url == "https://example.com/edu-article"
    assert item.title == "Tiêu đề bài viết"
    assert "giáo_dục" in item.clean_text
    assert item.language == "vi"
    assert isinstance(item.submitted_at, datetime)
    
    mock_fetch.assert_called_once()
    assert mock_fetch.call_args[0][0] == "https://example.com/edu-article"
    mock_extract.assert_called_once()

@patch("src.extraction.extractor.trafilatura.fetch_url")
@patch("src.extraction.extractor.trafilatura.extract")
def test_extract_from_url_failure(mock_extract, mock_fetch):
    mock_fetch.return_value = None  # Fetch failed
    
    extractor = ContentExtractor()
    # Should not raise exception, but return item with UNKNOWN or default status and clean_text error explanation
    item = extractor.extract_from_url("https://example.com/fail")
    
    assert item.source_type == SourceType.UNKNOWN
    assert item.clean_text == ""
    assert item.title is None
    
    mock_fetch.assert_called_once()
    assert mock_fetch.call_args[0][0] == "https://example.com/fail"
    mock_extract.assert_not_called()
