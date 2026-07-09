import pytest
from src.core.enums import RiskLevel
from src.core.models import RiskResult, RiskSignal
from src.nlp.scam_detector import ScamDetector

def test_scam_detector_high_risk():
    detector = ScamDetector()
    text = (
        "CẢNH BÁO KHẨN CẤP: Tài khoản ngân hàng của quý khách đang bị khóa. "
        "Vui lòng nhấn vào link http://xac-minh-ngan-hang.com để xác minh ngay lập tức. "
        "Nếu không xác minh trong vòng 24 giờ, toàn bộ số dư sẽ bị phong tỏa."
    )
    
    result = detector.detect(text)
    
    assert isinstance(result, RiskResult)
    assert result.risk_level == RiskLevel.HIGH
    assert len(result.signals) >= 2
    # Ensure evidence captures the exact phrase
    assert any("khóa" in sig.evidence_text.lower() for sig in result.signals)
    assert any("xác minh" in sig.evidence_text.lower() for sig in result.signals)

def test_scam_detector_low_risk():
    detector = ScamDetector()
    text = "Hôm nay thời tiết rất đẹp, thích hợp cho việc đi dã ngoại cùng gia đình và bạn bè."
    
    result = detector.detect(text)
    
    assert isinstance(result, RiskResult)
    assert result.risk_level == RiskLevel.LOW
    assert len(result.signals) == 0

def test_scam_detector_empty():
    detector = ScamDetector()
    result = detector.detect("")
    
    assert result.risk_level == RiskLevel.LOW
    assert result.signals == []
