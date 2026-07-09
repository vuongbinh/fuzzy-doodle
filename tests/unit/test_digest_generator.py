import pytest
from datetime import datetime
from src.core.enums import RiskLevel, TopicCategory
from src.core.models import (
    AnalysisResult,
    SummaryResult,
    EntityResult,
    RiskResult,
    StoryCluster,
    Digest,
)
from src.nlp.digest_generator import DigestGenerator

def test_digest_generator():
    generator = DigestGenerator()
    
    # Setup mock analysis results
    r1 = AnalysisResult(
        content_id="item-1",
        summary=SummaryResult(one_sentence="Tóm tắt 1.", key_points=["Point 1"]),
        topic=TopicCategory.TECHNOLOGY,
        entities=EntityResult(persons=["Nguyễn Văn A"], organizations=["UIT"]),
        scam_risk=RiskResult(risk_type="scam", risk_level=RiskLevel.HIGH, confidence=0.9, signals=[]),
        misinfo_risk=RiskResult(risk_type="misinfo", risk_level=RiskLevel.LOW, confidence=0.1, signals=[])
    )
    r2 = AnalysisResult(
        content_id="item-2",
        summary=SummaryResult(one_sentence="Tóm tắt 2.", key_points=["Point 2"]),
        topic=TopicCategory.WEATHER,
        entities=EntityResult(locations=["Hà Nội"]),
        scam_risk=RiskResult(risk_type="scam", risk_level=RiskLevel.LOW, confidence=0.1, signals=[]),
        misinfo_risk=RiskResult(risk_type="misinfo", risk_level=RiskLevel.LOW, confidence=0.2, signals=[])
    )
    
    clusters = [
        StoryCluster(cluster_id="c-1", title="Tin tức công nghệ", content_ids=["item-1"], similarity_score=1.0),
        StoryCluster(cluster_id="c-2", title="Thời tiết bão lũ", content_ids=["item-2"], similarity_score=1.0)
    ]
    
    digest = generator.generate([r1, r2], clusters)
    
    assert isinstance(digest, Digest)
    assert digest.digest_id is not None
    assert len(digest.top_stories) == 2
    assert len(digest.risk_alerts) == 1
    assert digest.risk_alerts[0].content_id == "item-1"
    assert digest.risk_alerts[0].risk_level == RiskLevel.HIGH
    
    # Aggregated entities checks
    assert "Nguyễn Văn A" in digest.entity_summary["persons"]
    assert "UIT" in digest.entity_summary["organizations"]
    assert "Hà Nội" in digest.entity_summary["locations"]
    
    # Reading order suggested
    assert "item-1" in digest.suggested_reading_order
    assert "item-2" in digest.suggested_reading_order
