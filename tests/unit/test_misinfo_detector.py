import pytest
from src.core.enums import RiskLevel
from src.core.models import RiskResult, RiskSignal
from src.nlp.misinfo_detector import MisinfoDetector

def test_misinfo_detector_high_risk():
    detector = MisinfoDetector()
    text = (
        "Sự thật kinh hoàng: Một loài sinh vật lạ cực kỳ nguy hiểm đang tàn phá hoa màu. "
        "Người dân đồn tai nhau rằng đây là điềm báo của thiên tai chưa từng có. "
        "Không ai rõ nguồn gốc thực sự của nó đến từ đâu."
    )
    title = "Sự thật kinh hoàng chưa từng có về loài sinh vật lạ!!!"
    
    result = detector.detect(text, title)
    
    assert isinstance(result, RiskResult)
    assert result.risk_level == RiskLevel.HIGH
    assert len(result.signals) >= 2
    # Check that sensational language was flagged
    assert any("kinh hoàng" in sig.evidence_text.lower() or "cực kỳ" in sig.evidence_text.lower() for sig in result.signals)
    # Check that clickbait title was flagged
    assert any("clickbait" in sig.signal_type for sig in result.signals)

def test_misinfo_detector_low_risk():
    detector = MisinfoDetector()
    text = (
        "Theo thông tin từ Bộ Y tế, số ca mắc sốt xuất huyết trong tuần qua đã giảm 15%. "
        "Các bệnh viện trên địa bàn thành phố đang chủ động triển khai phun thuốc diệt muỗi."
    )
    title = "Số ca mắc sốt xuất huyết giảm mạnh trong tuần qua"
    
    result = detector.detect(text, title)
    
    assert isinstance(result, RiskResult)
    assert result.risk_level == RiskLevel.LOW
    assert len(result.signals) == 0

def test_misinfo_detector_empty():
    detector = MisinfoDetector()
    result = detector.detect("")
    
    assert result.risk_level == RiskLevel.LOW
    assert result.signals == []
