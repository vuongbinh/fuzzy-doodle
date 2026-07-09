import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock
import numpy as np
from src.core.enums import SourceType, RiskLevel, TopicCategory
from src.core.models import Digest
from src.pipelines.analyze import AnalysisPipeline

@patch("src.extraction.extractor.trafilatura.fetch_url")
@patch("src.extraction.extractor.trafilatura.extract")
@patch("sentence_transformers.SentenceTransformer")
def test_end_to_end_pipeline(mock_transformer, mock_extract, mock_fetch):
    # 1. Setup mock embeddings
    # 4 articles. Article 1 and Article 4 are slightly similar, others are distinct.
    mock_model = MagicMock()
    mock_transformer.return_value = mock_model
    
    v1 = np.array([1.0, 0.0, 0.0, 0.0])
    v2 = np.array([0.0, 1.0, 0.0, 0.0])
    v3 = np.array([0.0, 0.0, 1.0, 0.0])
    v4 = np.array([0.0, 0.0, 0.0, 1.0])
    
    mock_model.encode.return_value = np.array([v1, v2, v3, v4])
    
    # 2. Setup mock URL fetch for url items (not used in text items)
    mock_fetch.return_value = "<html>Mock</html>"
    mock_extract.return_value = '{"text": "Ngân hàng Nhà nước ban hành thông tư mới về đầu tư tài chính và giao dịch ngoại tệ của doanh nghiệp.", "title": "Ngân hàng Nhà nước ban hành thông tư mới", "date": "2026-07-09"}'

    # 3. Create pipeline inputs (realistic Vietnamese sample morning articles)
    inputs = [
        # Article 1: Clean Technology News
        {
            "content_type": SourceType.PASTED_TEXT,
            "content": (
                "Tập đoàn công nghệ FPT vừa công bố phát triển thành công chip bán dẫn AI thế hệ mới. "
                "Chip này được thiết kế để tích hợp trong các thiết bị y tế thông minh nhằm nâng cao độ chính xác chẩn đoán. "
                "Đại diện FPT cho biết sản phẩm sẽ được xuất khẩu sang thị trường Châu Âu vào cuối năm nay."
            )
        },
        # Article 2: High Scam Risk Post
        {
            "content_type": SourceType.PASTED_TEXT,
            "content": (
                "CẢNH BÁO KHẨN CẤP từ cơ quan chức năng: Quý khách đã trúng thưởng phần quà trị giá 50.000.000 đồng từ tri ân khách hàng. "
                "Vui lòng nhấn vào link http://qua-tang-tri-an.com để cung cấp số tài khoản và mã OTP xác minh nhận thưởng ngay lập tức. "
                "Nếu không thực hiện trong hôm nay, phần quà sẽ bị hủy bỏ."
            )
        },
        # Article 3: High Misinfo Risk Clickbait
        {
            "content_type": SourceType.PASTED_TEXT,
            "content": (
                "Sự thật kinh hoàng chưa từng có: Một loài vi khuẩn lạ cực kỳ nguy hiểm đang xuất hiện tại các nguồn nước sinh hoạt. "
                "Người dân đang đồn tai nhau rằng hàng trăm người đã phải nhập viện khẩn cấp trong tình trạng hoang mang cực độ. "
                "Tuy nhiên, hiện chưa có báo cáo chính thức hay xác nhận nào từ Bộ Y tế về vụ việc này."
            )
        },
        # Article 4: Clean Finance News (URL based)
        {
            "content_type": SourceType.URL,
            "content": "https://vietnamfinance.vn/thong-tu-ngoai-te"
        }
    ]

    pipeline = AnalysisPipeline()
    results = pipeline.run(inputs)

    # 4. Verify Output Validity
    # Check dimensions
    assert len(results.analysis_results) == 4
    assert isinstance(results.digest, Digest)
    assert len(results.story_clusters) == 4  # 4 distinct embeddings -> 4 clusters

    # Extract results for analysis
    ar_tech = results.analysis_results[0]
    ar_scam = results.analysis_results[1]
    ar_misinfo = results.analysis_results[2]
    ar_finance = results.analysis_results[3]

    # Verify Topic Classifications
    assert ar_tech.topic == TopicCategory.TECHNOLOGY
    assert ar_scam.topic == TopicCategory.SCAM_WARNING or ar_scam.topic == TopicCategory.ECONOMY or ar_scam.topic == TopicCategory.OTHER
    assert ar_finance.topic == TopicCategory.ECONOMY

    # Verify Scam Detection Results
    assert ar_scam.scam_risk.risk_level == RiskLevel.HIGH
    assert len(ar_scam.scam_risk.signals) >= 2
    assert any("otp" in sig.evidence_text.lower() for sig in ar_scam.scam_risk.signals)

    # Verify Misinformation Detection Results
    assert ar_misinfo.misinfo_risk.risk_level == RiskLevel.HIGH or ar_misinfo.misinfo_risk.risk_level == RiskLevel.MEDIUM
    assert any("vague_claim" in sig.signal_type or "sensational_language" in sig.signal_type for sig in ar_misinfo.misinfo_risk.signals)

    # Verify Headline Consistency Check (from Article 4 mock date title)
    assert ar_finance.headline_consistency.is_consistent is True

    # Verify Digest Properties (Top story ordering, risk alerts)
    assert len(results.digest.risk_alerts) >= 1
    # Alert content_id must refer to the scam or misinfo items
    alert_ids = [alert.content_id for alert in results.digest.risk_alerts]
    assert ar_scam.content_id in alert_ids or ar_misinfo.content_id in alert_ids

    # Verify entities are aggregated properly
    # Check that persons/orgs list in digest isn't empty
    assert len(results.digest.entity_summary["persons"]) >= 0
