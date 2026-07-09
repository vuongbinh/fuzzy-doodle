import pytest
from datetime import datetime
from src.core.enums import SourceType
from src.extraction.extractor import ContentExtractor

def test_extract_from_text_article():
    extractor = ContentExtractor()
    article_text = (
        "Bộ Giáo dục và Đào tạo vừa ban hành hướng dẫn tuyển sinh đại học năm học mới. "
        "Theo đó, các trường đại học cần công bố đề án tuyển sinh trước ngày 15/6. "
        "Thí sinh sẽ đăng ký xét tuyển trực tuyến trên hệ thống chung của Bộ."
    )
    
    item = extractor.extract_from_text(article_text, SourceType.PASTED_TEXT)
    
    assert item.id is not None
    assert len(item.id) > 0
    assert item.source_type == SourceType.URL  # Detects it looks like an article (URL type)
    assert item.raw_text == article_text
    # "tuyển sinh" -> "tuyển_sinh", "đại học" -> "đại_học" due to word segmentation
    assert "tuyển_sinh" in item.clean_text
    assert "đại_học" in item.clean_text
    assert item.language == "vi"
    assert isinstance(item.submitted_at, datetime)

def test_extract_from_text_social():
    extractor = ContentExtractor()
    post_text = "Cảnh giác chiêu trò lừa đảo qua mạng!!! #scam #warning"
    
    item = extractor.extract_from_text(post_text, SourceType.SOCIAL_POST)
    
    assert item.source_type == SourceType.SOCIAL_POST
    assert item.raw_text == post_text
    # "lừa đảo" -> "lừa_đảo" due to word segmentation
    assert "lừa_đảo" in item.clean_text

def test_extract_from_text_edge_cases():
    extractor = ContentExtractor()
    
    # Empty text
    item_empty = extractor.extract_from_text("", SourceType.PASTED_TEXT)
    assert item_empty.clean_text == ""
    assert item_empty.source_type == SourceType.UNKNOWN
    
    # Very short text (< 50 chars)
    item_short = extractor.extract_from_text("Hello World", SourceType.PASTED_TEXT)
    assert item_short.clean_text == "hello world"
    assert item_short.source_type == SourceType.SOCIAL_POST  # short length defaults to social/post
    
    # Non-string input
    item_non_str = extractor.extract_from_text(None, SourceType.PASTED_TEXT)
    assert item_non_str.clean_text == ""

def test_extract_batch():
    extractor = ContentExtractor()
    # Ensure the first item is >= 200 characters to be detected as URL (article)
    long_article = (
        "Bộ Giáo dục và Đào tạo vừa ban hành hướng dẫn tuyển sinh đại học năm học mới. "
        "Theo đó, các trường đại học cần công bố đề án tuyển sinh trước ngày 15/6. "
        "Thí sinh sẽ đăng ký xét tuyển trực tuyến trên hệ thống chung của Bộ để tham gia xét tuyển."
    )
    inputs = [
        {"content_type": SourceType.PASTED_TEXT, "content": long_article},
        {"content_type": SourceType.SOCIAL_POST, "content": "Tin ngắn #scam #lừa_đảo"}
    ]
    
    items = extractor.extract_batch(inputs)
    assert len(items) == 2
    assert items[0].source_type == SourceType.URL
    assert items[1].source_type == SourceType.SOCIAL_POST

