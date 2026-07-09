from dataclasses import dataclass
from datetime import datetime
from src.core.enums import SourceType, RiskLevel, TopicCategory
from src.core.models import (
    AnalysisResult,
    SummaryResult,
    EntityResult,
    RiskResult,
    HeadlineCheckResult,
    StoryCluster,
    Digest,
)
from src.extraction.extractor import ContentExtractor
from src.nlp.summarizer import TextRankSummarizer
from src.nlp.entity_extractor import EntityExtractor
from src.nlp.topic_classifier import TopicClassifier
from src.nlp.scam_detector import ScamDetector
from src.nlp.misinfo_detector import MisinfoDetector
from src.nlp.headline_checker import HeadlineChecker
from src.nlp.similarity_grouper import SimilarityGrouper
from src.nlp.digest_generator import DigestGenerator
from src.utils.helpers import setup_logger

logger = setup_logger("analysis_pipeline")

@dataclass(frozen=True)
class PipelineResult:
    """Orchestrated pipeline result payload."""
    analysis_results: list[AnalysisResult]
    story_clusters: list[StoryCluster]
    digest: Digest

class AnalysisPipeline:
    """Orchestrator pipeline managing content extraction, analysis, clustering, and digest generation."""

    def __init__(self) -> None:
        self.extractor = ContentExtractor()
        self.summarizer = TextRankSummarizer()
        self.entity_extractor = EntityExtractor()
        self.topic_classifier = TopicClassifier()
        self.scam_detector = ScamDetector()
        self.misinfo_detector = MisinfoDetector()
        self.headline_checker = HeadlineChecker()
        self.similarity_grouper = SimilarityGrouper()
        self.digest_generator = DigestGenerator()
        
        # Load summarizer configurations
        self.max_key_points = 5
        try:
            from src.utils.config import load_config
            config = load_config()
            self.max_key_points = config.get("summarization", {}).get("max_key_points", 5)
        except Exception:
            pass

    def run(self, inputs: list[dict]) -> PipelineResult:
        """Executes the complete ingestion and analysis workflow for all input items."""
        logger.info(f"Starting pipeline run with {len(inputs)} inputs")
        
        # 1. Content Extraction
        items = self.extractor.extract_batch(inputs)
        
        # 2. Individual NLP Analysis
        analysis_results = []
        for item in items:
            if item.source_type == SourceType.UNKNOWN or not item.clean_text.strip():
                # Process failure placeholder
                logger.warning(f"Skipping analysis for invalid/empty item: {item.id}")
                analysis_results.append(AnalysisResult(
                    content_id=item.id,
                    summary=SummaryResult(one_sentence="", key_points=[]),
                    topic=TopicCategory.OTHER,
                    entities=EntityResult(),
                    scam_risk=RiskResult(risk_type="scam", risk_level=RiskLevel.LOW, confidence=0.0, signals=[]),
                    misinfo_risk=RiskResult(risk_type="misinformation", risk_level=RiskLevel.LOW, confidence=0.0, signals=[]),
                    headline_consistency=HeadlineCheckResult(
                        is_consistent=True, divergence_score=0.0, explanation="Không thể trích xuất nội dung bài viết (Vui lòng sử dụng liên kết bài báo chi tiết hoặc văn bản thô)."
                    )
                ))
                continue

            try:
                logger.info(f"Analyzing item: {item.id}")
                
                # Perform NLP module extraction & predictions
                summary = self.summarizer.summarize(item.raw_text, max_key_points=self.max_key_points)
                entities = self.entity_extractor.extract(item.raw_text)
                topic = self.topic_classifier.classify(item.clean_text)
                scam_risk = self.scam_detector.detect(item.raw_text)
                misinfo_risk = self.misinfo_detector.detect(item.raw_text, item.title)
                headline_consistency = self.headline_checker.check(item.title, item.raw_text)
                
                analysis_results.append(AnalysisResult(
                    content_id=item.id,
                    summary=summary,
                    topic=topic,
                    entities=entities,
                    scam_risk=scam_risk,
                    misinfo_risk=misinfo_risk,
                    headline_consistency=headline_consistency
                ))
            except Exception as e:
                logger.error(f"Error analyzing item {item.id}: {e}")
                # Fallback on exception to ensure pipeline execution continues
                analysis_results.append(AnalysisResult(
                    content_id=item.id,
                    summary=SummaryResult(one_sentence=item.raw_text[:100] + "...", key_points=[]),
                    topic=TopicCategory.OTHER,
                    entities=EntityResult(),
                    scam_risk=RiskResult(risk_type="scam", risk_level=RiskLevel.LOW, confidence=0.0, signals=[]),
                    misinfo_risk=RiskResult(risk_type="misinformation", risk_level=RiskLevel.LOW, confidence=0.0, signals=[]),
                    headline_consistency=HeadlineCheckResult(
                        is_consistent=True, divergence_score=0.0, explanation=f"Lỗi phân tích: {e}"
                    )
                ))

        # 3. Cross-Item Similarity Grouping
        valid_items = [item for item in items if item.source_type != SourceType.UNKNOWN and item.clean_text.strip()]
        try:
            clusters = self.similarity_grouper.group(valid_items)
        except Exception as e:
            logger.error(f"Clustering execution failed: {e}")
            clusters = []

        # 4. Digest Generation
        try:
            digest = self.digest_generator.generate(analysis_results, clusters)
        except Exception as e:
            logger.error(f"Digest generation failed: {e}")
            # Minimal fallback digest
            import uuid
            digest = Digest(
                digest_id=str(uuid.uuid4()),
                created_at=datetime.now(),
                top_stories=[],
                risk_alerts=[],
                story_clusters=[],
                suggested_reading_order=[],
                entity_summary={"persons": [], "organizations": [], "locations": []}
            )

        return PipelineResult(
            analysis_results=analysis_results,
            story_clusters=clusters,
            digest=digest
        )
