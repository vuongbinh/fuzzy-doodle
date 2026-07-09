import uuid
from datetime import datetime
from src.core.enums import RiskLevel, TopicCategory
from src.core.models import (
    AnalysisResult,
    StoryCluster,
    RankedStory,
    RiskAlert,
    Digest,
)

class DigestGenerator:
    """Aggregates multiple AnalysisResult objects and StoryCluster groups into a prioritized morning digest."""

    def __init__(self) -> None:
        pass

    def generate(self, results: list[AnalysisResult], clusters: list[StoryCluster]) -> Digest:
        """Compiles analysis results and story clusters into a single Digest object."""
        digest_id = str(uuid.uuid4())
        created_at = datetime.now()

        # 1. Compile Risk Alerts (from Medium and High risk findings)
        risk_alerts = []
        for res in results:
            # Check Scam risk
            if res.scam_risk.risk_level in (RiskLevel.HIGH, RiskLevel.MEDIUM):
                top_sig = res.scam_risk.signals[0].signal_type if res.scam_risk.signals else "general_scam"
                risk_alerts.append(RiskAlert(
                    content_id=res.content_id,
                    risk_type="scam",
                    risk_level=res.scam_risk.risk_level,
                    top_signal=top_sig
                ))
            # Check Misinfo risk
            elif res.misinfo_risk.risk_level in (RiskLevel.HIGH, RiskLevel.MEDIUM):
                top_sig = res.misinfo_risk.signals[0].signal_type if res.misinfo_risk.signals else "general_misinfo"
                risk_alerts.append(RiskAlert(
                    content_id=res.content_id,
                    risk_type="misinformation",
                    risk_level=res.misinfo_risk.risk_level,
                    top_signal=top_sig
                ))

        # 2. Rank Stories by Importance
        # Priority formula: (High Risk = 3 points, Medium Risk = 1 point)
        # + Priority Topics (Politics, Economy, Technology = 2 points)
        scored_results = []
        for res in results:
            risk_score = 0
            if res.scam_risk.risk_level == RiskLevel.HIGH or res.misinfo_risk.risk_level == RiskLevel.HIGH:
                risk_score = 3
            elif res.scam_risk.risk_level == RiskLevel.MEDIUM or res.misinfo_risk.risk_level == RiskLevel.MEDIUM:
                risk_score = 1
                
            topic_score = 0
            if res.topic in (TopicCategory.POLITICS, TopicCategory.ECONOMY, TopicCategory.TECHNOLOGY):
                topic_score = 2
                
            total_score = risk_score + topic_score
            scored_results.append((res, total_score))

        # Sort descending by score
        scored_results.sort(key=lambda x: x[1], reverse=True)

        top_stories = []
        for rank, (res, _) in enumerate(scored_results):
            top_stories.append(RankedStory(
                content_id=res.content_id,
                rank=rank + 1,
                topic=res.topic,
                summary=res.summary.one_sentence
            ))

        # 3. Suggested Reading Order (ranked IDs)
        suggested_reading_order = [story.content_id for story in top_stories]

        # 4. Aggregate Unique Entities Across All Items
        aggregated_persons = set()
        aggregated_organizations = set()
        aggregated_locations = set()

        for res in results:
            aggregated_persons.update(res.entities.persons)
            aggregated_organizations.update(res.entities.organizations)
            aggregated_locations.update(res.entities.locations)

        entity_summary = {
            "persons": sorted(list(aggregated_persons)),
            "organizations": sorted(list(aggregated_organizations)),
            "locations": sorted(list(aggregated_locations))
        }

        return Digest(
            digest_id=digest_id,
            created_at=created_at,
            top_stories=top_stories,
            risk_alerts=risk_alerts,
            story_clusters=clusters,
            suggested_reading_order=suggested_reading_order,
            entity_summary=entity_summary
        )
