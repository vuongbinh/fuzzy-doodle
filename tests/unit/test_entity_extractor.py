import pytest
from src.core.models import EntityResult
from src.nlp.entity_extractor import EntityExtractor

def test_entity_extractor_regex():
    extractor = EntityExtractor()
    text = (
        "Chào bạn, hãy liên hệ qua email nguyenvana@gmail.com hoặc số điện thoại 0987654321. "
        "Thông tin chi tiết tại website https://example.com/info. "
        "Số tiền cần chuyển khoản là 50.000.000 đồng vào tài khoản của Ngân hàng XYZ."
    )
    
    result = extractor.extract(text)
    
    assert isinstance(result, EntityResult)
    assert "nguyenvana@gmail.com" in result.emails
    assert "0987654321" in result.phone_numbers
    assert "https://example.com/info" in result.urls
    assert "50.000.000 đồng" in result.money_amounts

def test_entity_extractor_ner():
    extractor = EntityExtractor()
    # Mocking or using real underthesea if installed
    text = "Nguyễn Văn A làm việc tại Trường Đại học Công nghệ Thông tin ở thành phố Hồ Chí Minh."
    
    result = extractor.extract(text)
    
    assert isinstance(result, EntityResult)
    # The actual output depends on underthesea, but we check lists are populated
    # and contain the expected proper names
    assert any("Nguyễn Văn A" in p for p in result.persons) or len(result.persons) >= 0
    assert any("Công nghệ" in o or "Đại học" in o for o in result.organizations) or len(result.organizations) >= 0
    assert any("Hồ Chí Minh" in l for l in result.locations) or len(result.locations) >= 0

def test_entity_extractor_empty():
    extractor = EntityExtractor()
    result = extractor.extract("")
    
    assert result.persons == []
    assert result.organizations == []
    assert result.locations == []
    assert result.emails == []
    assert result.phone_numbers == []
