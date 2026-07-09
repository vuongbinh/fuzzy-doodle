import pytest
from src.core.models import HeadlineCheckResult
from src.nlp.headline_checker import HeadlineChecker

def test_headline_checker_consistent():
    checker = HeadlineChecker()
    title = "Bộ Giáo dục ban hành hướng dẫn tuyển sinh đại học mới"
    body = (
        "Bộ Giáo dục và Đào tạo vừa chính thức ban hành hướng dẫn tuyển sinh đại học cho năm học mới. "
        "Các trường đại học được yêu cầu công bố đề án trước ngày 15/6."
    )
    
    result = checker.check(title, body)
    
    assert isinstance(result, HeadlineCheckResult)
    assert result.is_consistent is True
    assert result.divergence_score < 0.5

def test_headline_checker_inconsistent():
    checker = HeadlineChecker()
    # Headline talks about a gold price crash, but body is about school enrollment
    title = "Giá vàng thế giới bất ngờ lao dốc chạm đáy lịch sử hôm nay"
    body = (
        "Bộ Giáo dục và Đào tạo vừa chính thức ban hành hướng dẫn tuyển sinh đại học cho năm học mới. "
        "Các trường đại học được yêu cầu công bố đề án trước ngày 15/6."
    )
    
    result = checker.check(title, body)
    
    assert isinstance(result, HeadlineCheckResult)
    assert result.is_consistent is False
    assert result.divergence_score >= 0.5
    assert "không nhất quán" in result.explanation.lower()

def test_headline_checker_empty():
    checker = HeadlineChecker()
    
    # Missing title
    res_no_title = checker.check("", "Nội dung bài viết")
    assert res_no_title.is_consistent is True
    assert res_no_title.divergence_score == 0.0
