from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from src.core.enums import SourceType, RiskLevel, TopicCategory

@dataclass(frozen=True)
class ContentItem:
    id: str
    source_type: SourceType
    raw_text: str
    clean_text: str
    submitted_at: datetime
    source_url: str | None = None
    title: str | None = None
    language: str = "vi"

@dataclass(frozen=True)
class SummaryResult:
    one_sentence: str
    key_points: list[str]
    detailed_summary: str | None = None

@dataclass(frozen=True)
class EntityResult:
    persons: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    times: list[str] = field(default_factory=list)
    money_amounts: list[str] = field(default_factory=list)
    phone_numbers: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    bank_names: list[str] = field(default_factory=list)
    government_agencies: list[str] = field(default_factory=list)

@dataclass(frozen=True)
class RiskSignal:
    signal_type: str
    evidence_text: str
    description: str

@dataclass(frozen=True)
class RiskResult:
    risk_type: str             # "scam" or "misinformation"
    risk_level: RiskLevel
    confidence: float
    signals: list[RiskSignal] = field(default_factory=list)
    user_advice: str = ""

@dataclass(frozen=True)
class HeadlineCheckResult:
    is_consistent: bool
    divergence_score: float      # 0.0 (consistent) to 1.0 (contradictory)
    explanation: str

@dataclass(frozen=True)
class AnalysisResult:
    content_id: str
    summary: SummaryResult
    topic: TopicCategory
    entities: EntityResult
    scam_risk: RiskResult
    misinfo_risk: RiskResult
    headline_consistency: HeadlineCheckResult | None = None

@dataclass(frozen=True)
class StoryCluster:
    cluster_id: str
    title: str
    content_ids: list[str]
    similarity_score: float

@dataclass(frozen=True)
class RankedStory:
    content_id: str
    rank: int
    topic: TopicCategory
    summary: str

@dataclass(frozen=True)
class RiskAlert:
    content_id: str
    risk_type: str
    risk_level: RiskLevel
    top_signal: str

@dataclass(frozen=True)
class Digest:
    digest_id: str
    created_at: datetime
    top_stories: list[RankedStory]
    risk_alerts: list[RiskAlert]
    story_clusters: list[StoryCluster]
    suggested_reading_order: list[str]
    entity_summary: dict[str, list[str]] = field(default_factory=dict)
