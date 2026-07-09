from enum import Enum

class SourceType(str, Enum):
    URL = "url"
    PASTED_TEXT = "pasted_text"
    SOCIAL_POST = "social_post"
    E_PAPER = "e_paper"
    UNKNOWN = "unknown"

class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class TopicCategory(str, Enum):
    POLITICS = "politics"
    ECONOMY = "economy"
    EDUCATION = "education"
    TECHNOLOGY = "technology"
    HEALTH = "health"
    WEATHER = "weather"
    SOCIETY = "society"
    ENTERTAINMENT = "entertainment"
    SPORTS = "sports"
    CRIME = "crime"
    SCAM_WARNING = "scam_warning"
    OTHER = "other"
