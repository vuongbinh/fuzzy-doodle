from src.data.preprocess import (
    clean_html,
    normalize_social_post,
    detect_content_type,
    validate_content_length,
    preprocess_text,
)
from src.core.enums import SourceType

def test_clean_html():
    raw_html = "<p>Hello <b>World</b> &amp; Python!</p>"
    assert clean_html(raw_html) == "Hello World & Python!"
    assert clean_html("") == ""

def test_normalize_social_post():
    raw_post = "  Hello #world!!! Check out https://example.com/xyz   "
    normalized = normalize_social_post(raw_post)
    # Norm spaces and keep basic elements
    assert "Hello #world!!! Check out https://example.com/xyz" in normalized
    assert normalize_social_post("") == ""

def test_detect_content_type():
    # Looks like social post if short, contains hashtags/URLs or has no clear structure
    post_text = "Cảnh giác chiêu trò lừa đảo qua mạng!!! #scam #warning http://lừa-đảo.vn"
    assert detect_content_type(post_text) == SourceType.SOCIAL_POST

    # Looks like article if longer, has multiple sentences, structured paragraphs
    article_text = (
        "Bộ Giáo dục và Đào tạo vừa ban hành hướng dẫn tuyển sinh đại học năm học mới. "
        "Theo đó, các trường đại học cần công bố đề án tuyển sinh trước ngày 15/6. "
        "Thí sinh sẽ đăng ký xét tuyển trực tuyến trên hệ thống chung của Bộ."
    )
    assert detect_content_type(article_text) == SourceType.URL

def test_validate_content_length():
    text = "Hello World"
    # min_len=5, max_len=20
    assert validate_content_length(text, 5, 20) is True
    # Too short
    assert validate_content_length(text, 20, 50) is False
    # Too long
    assert validate_content_length(text, 2, 5) is False

def test_existing_preprocess_preserved():
    # Punctuation and lowercase preserved
    assert preprocess_text("Hello, WORLD!", lowercase=True, remove_punctuation=True) == "hello world"
