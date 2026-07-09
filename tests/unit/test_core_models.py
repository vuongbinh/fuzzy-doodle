import pytest
from datetime import datetime
from src.core.enums import SourceType, RiskLevel, TopicCategory
from src.core.models import (
    ContentItem,
    SummaryResult,
    EntityResult,
    RiskSignal,
    RiskResult,
    HeadlineCheckResult,
    AnalysisResult,
    StoryCluster,
    RankedStory,
    RiskAlert,
    Digest,
)

def test_enums():
    # SourceType
    assert SourceType.URL == "url"
    assert SourceType.PASTED_TEXT == "pasted_text"
    assert SourceType.SOCIAL_POST == "social_post"
    assert SourceType.E_PAPER == "e_paper"
    assert SourceType.UNKNOWN == "unknown"

    # RiskLevel
    assert RiskLevel.LOW == "low"
    assert RiskLevel.MEDIUM == "medium"
    assert RiskLevel.HIGH == "high"

    # TopicCategory
    assert TopicCategory.POLITICS == "politics"
    assert TopicCategory.SCAM_WARNING == "scam_warning"
    assert TopicCategory.OTHER == "other"

def test_content_item():
    now = datetime.now()
    item = ContentItem(
        id="test-id",
        source_type=SourceType.URL,
        raw_text="raw text here",
        clean_text="clean text here",
        submitted_at=now,
        source_url="https://example.com",
        title="Title",
        language="vi"
    )
    assert item.id == "test-id"
    assert item.source_type == SourceType.URL
    assert item.raw_text == "raw text here"
    assert item.clean_text == "clean text here"
    assert item.submitted_at == now
    assert item.source_url == "https://example.com"
    assert item.title == "Title"
    assert item.language == "vi"

    # Test default values
    item_default = ContentItem(
        id="test-id-2",
        source_type=SourceType.PASTED_TEXT,
        raw_text="pasted",
        clean_text="pasted",
        submitted_at=now
    )
    assert item_default.source_url is None
    assert item_default.title is None
    assert item_default.language == "vi"

    # Test immutability (frozen=True)
    with pytest.raises(AttributeError):
        item_default.language = "en"

def test_summary_result():
    summary = SummaryResult(
        one_sentence="One sentence summary.",
        key_points=["Point 1", "Point 2"],
        detailed_summary="Detailed summary here."
    )
    assert summary.one_sentence == "One sentence summary."
    assert summary.key_points == ["Point 1", "Point 2"]
    assert summary.detailed_summary == "Detailed summary here."

    summary_default = SummaryResult(
        one_sentence="One sentence.",
        key_points=[]
    )
    assert summary_default.detailed_summary is None

def test_entity_result():
    entities = EntityResult(
        persons=["Anh"],
        organizations=["UIT"],
        locations=["HCMC"]
    )
    assert entities.persons == ["Anh"]
    assert entities.organizations == ["UIT"]
    assert entities.locations == ["HCMC"]
    assert entities.dates == []
    assert entities.times == []

def test_risk_result():
    signal = RiskSignal(
        signal_type="urgent_action",
        evidence_text="xác minh ngay",
        description="Urgent call to action detected"
    )
    result = RiskResult(
        risk_type="scam",
        risk_level=RiskLevel.HIGH,
        confidence=0.9,
        signals=[signal],
        user_advice="Be careful"
    )
    assert result.risk_type == "scam"
    assert result.risk_level == RiskLevel.HIGH
    assert result.confidence == 0.9
    assert len(result.signals) == 1
    assert result.signals[0].signal_type == "urgent_action"
    assert result.user_advice == "Be careful"

def test_headline_consistency():
    headline = HeadlineCheckResult(
        is_consistent=False,
        divergence_score=0.8,
        explanation="Exaggerated headline"
    )
    assert not headline.is_consistent
    assert headline.divergence_score == 0.8
    assert headline.explanation == "Exaggerated headline"

def test_analysis_result():
    now = datetime.now()
    summary = SummaryResult(one_sentence="One.", key_points=[])
    entities = EntityResult()
    scam_risk = RiskResult(risk_type="scam", risk_level=RiskLevel.LOW, confidence=0.1)
    misinfo_risk = RiskResult(risk_type="misinfo", risk_level=RiskLevel.LOW, confidence=0.1)
    
    result = AnalysisResult(
        content_id="item-1",
        summary=summary,
        topic=TopicCategory.TECHNOLOGY,
        entities=entities,
        scam_risk=scam_risk,
        misinfo_risk=misinfo_risk
    )
    assert result.content_id == "item-1"
    assert result.summary == summary
    assert result.topic == TopicCategory.TECHNOLOGY
    assert result.scam_risk == scam_risk
    assert result.misinfo_risk == misinfo_risk
    assert result.headline_consistency is None

def test_digest_and_clusters():
    cluster = StoryCluster(
        cluster_id="cluster-1",
        title="Cluster title",
        content_ids=["item-1"],
        similarity_score=0.8
    )
    ranked = RankedStory(
        content_id="item-1",
        rank=1,
        topic=TopicCategory.TECHNOLOGY,
        summary="Summary text"
    )
    alert = RiskAlert(
        content_id="item-1",
        risk_type="scam",
        risk_level=RiskLevel.HIGH,
        top_signal="urgent_action"
    )
    digest = Digest(
        digest_id="digest-1",
        created_at=datetime.now(),
        top_stories=[ranked],
        risk_alerts=[alert],
        story_clusters=[cluster],
        suggested_reading_order=["item-1"],
        entity_summary={"persons": ["Anh"]}
    )
    assert len(digest.top_stories) == 1
    assert digest.top_stories[0].content_id == "item-1"
    assert digest.risk_alerts[0].risk_level == RiskLevel.HIGH
    assert digest.story_clusters[0].cluster_id == "cluster-1"
    assert digest.entity_summary == {"persons": ["Anh"]}
