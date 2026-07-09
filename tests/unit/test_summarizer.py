import pytest
from src.core.models import SummaryResult
from src.nlp.summarizer import TextRankSummarizer

def test_textrank_summarizer_success():
    summarizer = TextRankSummarizer()
    text = (
        "Bộ Giáo dục và Đào tạo vừa ban hành hướng dẫn tuyển sinh đại học năm học mới. "
        "Theo đó, các trường đại học cần công bố đề án tuyển sinh trước ngày 15/6. "
        "Thí sinh sẽ đăng ký xét tuyển trực tuyến trên hệ thống chung của Bộ để tham gia xét tuyển. "
        "Đây là một cải tiến quan trọng giúp giảm bớt thủ tục hành chính phức tạp. "
        "Hệ thống sẽ mở cổng đăng ký từ đầu tháng 7 và đóng lại vào cuối tháng."
    )
    
    result = summarizer.summarize(text, max_key_points=3)
    
    assert isinstance(result, SummaryResult)
    assert result.one_sentence != ""
    assert len(result.key_points) > 0
    assert len(result.key_points) <= 3
    # Check that all sentences in key_points and one_sentence are substrings of original text
    assert result.one_sentence in text
    for kp in result.key_points:
        assert kp in text

def test_textrank_summarizer_edge_cases():
    summarizer = TextRankSummarizer()
    
    # Empty text
    res_empty = summarizer.summarize("")
    assert res_empty.one_sentence == ""
    assert res_empty.key_points == []
    
    # Very short text / Single sentence
    short_text = "Học sinh đi học."
    res_short = summarizer.summarize(short_text)
    assert res_short.one_sentence == "Học sinh đi học."
    assert res_short.key_points == ["Học sinh đi học."]
